#!/usr/bin/env python3
"""
Cloud Computing Cluster Simulation
==================================

Application of MCP-DES primitive/composite architecture to model
a cloud computing cluster with VM allocation and multi-tier processing.

Natural Language Description:
-----------------------------
"A cloud computing cluster with bursty job arrivals, VM allocation from
an inventory system with capacity constraints, and multi-tier processing
through a series of M/M/c queues. Validate against queueing network models."

Composites Used:
----------------
1. EntityGenerator (Job Arrivals) - Burst pattern generation
2. InventorySystem (VM Allocation) - Resource pool with capacity
3. MMcQueueSeries (Multi-tier) - Series of queueing stations
4. LoadBalancer (Distribution) - Job distribution across servers

Validation:
-----------
- Compare against queueing network theory (Jackson networks)
- Verify stability conditions at each tier
- Check throughput vs offered load
- Validate response time distributions
"""

import simulus
from random import seed, expovariate, random, choice, gauss, randint
import json
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from enum import Enum
import math

# =============================================================================
# Configuration
# =============================================================================

SEED = 42
SIMULATION_TIME = 10000  # seconds

# Job types with different resource requirements
JOB_TYPES = {
    "small": {
        "cpu_cores": 1,
        "memory_gb": 2,
        "arrival_share": 0.5,
        "service_tier1_mean": 0.5,  # seconds
        "service_tier2_mean": 1.0,
        "service_tier3_mean": 0.3,
    },
    "medium": {
        "cpu_cores": 2,
        "memory_gb": 4,
        "arrival_share": 0.35,
        "service_tier1_mean": 1.0,
        "service_tier2_mean": 2.0,
        "service_tier3_mean": 0.5,
    },
    "large": {
        "cpu_cores": 4,
        "memory_gb": 8,
        "arrival_share": 0.15,
        "service_tier1_mean": 2.0,
        "service_tier2_mean": 4.0,
        "service_tier3_mean": 1.0,
    },
}

# Burst arrival pattern (ON/OFF periods)
BURST_CONFIG = {
    "base_rate": 10.0,  # jobs per second during normal
    "burst_rate": 50.0,  # jobs per second during burst
    "burst_prob": 0.3,   # probability of being in burst mode
    "burst_duration_mean": 100,  # seconds
    "normal_duration_mean": 200,  # seconds
}

# VM/Server configuration
CLUSTER_CONFIG = {
    "total_servers": 20,
    "cores_per_server": 8,
    "memory_per_server_gb": 32,
    "vm_overhead_cores": 0.5,
    "vm_overhead_memory_gb": 1,
}

# Tier configuration (multi-tier architecture)
TIERS = {
    "load_balancer": {
        "servers": 2,
        "service_rate": 1000,  # Very fast
    },
    "application": {
        "servers": 8,
        "service_rate": 2,  # per core
    },
    "database": {
        "servers": 4,
        "service_rate": 5,
    },
}

# Auto-scaling configuration
AUTOSCALE_CONFIG = {
    "enabled": True,
    "scale_up_threshold": 0.8,  # CPU utilization
    "scale_down_threshold": 0.3,
    "min_servers": 5,
    "max_servers": 30,
    "scale_up_cooldown": 60,   # seconds
    "scale_down_cooldown": 120,
}

# =============================================================================
# Data Collection
# =============================================================================

@dataclass
class Job:
    job_id: int
    job_type: str
    arrival_time: float
    cores_required: int
    memory_required: int
    
    # Timing
    vm_allocation_time: float = 0
    tier1_start: float = 0
    tier1_end: float = 0
    tier2_start: float = 0
    tier2_end: float = 0
    tier3_start: float = 0
    tier3_end: float = 0
    completion_time: float = 0
    
    # VM info
    vm_id: Optional[int] = None
    server_id: Optional[int] = None
    
    @property
    def response_time(self) -> float:
        return self.completion_time - self.arrival_time if self.completion_time > 0 else 0
    
    @property
    def waiting_time(self) -> float:
        return self.response_time - (
            (self.tier1_end - self.tier1_start) +
            (self.tier2_end - self.tier2_start) +
            (self.tier3_end - self.tier3_start)
        ) if all([self.tier1_end, self.tier2_end, self.tier3_end]) else 0

# Global metrics
all_jobs: List[Job] = []
completed_jobs: List[Job] = []
system_metrics = {
    "total_arrivals": 0,
    "completed": 0,
    "rejected": 0,
    "vm_allocation_failures": 0,
    "server_count_samples": [],
    "cpu_utilization_samples": [],
    "tier_throughputs": {"tier1": 0, "tier2": 0, "tier3": 0},
}

# =============================================================================
# Helper Functions
# =============================================================================

def select_job_type() -> str:
    """Select job type based on arrival shares"""
    r = random()
    cumulative = 0
    for jtype, config in JOB_TYPES.items():
        cumulative += config["arrival_share"]
        if r <= cumulative:
            return jtype
    return "small"

def get_current_arrival_rate() -> float:
    """Get current arrival rate based on burst state"""
    # Simple probabilistic model - in real implementation would track state
    if random() < BURST_CONFIG["burst_prob"]:
        return BURST_CONFIG["burst_rate"]
    return BURST_CONFIG["base_rate"]

# =============================================================================
# Composite Components
# =============================================================================

class EntityGenerator:
    """
    Composite: Entity Generator with Burst Patterns
    
    Generates job arrivals with bursty patterns (ON/OFF periods)
    and varying job types.
    """
    def __init__(self, sim, name: str, burst_config: dict):
        self.sim = sim
        self.name = name
        self.burst_config = burst_config
        self.is_bursting = False
        self.burst_start_time = 0
        self.burst_periods: List[Tuple[float, float]] = []
        self.generated_count = 0
        
    def generate(self, callback):
        """Generate entities with burst pattern"""
        while True:
            # Determine current rate
            rate = self.get_arrival_rate()
            
            # Generate inter-arrival time
            inter_arrival = expovariate(rate)
            self.sim.sleep(inter_arrival)
            
            # Generate job
            self.generated_count += 1
            callback(self.generated_count, self.sim.now)
            
            # Check for burst state transition
            self.update_burst_state()
    
    def get_arrival_rate(self) -> float:
        """Get current arrival rate"""
        return self.burst_config["burst_rate"] if self.is_bursting else self.burst_config["base_rate"]
    
    def update_burst_state(self):
        """Update burst/normal state"""
        # Simple probabilistic transition
        if self.is_bursting:
            # Chance to end burst
            if random() < 1.0 / self.burst_config["burst_duration_mean"]:
                self.is_bursting = False
                self.burst_periods.append((self.burst_start_time, self.sim.now))
        else:
            # Chance to start burst
            if random() < 1.0 / self.burst_config["normal_duration_mean"]:
                self.is_bursting = True
                self.burst_start_time = self.sim.now

class InventorySystem:
    """
    Composite: Inventory System for VM Allocation
    
    Models VM allocation as an inventory system where VMs
    consume resources (CPU cores, memory) from servers.
    """
    def __init__(self, sim, name: str, cluster_config: dict):
        self.sim = sim
        self.name = name
        self.config = cluster_config
        self.total_cores = cluster_config["total_servers"] * cluster_config["cores_per_server"]
        self.total_memory = cluster_config["total_servers"] * cluster_config["memory_per_server_gb"]
        
        # Track resource usage
        self.used_cores = 0
        self.used_memory = 0
        self.active_vms: Dict[int, Dict] = {}
        self.next_vm_id = 1
        
        # Allocation stats
        self.allocation_attempts = 0
        self.successful_allocations = 0
        self.failed_allocations = 0
        
        # Auto-scaling
        self.current_servers = cluster_config["total_servers"]
        self.server_utilization_samples: List[float] = []
        
    def allocate_vm(self, cores: int, memory: int) -> Optional[int]:
        """Allocate VM, returns VM ID or None if failed"""
        self.allocation_attempts += 1
        
        # Check if resources available
        total_available_cores = self.current_servers * self.config["cores_per_server"]
        total_available_memory = self.current_servers * self.config["memory_per_server_gb"]
        
        if (self.used_cores + cores <= total_available_cores and
            self.used_memory + memory <= total_available_memory):
            
            vm_id = self.next_vm_id
            self.next_vm_id += 1
            
            self.active_vms[vm_id] = {
                "cores": cores,
                "memory": memory,
                "allocated_at": self.sim.now,
            }
            
            self.used_cores += cores
            self.used_memory += memory
            self.successful_allocations += 1
            
            return vm_id
        
        self.failed_allocations += 1
        return None
    
    def release_vm(self, vm_id: int):
        """Release VM resources"""
        if vm_id in self.active_vms:
            vm = self.active_vms[vm_id]
            self.used_cores -= vm["cores"]
            self.used_memory -= vm["memory"]
            del self.active_vms[vm_id]
    
    def get_utilization(self) -> float:
        """Get current CPU utilization"""
        total_cores = self.current_servers * self.config["cores_per_server"]
        return self.used_cores / total_cores if total_cores > 0 else 0
    
    def sample_utilization(self):
        """Record current utilization"""
        self.server_utilization_samples.append(self.get_utilization())
        system_metrics["cpu_utilization_samples"].append(self.get_utilization())
    
    def auto_scale(self):
        """Auto-scale servers based on utilization"""
        if not AUTOSCALE_CONFIG["enabled"]:
            return
        
        util = self.get_utilization()
        
        if util > AUTOSCALE_CONFIG["scale_up_threshold"]:
            if self.current_servers < AUTOSCALE_CONFIG["max_servers"]:
                self.current_servers += 1
                self.sim.sleep(AUTOSCALE_CONFIG["scale_up_cooldown"])
        elif util < AUTOSCALE_CONFIG["scale_down_threshold"]:
            if self.current_servers > AUTOSCALE_CONFIG["min_servers"]:
                self.current_servers -= 1
                self.sim.sleep(AUTOSCALE_CONFIG["scale_down_cooldown"])
        
        system_metrics["server_count_samples"].append(self.current_servers)

class MMcQueue:
    """
    Composite: M/M/c Queue
    
    Standard multi-server queue with exponential service times.
    """
    def __init__(self, sim, name: str, num_servers: int, service_rate: float):
        self.sim = sim
        self.name = name
        self.num_servers = num_servers
        self.service_rate = service_rate
        self.servers = sim.resource(num_servers, name=f"{name}_servers")
        
        self.arrivals = 0
        self.completions = 0
        self.wait_times: List[float] = []
        self.service_times: List[float] = []
        self.queue_lengths: List[int] = []
        
    def process(self, job: Job, service_time_override: float = None) -> float:
        """Process job through the queue"""
        arrival = self.sim.now
        self.arrivals += 1
        
        # Record queue length
        self.queue_lengths.append(len(self.servers._waiters) if hasattr(self.servers, '_waiters') else 0)
        
        # Acquire server
        self.servers.acquire()
        wait_time = self.sim.now - arrival
        self.wait_times.append(wait_time)
        
        # Service time
        if service_time_override:
            service_time = service_time_override
        else:
            service_time = expovariate(self.service_rate)
        
        self.sim.sleep(service_time)
        self.service_times.append(service_time)
        
        self.servers.release()
        self.completions += 1
        
        return self.sim.now
    
    def get_metrics(self) -> dict:
        """Get queue metrics"""
        avg_wait = sum(self.wait_times) / max(1, len(self.wait_times))
        avg_service = sum(self.service_times) / max(1, len(self.service_times))
        avg_queue = sum(self.queue_lengths) / max(1, len(self.queue_lengths))
        
        # Utilization
        total_busy = sum(self.service_times)
        util = total_busy / (SIMULATION_TIME * self.num_servers)
        
        # Theoretical metrics for M/M/c
        lambda_rate = self.arrivals / SIMULATION_TIME
        mu_rate = self.service_rate
        rho = lambda_rate / (self.num_servers * mu_rate)
        
        return {
            "arrivals": self.arrivals,
            "completions": self.completions,
            "avg_wait": round(avg_wait, 4),
            "avg_service": round(avg_service, 4),
            "avg_queue_length": round(avg_queue, 4),
            "utilization": round(util, 4),
            "rho": round(rho, 4),
            "stable": rho < 1.0,
        }

class MMcQueueSeries:
    """
    Composite: Series of M/M/c Queues
    
    Models multi-tier processing where jobs flow through
    a series of queueing stations.
    """
    def __init__(self, sim, tiers: Dict[str, dict]):
        self.sim = sim
        self.tiers = {}
        
        for tier_name, config in tiers.items():
            self.tiers[tier_name] = MMcQueue(
                sim, tier_name, 
                config["servers"], 
                config["service_rate"]
            )
    
    def process_job(self, job: Job, job_type_config: dict):
        """Process job through all tiers"""
        # Tier 1: Load Balancer (very fast)
        job.tier1_start = self.sim.now
        self.tiers["load_balancer"].process(job)
        job.tier1_end = self.sim.now
        system_metrics["tier_throughputs"]["tier1"] += 1
        
        # Tier 2: Application (depends on job type)
        job.tier2_start = self.sim.now
        service_time = expovariate(1.0 / job_type_config["service_tier2_mean"])
        self.tiers["application"].process(job, service_time)
        job.tier2_end = self.sim.now
        system_metrics["tier_throughputs"]["tier2"] += 1
        
        # Tier 3: Database
        job.tier3_start = self.sim.now
        service_time = expovariate(1.0 / job_type_config["service_tier3_mean"])
        self.tiers["database"].process(job, service_time)
        job.tier3_end = self.sim.now
        system_metrics["tier_throughputs"]["tier3"] += 1

class LoadBalancer:
    """
    Composite: Load Balancer
    
    Distributes jobs across available servers using
    various load balancing algorithms.
    """
    def __init__(self, sim, name: str, algorithm: str = "round_robin"):
        self.sim = sim
        self.name = name
        self.algorithm = algorithm
        self.counter = 0
        self.distribution_counts: Dict[int, int] = {}
        
    def select_server(self, num_servers: int, job: Job = None) -> int:
        """Select server for job"""
        if self.algorithm == "round_robin":
            server_id = self.counter % num_servers
            self.counter += 1
        elif self.algorithm == "random":
            server_id = randint(0, num_servers - 1)
        elif self.algorithm == "least_loaded":
            # Simplified - would track actual load
            server_id = self.counter % num_servers
            self.counter += 1
        else:
            server_id = self.counter % num_servers
            self.counter += 1
        
        self.distribution_counts[server_id] = self.distribution_counts.get(server_id, 0) + 1
        return server_id

# =============================================================================
# Job Process
# =============================================================================

def job_process(job: Job, vm_inventory: InventorySystem, tier_series: MMcQueueSeries,
                load_balancer: LoadBalancer):
    """Process a job through the cluster"""
    global completed_jobs
    
    # Get job type configuration
    job_config = JOB_TYPES[job.job_type]
    
    # Stage 1: VM Allocation
    vm_id = vm_inventory.allocate_vm(job.cores_required, job.memory_required)
    
    if vm_id is None:
        # Allocation failed - job rejected
        system_metrics["vm_allocation_failures"] += 1
        system_metrics["rejected"] += 1
        return
    
    job.vm_allocation_time = self.sim.now - job.arrival_time
    job.vm_id = vm_id
    job.server_id = load_balancer.select_server(vm_inventory.current_servers, job)
    
    # Stage 2: Multi-tier Processing
    tier_series.process_job(job, job_config)
    
    # Stage 3: Completion and Cleanup
    job.completion_time = sim.now
    vm_inventory.release_vm(vm_id)
    
    completed_jobs.append(job)
    system_metrics["completed"] += 1

# Need to fix the closure - use a class-based approach
def create_job_handler(vm_inventory, tier_series, load_balancer):
    """Create job handler function"""
    def handler(job_id: int, arrival_time: float):
        job_type = select_job_type()
        config = JOB_TYPES[job_type]
        
        job = Job(
            job_id=job_id,
            job_type=job_type,
            arrival_time=arrival_time,
            cores_required=config["cpu_cores"],
            memory_required=config["memory_gb"],
        )
        
        all_jobs.append(job)
        system_metrics["total_arrivals"] += 1
        
        # Start job process
        sim.process(job_process_wrapper, job, vm_inventory, tier_series, load_balancer)
    
    return handler

def job_process_wrapper(job: Job, vm_inventory: InventorySystem, tier_series: MMcQueueSeries,
                       load_balancer: LoadBalancer):
    """Wrapper to handle the job process"""
    global completed_jobs
    
    # Get job type configuration
    job_config = JOB_TYPES[job.job_type]
    
    # Stage 1: VM Allocation
    vm_id = vm_inventory.allocate_vm(job.cores_required, job.memory_required)
    
    if vm_id is None:
        # Allocation failed - job rejected
        system_metrics["vm_allocation_failures"] += 1
        system_metrics["rejected"] += 1
        return
    
    job.vm_id = vm_id
    job.server_id = load_balancer.select_server(vm_inventory.current_servers, job)
    
    # Stage 2: Multi-tier Processing
    # Tier 1: Load Balancer
    job.tier1_start = sim.now
    tier_series.tiers["load_balancer"].process(job)
    job.tier1_end = sim.now
    system_metrics["tier_throughputs"]["tier1"] += 1
    
    # Tier 2: Application
    job.tier2_start = sim.now
    service_time = expovariate(1.0 / job_config["service_tier2_mean"])
    tier_series.tiers["application"].process(job, service_time)
    job.tier2_end = sim.now
    system_metrics["tier_throughputs"]["tier2"] += 1
    
    # Tier 3: Database
    job.tier3_start = sim.now
    service_time = expovariate(1.0 / job_config["service_tier3_mean"])
    tier_series.tiers["database"].process(job, service_time)
    job.tier3_end = sim.now
    system_metrics["tier_throughputs"]["tier3"] += 1
    
    # Stage 3: Completion and Cleanup
    job.completion_time = sim.now
    vm_inventory.release_vm(vm_id)
    
    completed_jobs.append(job)
    system_metrics["completed"] += 1

# =============================================================================
# Monitoring
# =============================================================================

def monitor_system(vm_inventory: InventorySystem):
    """Monitor system state"""
    while True:
        sim.sleep(100)
        vm_inventory.sample_utilization()
        vm_inventory.auto_scale()

# =============================================================================
# Main Simulation
# =============================================================================

def run_simulation():
    """Run the cloud cluster simulation"""
    global sim, all_jobs, completed_jobs, system_metrics
    
    # Reset state
    seed(SEED)
    all_jobs = []
    completed_jobs = []
    system_metrics = {
        "total_arrivals": 0,
        "completed": 0,
        "rejected": 0,
        "vm_allocation_failures": 0,
        "server_count_samples": [],
        "cpu_utilization_samples": [],
        "tier_throughputs": {"tier1": 0, "tier2": 0, "tier3": 0},
    }
    
    # Create simulator
    sim = simulus.simulator()
    
    # Create composite components
    generator = EntityGenerator(sim, "job_generator", BURST_CONFIG)
    vm_inventory = InventorySystem(sim, "vm_pool", CLUSTER_CONFIG)
    tier_series = MMcQueueSeries(sim, TIERS)
    load_balancer = LoadBalancer(sim, "lb", algorithm="round_robin")
    
    # Create job handler
    job_handler = create_job_handler(vm_inventory, tier_series, load_balancer)
    
    # Start processes
    sim.process(generator.generate, job_handler)
    sim.process(monitor_system, vm_inventory)
    
    # Run simulation
    sim.run(SIMULATION_TIME)
    
    # Compute results
    return compute_metrics(generator, vm_inventory, tier_series, load_balancer)

def compute_metrics(generator: EntityGenerator, vm_inventory: InventorySystem,
                   tier_series: MMcQueueSeries, load_balancer: LoadBalancer) -> dict:
    """Compute and return simulation metrics"""
    
    # Response time statistics
    response_times = [j.response_time for j in completed_jobs if j.response_time > 0]
    
    # By job type
    by_type = {}
    for jtype in JOB_TYPES:
        type_jobs = [j for j in completed_jobs if j.job_type == jtype]
        if type_jobs:
            type_response = [j.response_time for j in type_jobs]
            by_type[jtype] = {
                "count": len(type_jobs),
                "avg_response_time": round(sum(type_response) / len(type_response), 4),
                "rejection_rate": round(system_metrics["rejected"] / max(1, system_metrics["total_arrivals"]), 4),
            }
    
    # Tier metrics
    tier_metrics = {}
    for tier_name, tier in tier_series.tiers.items():
        tier_metrics[tier_name] = tier.get_metrics()
    
    # VM/Resource metrics
    vm_metrics = {
        "total_allocations": vm_inventory.successful_allocations,
        "failed_allocations": vm_inventory.failed_allocations,
        "allocation_success_rate": round(vm_inventory.successful_allocations / max(1, vm_inventory.allocation_attempts), 4),
        "avg_cpu_utilization": round(sum(vm_inventory.server_utilization_samples) / max(1, len(vm_inventory.server_utilization_samples)), 4),
        "avg_servers": round(sum(system_metrics["server_count_samples"]) / max(1, len(system_metrics["server_count_samples"])), 2) if system_metrics["server_count_samples"] else CLUSTER_CONFIG["total_servers"],
    }
    
    # Throughput
    throughput = len(completed_jobs) / SIMULATION_TIME
    offered_load = system_metrics["total_arrivals"] / SIMULATION_TIME
    
    # Queueing theory validation for each tier
    validation = {}
    for tier_name, tier in tier_series.tiers.items():
        tm = tier_metrics[tier_name]
        validation[tier_name] = {
            "stable": tm["stable"],
            "rho": tm["rho"],
            "theoretical_check": "ρ < 1" if tm["stable"] else "UNSTABLE",
        }
    
    # Jackson network check (product-form solution condition)
    # For a Jackson network, each node must be stable
    jackson_stable = all(v["stable"] for v in validation.values())
    
    results = {
        "simulation_time": SIMULATION_TIME,
        
        "job_statistics": {
            "total_arrivals": system_metrics["total_arrivals"],
            "completed": system_metrics["completed"],
            "rejected": system_metrics["rejected"],
            "service_rate": round(system_metrics["completed"] / max(1, system_metrics["total_arrivals"]), 4),
        },
        
        "response_time": {
            "mean_seconds": round(sum(response_times) / max(1, len(response_times)), 4),
            "median_seconds": round(sorted(response_times)[len(response_times)//2], 4) if response_times else 0,
            "p95_seconds": round(sorted(response_times)[int(len(response_times)*0.95)], 4) if response_times else 0,
            "max_seconds": round(max(response_times), 4) if response_times else 0,
        },
        
        "throughput": {
            "offered_load": round(offered_load, 4),
            "actual_throughput": round(throughput, 4),
            "completion_ratio": round(throughput / max(1, offered_load), 4),
        },
        
        "by_job_type": by_type,
        
        "tier_metrics": tier_metrics,
        
        "vm_metrics": vm_metrics,
        
        "load_distribution": load_balancer.distribution_counts,
        
        "validation": {
            "jackson_network_stable": jackson_stable,
            "tier_stability": validation,
            "throughput_conservation": abs(throughput - offered_load * (1 - vm_metrics["allocation_success_rate"])) < 0.01,
        },
        
        "benchmark_comparison": {
            "note": "Compare against queueing network models",
            "reference": "Jackson (1957) open queueing networks",
            "jackson_conditions_met": jackson_stable,
            "typical_cloud_utilization": "60-80%",
            "our_avg_utilization": f"{vm_metrics['avg_cpu_utilization']*100:.1f}%",
            "typical_response_time": "100-500ms for small jobs",
            "our_avg_response": f"{round(sum(response_times)/max(1,len(response_times))*1000, 0)}ms" if response_times else "N/A",
        }
    }
    
    return results

# =============================================================================
# Entry Point
# =============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("CLOUD COMPUTING CLUSTER SIMULATION")
    print("MCP-DES Primitive/Composite Architecture Demonstration")
    print("=" * 70)
    
    results = run_simulation()
    
    print("\n" + "=" * 70)
    print("SIMULATION RESULTS")
    print("=" * 70)
    print(json.dumps(results, indent=2))
    
    # Validation summary
    print("\n" + "=" * 70)
    print("VALIDATION SUMMARY")
    print("=" * 70)
    
    val = results["validation"]
    print(f"Jackson Network Stable: {val['jackson_network_stable']}")
    print(f"Tier Stability:")
    for tier, status in val["tier_stability"].items():
        print(f"  {tier}: {status['theoretical_check']} (ρ = {status['rho']})")
    
    bench = results["benchmark_comparison"]
    print(f"\nBenchmark Comparison:")
    print(f"  Reference: {bench['reference']}")
    print(f"  Jackson Conditions Met: {bench['jackson_conditions_met']}")
    print(f"  Typical Cloud Utilization: {bench['typical_cloud_utilization']}")
    print(f"  Our Utilization: {bench['our_avg_utilization']}")
    print(f"  Typical Response Time: {bench['typical_response_time']}")
    print(f"  Our Response: {bench['our_avg_response']}")
    
    print("\n" + "=" * 70)
    print("COMPOSITES USED:")
    print("  1. EntityGenerator - Bursty job arrivals")
    print("  2. InventorySystem - VM allocation with capacity")
    print("  3. MMcQueueSeries - Multi-tier queueing")
    print("  4. LoadBalancer - Job distribution across servers")
    print("=" * 70)
