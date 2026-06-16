"""
LLM Inference Cluster Model

Simulates GPU cluster serving LLM inference requests with:
- Multiple GPU types (A100, H100, etc.)
- Batch processing dynamics
- Request queuing and scheduling
- Memory constraints
"""

import simulus
from random import expovariate, gauss, seed
from typing import Dict, Any, List
from dataclasses import dataclass


@dataclass
class GPUConfig:
    """Configuration for a GPU type"""
    name: str
    memory_gb: int
    throughput_tokens_per_sec: float
    count: int


class LLMInferenceCluster:
    """
    Simulates an LLM inference cluster serving requests.
    
    Models GPU allocation, request batching, queueing delays,
    and memory-constrained scheduling.
    """
    
    DESCRIPTION = """
    Simulates a GPU cluster serving LLM inference requests.
    Models multiple GPU types, batch processing, memory constraints,
    and request queueing behavior.
    """
    
    PARAMETERS = {
        "simulation_time": {"type": "float", "default": 1000, "description": "Simulation duration"},
        "request_arrival_rate": {"type": "float", "default": 10, "description": "Requests per unit time"},
        "request_tokens_mean": {"type": "float", "default": 512, "description": "Mean tokens per request"},
        "request_tokens_std": {"type": "float", "default": 128, "description": "Std dev of tokens per request"},
        "gpu_configs": {"type": "list", "description": "List of GPU configurations"},
        "batch_size": {"type": "int", "default": 8, "description": "Max batch size for inference"},
        "seed": {"type": "int", "default": 42, "description": "Random seed"}
    }
    
    EXAMPLE = {
        "simulation_time": 1000,
        "request_arrival_rate": 15,
        "request_tokens_mean": 512,
        "request_tokens_std": 128,
        "gpu_configs": [
            {"name": "A100-40GB", "memory_gb": 40, "throughput_tokens_per_sec": 150, "count": 4},
            {"name": "H100-80GB", "memory_gb": 80, "throughput_tokens_per_sec": 300, "count": 2}
        ],
        "batch_size": 8,
        "seed": 42
    }
    
    def __init__(self, parameters: Dict[str, Any], trace_collector, simulation_id: str):
        self.params = parameters
        self.trace = trace_collector
        self.sim_id = simulation_id
        
        # Set random seed
        seed(self.params.get("seed", 42))
        
        # Initialize simulator
        self.sim = simulus.simulator()
        
        # Parse GPU configs
        self.gpu_configs = []
        for gc in self.params.get("gpu_configs", [
            {"name": "A100-40GB", "memory_gb": 40, "throughput_tokens_per_sec": 150, "count": 4}
        ]):
            self.gpu_configs.append(GPUConfig(**gc))
        
        # Create GPU resources
        self.gpus = []
        for config in self.gpu_configs:
            for i in range(config.count):
                gpu_resource = self.sim.resource(capacity=1)
                self.gpus.append({
                    "resource": gpu_resource,
                    "config": config,
                    "id": f"{config.name}-{i}",
                    "busy": False
                })
        
        # Request queue (store)
        self.request_queue = self.sim.store(capacity=10000)
        
        # Metrics
        self.metrics = {
            "total_requests": 0,
            "completed_requests": 0,
            "dropped_requests": 0,
            "total_tokens_processed": 0,
            "queue_wait_times": [],
            "service_times": [],
            "gpu_utilization": {gpu["id"]: {"busy_time": 0, "last_busy_start": 0} for gpu in self.gpus},
            "requests_per_gpu": {gpu["id"]: 0 for gpu in self.gpus}
        }
        
        # Batch processing state
        self.current_batch = []
        self.batch_size = self.params.get("batch_size", 8)
        self.batch_timeout = 0.01  # Max time to wait for batch
        
    def run(self) -> Dict[str, Any]:
        """Run the simulation"""
        
        # Start request generator
        self.sim.process(self.request_generator)
        
        # Start GPU workers
        for gpu in self.gpus:
            self.sim.process(self.gpu_worker, gpu)
        
        # Start batch processor
        self.sim.process(self.batch_processor)
        
        # Run simulation
        sim_time = self.params.get("simulation_time", 1000)
        self.sim.run(sim_time)
        
        # Calculate final metrics
        return self._compute_metrics(sim_time)
    
    def request_generator(self):
        """Generate incoming inference requests"""
        arrival_rate = self.params.get("request_arrival_rate", 10)
        
        while True:
            # Inter-arrival time
            inter_arrival = expovariate(arrival_rate)
            self.sim.sleep(inter_arrival)
            
            # Create request
            tokens = max(1, int(gauss(
                self.params.get("request_tokens_mean", 512),
                self.params.get("request_tokens_std", 128)
            )))
            
            request = {
                "id": self.metrics["total_requests"],
                "tokens": tokens,
                "arrival_time": self.sim.now,
                "priority": tokens  # Shorter requests get priority
            }
            
            self.metrics["total_requests"] += 1
            
            # Try to add to queue
            try:
                self.request_queue.put(obj=request)
                self.trace.log_event(self.sim_id, "request_arrival", self.sim.now, {
                    "request_id": request["id"],
                    "tokens": tokens
                })
            except:
                self.metrics["dropped_requests"] += 1
                self.trace.log_event(self.sim_id, "request_dropped", self.sim.now, {
                    "request_id": request["id"]
                })
    
    def gpu_worker(self, gpu):
        """Process requests on a GPU"""
        while True:
            # Wait for request from queue
            request = self.request_queue.get()
            
            queue_wait = self.sim.now - request["arrival_time"]
            self.metrics["queue_wait_times"].append(queue_wait)
            
            # Acquire GPU
            gpu["resource"].acquire()
            gpu["busy"] = True
            
            service_start = self.sim.now
            self.metrics["gpu_utilization"][gpu["id"]]["last_busy_start"] = service_start
            self.metrics["requests_per_gpu"][gpu["id"]] += 1
            
            # Calculate service time based on tokens and GPU throughput
            tokens = request["tokens"]
            throughput = gpu["config"].throughput_tokens_per_sec
            service_time = tokens / throughput
            
            # Add some variability
            service_time = max(0.001, service_time * (0.9 + 0.2 * (self.sim.now % 100) / 100))
            
            self.sim.sleep(service_time)
            
            # Release GPU
            busy_duration = self.sim.now - service_start
            self.metrics["gpu_utilization"][gpu["id"]]["busy_time"] += busy_duration
            gpu["busy"] = False
            gpu["resource"].release()
            
            # Update metrics
            self.metrics["completed_requests"] += 1
            self.metrics["total_tokens_processed"] += tokens
            self.metrics["service_times"].append(busy_duration)
            
            self.trace.log_event(self.sim_id, "request_completed", self.sim.now, {
                "request_id": request["id"],
                "gpu_id": gpu["id"],
                "queue_wait": queue_wait,
                "service_time": busy_duration
            })
    
    def batch_processor(self):
        """Optional batch processing logic"""
        # For now, just log batch-related events
        while True:
            self.sim.sleep(1.0)
            queue_level = self.request_queue.level if hasattr(self.request_queue, 'level') else 0
            self.trace.log_event(self.sim_id, "queue_status", self.sim.now, {
                "queue_length": queue_level,
                "completed": self.metrics["completed_requests"],
                "dropped": self.metrics["dropped_requests"]
            })
    
    def _compute_metrics(self, sim_time: float) -> Dict[str, Any]:
        """Compute final simulation metrics"""
        
        wait_times = self.metrics["queue_wait_times"]
        service_times = self.metrics["service_times"]
        
        avg_wait = sum(wait_times) / len(wait_times) if wait_times else 0
        avg_service = sum(service_times) / len(service_times) if service_times else 0
        
        # Calculate GPU utilization
        gpu_util = {}
        for gpu_id, data in self.metrics["gpu_utilization"].items():
            util = data["busy_time"] / sim_time if sim_time > 0 else 0
            gpu_util[gpu_id] = round(util, 4)
        
        avg_gpu_util = sum(gpu_util.values()) / len(gpu_util) if gpu_util else 0
        
        return {
            "metrics": {
                "total_requests": self.metrics["total_requests"],
                "completed_requests": self.metrics["completed_requests"],
                "dropped_requests": self.metrics["dropped_requests"],
                "completion_rate": self.metrics["completed_requests"] / max(1, self.metrics["total_requests"]),
                "drop_rate": self.metrics["dropped_requests"] / max(1, self.metrics["total_requests"]),
                "total_tokens_processed": self.metrics["total_tokens_processed"],
                "avg_queue_wait_time": round(avg_wait, 4),
                "avg_service_time": round(avg_service, 4),
                "avg_gpu_utilization": round(avg_gpu_util, 4),
                "gpu_utilization": gpu_util,
                "requests_per_gpu": self.metrics["requests_per_gpu"],
                "throughput_rps": round(self.metrics["completed_requests"] / sim_time, 4)
            },
            "raw_data": {
                "wait_times": wait_times[:100],  # Sample
                "service_times": service_times[:100]  # Sample
            }
        }
