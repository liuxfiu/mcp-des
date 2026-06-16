"""
FlexibleTheatreSession Template for HEP Case Study

Models theatre sessions with flexible allocation:
- 2P_or_1R sessions: 2 primary surgeries OR 1 revision
- 1P sessions: 1 primary surgery

Tracks session utilization and surgery throughput.
"""

import simulus
from random import expovariate, gauss, seed, random, choice
import json

def run_simulation(parameters=None):
    if parameters is None:
        parameters = {}

    # Set random seed
    seed(parameters.get("seed", 42))

    # Initialize simulator
    sim = simulus.simulator()

    # Parameters
    num_theatres = parameters.get("num_theatres", 4)
    
    # Session schedule: list of session types for each day
    # e.g., ["2P_or_1R", "2P_or_1R", "1P"] for Mon-Fri
    daily_schedule = parameters.get("daily_schedule", ["2P_or_1R", "2P_or_1R", "1P"])
    
    # Surgery mix probabilities
    primary_mix = parameters.get("primary_mix", {
        "p_hip": 0.51,
        "p_knee": 0.38,
        "uni_knee": 0.11
    })
    revision_mix = parameters.get("revision_mix", {
        "r_hip": 0.55,
        "r_knee": 0.45
    })
    
    # Surgery durations (hours)
    surgery_durations = parameters.get("surgery_durations", {
        "p_hip": 2.5,
        "p_knee": 2.3,
        "uni_knee": 1.8,
        "r_hip": 5.0,
        "r_knee": 4.8
    })
    
    # Simulation time
    sim_days = parameters.get("simulation_days", 70)
    warmup_days = parameters.get("warmup_days", 35)
    total_time = (sim_days + warmup_days) * 24  # hours
    
    # Metrics
    metrics = {
        "total_surgeries": 0,
        "primary_surgeries": 0,
        "revision_surgeries": 0,
        "theatre_utilization": [],
        "surgeries_by_type": {k: 0 for k in surgery_durations.keys()},
        "daily_throughput": []
    }
    
    # Theatre resources
    theatres = [sim.resource(capacity=1) for _ in range(num_theatres)]
    
    def select_surgery_type(is_primary):
        """Select surgery type based on mix probabilities."""
        if is_primary:
            mix = primary_mix
            types = list(mix.keys())
            probs = [mix[t] for t in types]
        else:
            mix = revision_mix
            types = list(mix.keys())
            probs = [mix[t] for t in types]
        
        r = random()
        cumsum = 0
        for t, p in zip(types, probs):
            cumsum += p
            if r <= cumsum:
                return t
        return types[-1]
    
    def surgery_process(theatre_id, surgery_type, session_start):
        """Process a single surgery."""
        duration = surgery_durations[surgery_type]
        # Add some variation
        duration = max(1.0, gauss(duration, duration * 0.1))
        
        theatres[theatre_id].acquire()
        sim.sleep(duration)
        theatres[theatre_id].release()
        
        # Record metrics
        metrics["total_surgeries"] += 1
        if surgery_type.startswith("p_") or surgery_type == "uni_knee":
            metrics["primary_surgeries"] += 1
        else:
            metrics["revision_surgeries"] += 1
        metrics["surgeries_by_type"][surgery_type] += 1
    
    def session_process(day, session_idx, session_type):
        """Process a single theatre session."""
        session_start = (day * 24) + (session_idx * 8)  # 8 hours per session
        
        # Wait until session starts
        sim.sleep(max(0, session_start - sim.now))
        
        if session_type == "2P_or_1R":
            # Decide: 2 primary OR 1 revision
            # Use 70% primary rate based on typical schedules
            if random() < 0.7:
                # 2 primary surgeries
                for _ in range(2):
                    surgery_type = select_surgery_type(is_primary=True)
                    # Find available theatre
                    for tid, theatre in enumerate(theatres):
                        if not theatre._waiters and not theatre._in_use:
                            sim.process(surgery_process, tid, surgery_type, session_start)
                            break
                    else:
                        # All theatres busy, wait
                        sim.sleep(0.1)
            else:
                # 1 revision surgery
                surgery_type = select_surgery_type(is_primary=False)
                for tid, theatre in enumerate(theatres):
                    if not theatre._waiters and not theatre._in_use:
                        sim.process(surgery_process, tid, surgery_type, session_start)
                        break
        
        elif session_type == "1P":
            # 1 primary surgery
            surgery_type = select_surgery_type(is_primary=True)
            for tid, theatre in enumerate(theatres):
                if not theatre._waiters and not theatre._in_use:
                    sim.process(surgery_process, tid, surgery_type, session_start)
                    break
    
    def daily_scheduler():
        """Schedule sessions for each day."""
        day = 0
        while sim.now < total_time:
            day_of_week = day % 7
            if day_of_week < 5:  # Mon-Fri
                for session_idx, session_type in enumerate(daily_schedule):
                    for theatre_id in range(num_theatres):
                        sim.process(session_process, day, session_idx, session_type)
            
            # Wait for next day
            sim.sleep(24)
            day += 1
            
            # Record daily throughput
            if day > warmup_days:
                metrics["daily_throughput"].append(metrics["total_surgeries"])
    
    # Start scheduler
    sim.process(daily_scheduler)
    
    # Run simulation
    sim.run(total_time)
    
    # Calculate results
    results = {
        "total_surgeries": metrics["total_surgeries"],
        "primary_surgeries": metrics["primary_surgeries"],
        "revision_surgeries": metrics["revision_surgeries"],
        "surgeries_by_type": metrics["surgeries_by_type"],
        "avg_daily_throughput": sum(metrics["daily_throughput"]) / len(metrics["daily_throughput"]) if metrics["daily_throughput"] else 0
    }
    
    return {
        "metrics": results,
        "simulation_days": sim_days,
        "warmup_days": warmup_days
    }

if __name__ == "__main__":
    results = run_simulation()
    print(json.dumps(results, indent=2))
