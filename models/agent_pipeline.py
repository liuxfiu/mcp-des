"""
Agent Pipeline Model

Simulates multi-agent workflow pipelines with:
- Sequential and parallel agent stages
- Message passing between agents
- Resource contention for agent execution
- Failure and retry handling
"""

import simulus
from random import expovariate, gauss, seed, random
from typing import Dict, Any, List
from dataclasses import dataclass
from enum import Enum


class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"


@dataclass
class AgentTask:
    """Represents a task flowing through the pipeline"""
    id: int
    stage: int
    arrival_time: float
    start_time: float = 0
    completion_time: float = 0
    status: TaskStatus = TaskStatus.PENDING
    retry_count: int = 0
    data_size: float = 0


class AgentPipeline:
    """
    Simulates a multi-agent workflow pipeline.
    
    Models tasks flowing through sequential stages, with each stage
    representing an agent that processes and transforms data.
    Includes failure handling, retries, and resource constraints.
    """
    
    DESCRIPTION = """
    Simulates a multi-agent workflow pipeline with sequential stages.
    Each stage represents an agent with processing time, failure probability,
    and resource requirements. Models task flow, retries, and bottlenecks.
    """
    
    PARAMETERS = {
        "simulation_time": {"type": "float", "default": 1000, "description": "Simulation duration"},
        "task_arrival_rate": {"type": "float", "default": 5, "description": "Tasks per unit time"},
        "num_stages": {"type": "int", "default": 3, "description": "Number of pipeline stages"},
        "stage_configs": {"type": "list", "description": "Configuration for each stage"},
        "max_retries": {"type": "int", "default": 3, "description": "Max retries per task"},
        "seed": {"type": "int", "default": 42, "description": "Random seed"}
    }
    
    EXAMPLE = {
        "simulation_time": 1000,
        "task_arrival_rate": 5,
        "num_stages": 3,
        "stage_configs": [
            {"name": "agent_1", "processing_time_mean": 0.1, "processing_time_std": 0.02, "failure_prob": 0.05, "parallelism": 2},
            {"name": "agent_2", "processing_time_mean": 0.2, "processing_time_std": 0.05, "failure_prob": 0.1, "parallelism": 3},
            {"name": "agent_3", "processing_time_mean": 0.15, "processing_time_std": 0.03, "failure_prob": 0.02, "parallelism": 2}
        ],
        "max_retries": 3,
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
        
        # Parse stage configs
        default_stage = {
            "name": "agent",
            "processing_time_mean": 0.1,
            "processing_time_std": 0.02,
            "failure_prob": 0.05,
            "parallelism": 2
        }
        
        self.stage_configs = self.params.get("stage_configs", [])
        if not self.stage_configs:
            # Create default stages
            num_stages = self.params.get("num_stages", 3)
            for i in range(num_stages):
                cfg = default_stage.copy()
                cfg["name"] = f"agent_{i+1}"
                self.stage_configs.append(cfg)
        
        # Create resources for each stage (representing agent capacity)
        self.stages = []
        for i, config in enumerate(self.stage_configs):
            stage = {
                "id": i,
                "name": config.get("name", f"stage_{i}"),
                "resource": self.sim.resource(capacity=config.get("parallelism", 2)),
                "config": config,
                "tasks_processed": 0,
                "tasks_failed": 0,
                "total_processing_time": 0,
                "queue_wait_times": []
            }
            self.stages.append(stage)
        
        # Metrics
        self.metrics = {
            "total_tasks": 0,
            "completed_tasks": 0,
            "failed_tasks": 0,
            "retried_tasks": 0,
            "end_to_end_times": [],
            "stage_times": [[] for _ in self.stages],
            "stage_failures": [0 for _ in self.stages]
        }
        
        self.max_retries = self.params.get("max_retries", 3)
        self.task_counter = 0
        
    def run(self) -> Dict[str, Any]:
        """Run the simulation"""
        
        # Start task generator
        self.sim.process(self.task_generator)
        
        # Run simulation
        sim_time = self.params.get("simulation_time", 1000)
        self.sim.run(sim_time)
        
        return self._compute_metrics()
    
    def process_task(self, task):
        """Process a task through all stages"""
        current_stage = 0
        
        while current_stage < len(self.stages):
            stage = self.stages[current_stage]
            config = stage["config"]
            
            # Record queue entry time
            queue_entry = self.sim.now
            
            # Acquire resource for this stage
            stage["resource"].acquire()
            
            queue_wait = self.sim.now - queue_entry
            stage["queue_wait_times"].append(queue_wait)
            
            # Processing time
            proc_time = max(0.001, gauss(
                config.get("processing_time_mean", 0.1),
                config.get("processing_time_std", 0.02)
            ))
            
            self.sim.sleep(proc_time)
            
            stage["resource"].release()
            
            # Check for failure
            failure_prob = config.get("failure_prob", 0.05)
            if random() < failure_prob:
                # Task failed
                stage["tasks_failed"] += 1
                self.metrics["stage_failures"][current_stage] += 1
                
                self.trace.log_event(self.sim_id, "task_failed", self.sim.now, {
                    "task_id": task.id,
                    "stage": current_stage,
                    "retry_count": task.retry_count
                })
                
                if task.retry_count < self.max_retries:
                    # Retry this stage
                    task.retry_count += 1
                    task.status = TaskStatus.RETRYING
                    self.metrics["retried_tasks"] += 1
                    # Continue to retry same stage
                    continue
                else:
                    # Max retries exceeded
                    task.status = TaskStatus.FAILED
                    self.metrics["failed_tasks"] += 1
                    return  # Task ends here
            else:
                # Task succeeded at this stage
                stage["tasks_processed"] += 1
                stage["total_processing_time"] += proc_time
                self.metrics["stage_times"][current_stage].append(proc_time)
                
                self.trace.log_event(self.sim_id, "task_stage_complete", self.sim.now, {
                    "task_id": task.id,
                    "stage": current_stage,
                    "processing_time": proc_time
                })
                
                # Move to next stage
                current_stage += 1
        
        # Pipeline complete
        task.completion_time = self.sim.now
        task.status = TaskStatus.COMPLETED
        self.metrics["completed_tasks"] += 1
        
        end_to_end = task.completion_time - task.arrival_time
        self.metrics["end_to_end_times"].append(end_to_end)
        
        self.trace.log_event(self.sim_id, "task_completed", self.sim.now, {
            "task_id": task.id,
            "end_to_end_time": end_to_end,
            "total_retries": task.retry_count
        })
    
    def task_generator(self):
        """Generate incoming tasks"""
        arrival_rate = self.params.get("task_arrival_rate", 5)
        
        while True:
            inter_arrival = expovariate(arrival_rate)
            self.sim.sleep(inter_arrival)
            
            self.task_counter += 1
            task = AgentTask(
                id=self.task_counter,
                stage=0,
                arrival_time=self.sim.now,
                data_size=max(1, gauss(100, 20))
            )
            
            self.metrics["total_tasks"] += 1
            
            self.trace.log_event(self.sim_id, "task_arrival", self.sim.now, {
                "task_id": task.id,
                "data_size": task.data_size
            })
            
            # Start a process to handle this task through the pipeline
            self.sim.process(self.process_task, task)
    
    def _compute_metrics(self) -> Dict[str, Any]:
        """Compute final simulation metrics"""
        
        e2e_times = self.metrics["end_to_end_times"]
        
        # Stage metrics
        stage_metrics = []
        for i, stage in enumerate(self.stages):
            times = self.metrics["stage_times"][i]
            queue_times = stage["queue_wait_times"]
            
            stage_metrics.append({
                "name": stage["name"],
                "tasks_processed": stage["tasks_processed"],
                "tasks_failed": stage["tasks_failed"],
                "avg_processing_time": round(sum(times) / len(times), 4) if times else 0,
                "avg_queue_wait": round(sum(queue_times) / len(queue_times), 4) if queue_times else 0,
                "failure_rate": round(self.metrics["stage_failures"][i] / max(1, stage["tasks_processed"] + stage["tasks_failed"]), 4),
                "utilization": round(stage["total_processing_time"] / max(1, self.sim.now * stage["config"].get("parallelism", 2)), 4)
            })
        
        # Find bottleneck stage
        bottleneck = max(stage_metrics, key=lambda x: x["avg_queue_wait"]) if stage_metrics else None
        
        return {
            "metrics": {
                "total_tasks": self.metrics["total_tasks"],
                "completed_tasks": self.metrics["completed_tasks"],
                "failed_tasks": self.metrics["failed_tasks"],
                "retried_tasks": self.metrics["retried_tasks"],
                "success_rate": round(self.metrics["completed_tasks"] / max(1, self.metrics["total_tasks"]), 4),
                "failure_rate": round(self.metrics["failed_tasks"] / max(1, self.metrics["total_tasks"]), 4),
                "avg_end_to_end_time": round(sum(e2e_times) / len(e2e_times), 4) if e2e_times else 0,
                "p95_end_to_end_time": round(sorted(e2e_times)[int(len(e2e_times) * 0.95)] if e2e_times else 0, 4),
                "throughput_tps": round(self.metrics["completed_tasks"] / max(1, self.sim.now), 4),
                "bottleneck_stage": bottleneck["name"] if bottleneck else None,
                "stage_metrics": stage_metrics
            },
            "raw_data": {
                "end_to_end_times": e2e_times[:100]  # Sample
            }
        }
