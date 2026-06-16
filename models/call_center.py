"""
Call Center Queue Model

Simulates call center operations with:
- Multiple agent skill levels
- Call routing and prioritization
- Queue abandonment
- Service level agreements (SLAs)
"""

import simulus
from random import expovariate, gauss, seed, random, choice
from typing import Dict, Any, List
from dataclasses import dataclass
from enum import Enum


class CallPriority(Enum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    URGENT = 4


class AgentSkill(Enum):
    JUNIOR = "junior"
    STANDARD = "standard"
    SENIOR = "senior"
    SPECIALIST = "specialist"


@dataclass
class Agent:
    """Represents a call center agent"""
    id: str
    skill: AgentSkill
    efficiency: float  # 0-1, affects handle time
    can_handle_urgent: bool


@dataclass
class Call:
    """Represents an incoming call"""
    id: int
    priority: CallPriority
    arrival_time: float
    max_wait_time: float  # Patience before abandonment
    service_type: str


class CallCenterQueue:
    """
    Simulates a call center with multiple agent types and call priorities.
    
    Models skill-based routing, queue abandonment, service level agreements,
    and agent utilization. Supports different call types requiring different
    agent skills.
    """
    
    DESCRIPTION = """
    Simulates a call center with skill-based routing, multiple priority levels,
    queue abandonment, and SLA tracking. Models agent utilization, wait times,
    and service level compliance.
    """
    
    PARAMETERS = {
        "simulation_time": {"type": "float", "default": 1000, "description": "Simulation duration"},
        "call_arrival_rate": {"type": "float", "default": 10, "description": "Calls per unit time"},
        "priority_distribution": {"type": "dict", "description": "Distribution of call priorities"},
        "agents": {"type": "list", "description": "Agent configurations"},
        "sla_target_answer_time": {"type": "float", "default": 20, "description": "SLA target answer time"},
        "sla_target_service_level": {"type": "float", "default": 0.8, "description": "Target % calls answered within SLA"},
        "seed": {"type": "int", "default": 42, "description": "Random seed"}
    }
    
    EXAMPLE = {
        "simulation_time": 1000,
        "call_arrival_rate": 15,
        "priority_distribution": {"low": 0.3, "medium": 0.5, "high": 0.15, "urgent": 0.05},
        "agents": [
            {"id": "agent_1", "skill": "senior", "efficiency": 0.95, "can_handle_urgent": True},
            {"id": "agent_2", "skill": "standard", "efficiency": 0.8, "can_handle_urgent": False},
            {"id": "agent_3", "skill": "standard", "efficiency": 0.85, "can_handle_urgent": False},
            {"id": "agent_4", "skill": "junior", "efficiency": 0.7, "can_handle_urgent": False},
            {"id": "agent_5", "skill": "specialist", "efficiency": 0.9, "can_handle_urgent": True}
        ],
        "sla_target_answer_time": 20,
        "sla_target_service_level": 0.8,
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
        
        # Parse agent configs
        default_agents = [
            {"id": "agent_1", "skill": "senior", "efficiency": 0.9, "can_handle_urgent": True},
            {"id": "agent_2", "skill": "standard", "efficiency": 0.8, "can_handle_urgent": False},
            {"id": "agent_3", "skill": "standard", "efficiency": 0.8, "can_handle_urgent": False}
        ]
        
        agent_configs = self.params.get("agents", default_agents)
        
        # Create agents
        self.agents = {}
        for cfg in agent_configs:
            agent = Agent(
                id=cfg["id"],
                skill=AgentSkill(cfg.get("skill", "standard")),
                efficiency=cfg.get("efficiency", 0.8),
                can_handle_urgent=cfg.get("can_handle_urgent", False)
            )
            
            self.agents[agent.id] = {
                "config": agent,
                "resource": self.sim.resource(capacity=1),
                "busy": False,
                "calls_handled": 0,
                "total_handle_time": 0,
                "busy_time": 0,
                "last_busy_start": 0
            }
        
        # Priority queues (higher priority first)
        self.queues = {
            CallPriority.URGENT: self.sim.store(capacity=1000),
            CallPriority.HIGH: self.sim.store(capacity=1000),
            CallPriority.MEDIUM: self.sim.store(capacity=1000),
            CallPriority.LOW: self.sim.store(capacity=1000)
        }
        
        # Priority distribution
        self.priority_dist = self.params.get("priority_distribution", {
            "low": 0.3, "medium": 0.5, "high": 0.15, "urgent": 0.05
        })
        
        # Service types
        self.service_types = ["billing", "technical", "sales", "support"]
        
        # Metrics
        self.metrics = {
            "total_calls": 0,
            "answered_calls": 0,
            "abandoned_calls": 0,
            "blocked_calls": 0,
            "wait_times": [],
            "handle_times": [],
            "abandon_times": [],
            "sla_compliant_calls": 0,
            "calls_by_priority": {p: 0 for p in CallPriority},
            "calls_by_agent": {aid: 0 for aid in self.agents}
        }
        
        self.sla_target_time = self.params.get("sla_target_answer_time", 20)
        self.call_counter = 0
        
    def run(self) -> Dict[str, Any]:
        """Run the simulation"""
        
        # Start call generator
        self.sim.process(self.call_generator)
        
        # Start agent workers
        for agent_id in self.agents:
            self.sim.process(self.agent_worker, agent_id)
        
        # Start abandonment monitor
        self.sim.process(self.abandonment_monitor)
        
        # Run simulation
        sim_time = self.params.get("simulation_time", 1000)
        self.sim.run(sim_time)
        
        return self._compute_metrics(sim_time)
    
    def call_generator(self):
        """Generate incoming calls"""
        arrival_rate = self.params.get("call_arrival_rate", 10)
        
        while True:
            inter_arrival = expovariate(arrival_rate)
            self.sim.sleep(inter_arrival)
            
            # Determine priority
            r = random()
            if r < self.priority_dist.get("urgent", 0.05):
                priority = CallPriority.URGENT
            elif r < self.priority_dist.get("urgent", 0.05) + self.priority_dist.get("high", 0.15):
                priority = CallPriority.HIGH
            elif r < self.priority_dist.get("urgent", 0.05) + self.priority_dist.get("high", 0.15) + self.priority_dist.get("medium", 0.5):
                priority = CallPriority.MEDIUM
            else:
                priority = CallPriority.LOW
            
            # Patience based on priority (urgent callers wait less but expect faster service)
            if priority == CallPriority.URGENT:
                max_wait = max(5, gauss(30, 10))
            elif priority == CallPriority.HIGH:
                max_wait = max(10, gauss(60, 20))
            elif priority == CallPriority.MEDIUM:
                max_wait = max(20, gauss(120, 40))
            else:
                max_wait = max(30, gauss(180, 60))
            
            self.call_counter += 1
            call = Call(
                id=self.call_counter,
                priority=priority,
                arrival_time=self.sim.now,
                max_wait_time=max_wait,
                service_type=choice(self.service_types)
            )
            
            self.metrics["total_calls"] += 1
            self.metrics["calls_by_priority"][priority] += 1
            
            # Add to appropriate queue
            try:
                self.queues[priority].put(obj=call)
                
                self.trace.log_event(self.sim_id, "call_arrival", self.sim.now, {
                    "call_id": call.id,
                    "priority": priority.name,
                    "service_type": call.service_type
                })
            except:
                self.metrics["blocked_calls"] += 1
                
                self.trace.log_event(self.sim_id, "call_blocked", self.sim.now, {
                    "call_id": call.id,
                    "priority": priority.name
                })
    
    def agent_worker(self, agent_id):
        """Process calls for an agent"""
        agent_data = self.agents[agent_id]
        agent = agent_data["config"]
        
        while True:
            # Try to get a call from queues (priority order)
            call = None
            priority_served = None
            
            # Urgent calls first (only certain agents)
            if agent.can_handle_urgent:
                try:
                    call = self.queues[CallPriority.URGENT].get()
                    priority_served = CallPriority.URGENT
                except:
                    pass
            
            # Then high priority
            if call is None:
                try:
                    call = self.queues[CallPriority.HIGH].get()
                    priority_served = CallPriority.HIGH
                except:
                    pass
            
            # Then medium
            if call is None:
                try:
                    call = self.queues[CallPriority.MEDIUM].get()
                    priority_served = CallPriority.MEDIUM
                except:
                    pass
            
            # Then low
            if call is None:
                try:
                    call = self.queues[CallPriority.LOW].get()
                    priority_served = CallPriority.LOW
                except:
                    pass
            
            if call is None:
                # No calls available, wait a bit
                self.sim.sleep(0.1)
                continue
            
            # Check if call has already abandoned
            wait_time = self.sim.now - call.arrival_time
            if wait_time > call.max_wait_time:
                # Caller already abandoned
                continue
            
            # Acquire agent
            agent_data["resource"].acquire()
            agent_data["busy"] = True
            agent_data["last_busy_start"] = self.sim.now
            
            # Record metrics
            self.metrics["wait_times"].append(wait_time)
            self.metrics["answered_calls"] += 1
            agent_data["calls_handled"] += 1
            self.metrics["calls_by_agent"][agent_id] += 1
            
            # Check SLA compliance
            if wait_time <= self.sla_target_time:
                self.metrics["sla_compliant_calls"] += 1
            
            # Handle time based on agent efficiency and call complexity
            base_handle_time = max(30, gauss(180, 60))  # 3 minutes average
            efficiency_factor = 1.5 - agent.efficiency  # Higher efficiency = lower time
            priority_factor = 1.0 + (call.priority.value - 1) * 0.2  # Higher priority = more complex
            
            handle_time = base_handle_time * efficiency_factor * priority_factor
            handle_time = max(10, handle_time)
            
            self.sim.sleep(handle_time)
            
            # Release agent
            busy_duration = self.sim.now - agent_data["last_busy_start"]
            agent_data["busy_time"] += busy_duration
            agent_data["total_handle_time"] += handle_time
            agent_data["busy"] = False
            agent_data["resource"].release()
            
            self.metrics["handle_times"].append(handle_time)
            
            self.trace.log_event(self.sim_id, "call_completed", self.sim.now, {
                "call_id": call.id,
                "agent_id": agent_id,
                "wait_time": wait_time,
                "handle_time": handle_time,
                "priority": call.priority.name
            })
    
    def abandonment_monitor(self):
        """Monitor for call abandonment"""
        while True:
            self.sim.sleep(1)  # Check every time unit
            
            current_time = self.sim.now
            
            # Check each queue for abandoned calls
            for priority, queue in self.queues.items():
                # This is a simplified check - in reality we'd need to inspect queue contents
                pass  # Abandonment is handled in agent_worker for simplicity
    
    def _compute_metrics(self, sim_time: float) -> Dict[str, Any]:
        """Compute final simulation metrics"""
        
        wait_times = self.metrics["wait_times"]
        handle_times = self.metrics["handle_times"]
        
        # Agent metrics
        agent_metrics = []
        for agent_id, agent_data in self.agents.items():
            util = agent_data["busy_time"] / sim_time if sim_time > 0 else 0
            avg_handle = agent_data["total_handle_time"] / max(1, agent_data["calls_handled"])
            
            agent_metrics.append({
                "id": agent_id,
                "skill": agent_data["config"].skill.value,
                "calls_handled": agent_data["calls_handled"],
                "utilization": round(util, 4),
                "avg_handle_time": round(avg_handle, 2)
            })
        
        # Priority breakdown
        priority_metrics = {}
        for priority, count in self.metrics["calls_by_priority"].items():
            priority_metrics[priority.name] = count
        
        return {
            "metrics": {
                "total_calls": self.metrics["total_calls"],
                "answered_calls": self.metrics["answered_calls"],
                "abandoned_calls": self.metrics["abandoned_calls"],
                "blocked_calls": self.metrics["blocked_calls"],
                "answer_rate": round(self.metrics["answered_calls"] / max(1, self.metrics["total_calls"]), 4),
                "abandon_rate": round(self.metrics["abandoned_calls"] / max(1, self.metrics["total_calls"]), 4),
                "block_rate": round(self.metrics["blocked_calls"] / max(1, self.metrics["total_calls"]), 4),
                "avg_wait_time": round(sum(wait_times) / len(wait_times), 2) if wait_times else 0,
                "p95_wait_time": round(sorted(wait_times)[int(len(wait_times) * 0.95)] if wait_times else 0, 2),
                "avg_handle_time": round(sum(handle_times) / len(handle_times), 2) if handle_times else 0,
                "sla_compliance_rate": round(self.metrics["sla_compliant_calls"] / max(1, self.metrics["answered_calls"]), 4),
                "sla_target_time": self.sla_target_time,
                "calls_by_priority": priority_metrics,
                "agent_metrics": agent_metrics
            },
            "raw_data": {
                "wait_times": wait_times[:100],
                "handle_times": handle_times[:100]
            }
        }
