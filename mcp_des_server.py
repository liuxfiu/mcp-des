#!/usr/bin/env python3
"""
MCP-DES Server - Model Context Protocol for Discrete-Event Simulation

This server bridges natural language to Simulus DES models using the MCP protocol.
Provides tools for:
- Generating Simulus models from natural language descriptions
- Running simulations and collecting metrics
- Explaining results in natural language
- Listing available example templates
"""

import json
import sys
import uuid
import traceback
import re
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
from io import StringIO
from contextlib import redirect_stdout, redirect_stderr

# MCP SDK imports - using FastMCP for simplicity
from mcp.server.fastmcp import FastMCP

# Simulus imports
import simulus

# Create FastMCP server
mcp = FastMCP("mcp-des-server")


# =============================================================================
# Model Templates Library
# =============================================================================

MODEL_TEMPLATES = {
    "mm1_queue": {
        "name": "M/M/1 Queue",
        "description": "Classic single-server queue with Poisson arrivals and exponential service times",
        "parameters": {
            "arrival_rate": {"type": "float", "default": 0.95, "description": "Lambda - arrivals per unit time"},
            "service_rate": {"type": "float", "default": 1.0, "description": "Mu - service completions per unit time"},
            "simulation_time": {"type": "float", "default": 1000, "description": "Simulation duration"},
            "seed": {"type": "int", "default": 12345, "description": "Random seed"}
        },
        "code": '''
import simulus
from random import seed, expovariate

# Parameters
ARRIVAL_RATE = {arrival_rate}
SERVICE_RATE = {service_rate}
SIMULATION_TIME = {simulation_time}
SEED = {seed}

# Set random seed
seed(SEED)

# Metrics collection
metrics = {{
    "total_arrivals": 0,
    "total_departures": 0,
    "wait_times": [],
    "queue_lengths": [],
    "server_busy_time": 0,
    "last_event_time": 0
}}

def job(idx):
    """Process a job through the server"""
    arrival_time = sim.now
    r.acquire()
    wait_time = sim.now - arrival_time
    metrics["wait_times"].append(wait_time)
    service_time = expovariate(SERVICE_RATE)
    metrics["server_busy_time"] += service_time
    sim.sleep(service_time)
    r.release()
    metrics["total_departures"] += 1

def arrival():
    """Generate job arrivals"""
    i = 0
    while True:
        i += 1
        inter_arrival = expovariate(ARRIVAL_RATE)
        sim.sleep(inter_arrival)
        metrics["total_arrivals"] += 1
        metrics["queue_lengths"].append(len(r._waiters) if hasattr(r, '_waiters') else 0)
        sim.process(job, i)

# Create simulator
sim = simulus.simulator()
r = sim.resource()
sim.process(arrival)
sim.run(SIMULATION_TIME)

# Compute final metrics
avg_wait = sum(metrics["wait_times"]) / len(metrics["wait_times"]) if metrics["wait_times"] else 0
avg_queue = sum(metrics["queue_lengths"]) / len(metrics["queue_lengths"]) if metrics["queue_lengths"] else 0
utilization = metrics["server_busy_time"] / SIMULATION_TIME

results = {{
    "total_arrivals": metrics["total_arrivals"],
    "total_departures": metrics["total_departures"],
    "avg_wait_time": round(avg_wait, 4),
    "avg_queue_length": round(avg_queue, 4),
    "server_utilization": round(utilization, 4),
    "throughput": round(metrics["total_departures"] / SIMULATION_TIME, 4)
}}

print(json.dumps(results, indent=2))
'''
    },
    
    "coffee_shop": {
        "name": "Coffee Shop",
        "description": "Coffee shop with multiple baristas, customer queues, and order processing",
        "parameters": {
            "num_baristas": {"type": "int", "default": 2, "description": "Number of baristas (servers)"},
            "customer_arrival_rate": {"type": "float", "default": 0.5, "description": "Customers per minute"},
            "order_time_mean": {"type": "float", "default": 2, "description": "Mean time to take order (minutes)"},
            "prep_time_mean": {"type": "float", "default": 5, "description": "Mean drink preparation time (minutes)"},
            "simulation_time": {"type": "float", "default": 480, "description": "Simulation duration (minutes - 8 hours)"},
            "seed": {"type": "int", "default": 42, "description": "Random seed"}
        },
        "code": '''
import simulus
from random import seed, expovariate, gauss

# Parameters
NUM_BARISTAS = {num_baristas}
CUSTOMER_ARRIVAL_RATE = {customer_arrival_rate}
ORDER_TIME_MEAN = {order_time_mean}
PREP_TIME_MEAN = {prep_time_mean}
SIMULATION_TIME = {simulation_time}
SEED = {seed}

seed(SEED)

metrics = {{
    "customers_arrived": 0,
    "customers_served": 0,
    "total_wait_time": 0,
    "total_service_time": 0,
    "max_queue_length": 0,
    "abandoned": 0
}}

def customer_process(cid):
    """Process a customer through the coffee shop"""
    arrival_time = sim.now
    
    # Check queue length - abandon if too long
    current_queue = len(baristas._waiters) if hasattr(baristas, '_waiters') else 0
    if current_queue > 10:
        metrics["abandoned"] += 1
        return
    
    metrics["max_queue_length"] = max(metrics["max_queue_length"], current_queue + 1)
    
    # Wait for barista
    baristas.acquire()
    wait_time = sim.now - arrival_time
    metrics["total_wait_time"] += wait_time
    
    # Take order
    order_time = max(0.5, gauss(ORDER_TIME_MEAN, ORDER_TIME_MEAN * 0.3))
    sim.sleep(order_time)
    
    # Prepare drink
    prep_time = max(1, gauss(PREP_TIME_MEAN, PREP_TIME_MEAN * 0.4))
    sim.sleep(prep_time)
    
    service_time = sim.now - arrival_time
    metrics["total_service_time"] += service_time
    metrics["customers_served"] += 1
    
    baristas.release()

def customer_generator():
    """Generate customers"""
    cid = 0
    while True:
        cid += 1
        inter_arrival = expovariate(CUSTOMER_ARRIVAL_RATE)
        sim.sleep(inter_arrival)
        metrics["customers_arrived"] += 1
        sim.process(customer_process, cid)

# Setup
sim = simulus.simulator()
baristas = sim.resource(capacity=NUM_BARISTAS)
sim.process(customer_generator)
sim.run(SIMULATION_TIME)

# Results
avg_wait = metrics["total_wait_time"] / metrics["customers_served"] if metrics["customers_served"] > 0 else 0
avg_service = metrics["total_service_time"] / metrics["customers_served"] if metrics["customers_served"] > 0 else 0

results = {{
    "customers_arrived": metrics["customers_arrived"],
    "customers_served": metrics["customers_served"],
    "abandoned": metrics["abandoned"],
    "service_rate": round(metrics["customers_served"] / metrics["customers_arrived"], 4) if metrics["customers_arrived"] > 0 else 0,
    "avg_wait_time": round(avg_wait, 4),
    "avg_total_time": round(avg_service, 4),
    "max_queue_length": metrics["max_queue_length"],
    "throughput_per_hour": round(metrics["customers_served"] / (SIMULATION_TIME / 60), 2)
}}

print(json.dumps(results, indent=2))
'''
    },
    
    "bank_teller": {
        "name": "Bank Teller System",
        "description": "Bank with multiple tellers, separate queues for different transaction types",
        "parameters": {
            "num_tellers": {"type": "int", "default": 3, "description": "Number of bank tellers"},
            "customer_arrival_rate": {"type": "float", "default": 0.3, "description": "Customers per minute"},
            "transaction_types": {"type": "dict", "default": {"deposit": 0.4, "withdrawal": 0.3, "loan": 0.2, "inquiry": 0.1}, "description": "Transaction type distribution"},
            "simulation_time": {"type": "float", "default": 480, "description": "Simulation duration (minutes)"},
            "seed": {"type": "int", "default": 42, "description": "Random seed"}
        },
        "code": '''
import simulus
from random import seed, expovariate, random, choice

NUM_TELLERS = {num_tellers}
CUSTOMER_ARRIVAL_RATE = {customer_arrival_rate}
TRANSACTION_TYPES = {transaction_types}
SIMULATION_TIME = {simulation_time}
SEED = {seed}

seed(SEED)

# Service times by transaction type (mean minutes)
SERVICE_TIMES = {{
    "deposit": 5,
    "withdrawal": 4,
    "loan": 15,
    "inquiry": 3
}}

metrics = {{
    "customers_arrived": 0,
    "customers_served": 0,
    "wait_times": [],
    "service_times": [],
    "by_transaction_type": {{t: {{"count": 0, "wait_time": 0, "service_time": 0}} for t in SERVICE_TIMES}}
}}

def get_transaction_type():
    r = random()
    cumulative = 0
    for ttype, prob in TRANSACTION_TYPES.items():
        cumulative += prob
        if r <= cumulative:
            return ttype
    return "deposit"

def customer_process(cid):
    arrival_time = sim.now
    ttype = get_transaction_type()
    
    tellers.acquire()
    wait_time = sim.now - arrival_time
    
    # Service time based on transaction type
    base_time = SERVICE_TIMES.get(ttype, 5)
    service_time = max(1, base_time + random() * base_time * 0.4 - base_time * 0.2)
    sim.sleep(service_time)
    
    tellers.release()
    
    metrics["customers_served"] += 1
    metrics["wait_times"].append(wait_time)
    metrics["service_times"].append(service_time)
    metrics["by_transaction_type"][ttype]["count"] += 1
    metrics["by_transaction_type"][ttype]["wait_time"] += wait_time
    metrics["by_transaction_type"][ttype]["service_time"] += service_time

def customer_generator():
    cid = 0
    while True:
        cid += 1
        inter_arrival = expovariate(CUSTOMER_ARRIVAL_RATE)
        sim.sleep(inter_arrival)
        metrics["customers_arrived"] += 1
        sim.process(customer_process, cid)

sim = simulus.simulator()
tellers = sim.resource(capacity=NUM_TELLERS)
sim.process(customer_generator)
sim.run(SIMULATION_TIME)

# Compute results
avg_wait = sum(metrics["wait_times"]) / len(metrics["wait_times"]) if metrics["wait_times"] else 0
avg_service = sum(metrics["service_times"]) / len(metrics["service_times"]) if metrics["service_times"] else 0

# Transaction type breakdown
type_breakdown = {{}}
for ttype, data in metrics["by_transaction_type"].items():
    if data["count"] > 0:
        type_breakdown[ttype] = {{
            "count": data["count"],
            "avg_wait": round(data["wait_time"] / data["count"], 2),
            "avg_service": round(data["service_time"] / data["count"], 2)
        }}

results = {{
    "customers_arrived": metrics["customers_arrived"],
    "customers_served": metrics["customers_served"],
    "avg_wait_time": round(avg_wait, 4),
    "avg_service_time": round(avg_service, 4),
    "total_time_avg": round(avg_wait + avg_service, 4),
    "by_transaction_type": type_breakdown,
    "teller_utilization": round(sum(metrics["service_times"]) / (SIMULATION_TIME * NUM_TELLERS), 4)
}}

print(json.dumps(results, indent=2))
'''
    },
    
    "manufacturing_line": {
        "name": "Manufacturing Production Line",
        "description": "Multi-stage manufacturing line with workstations and buffers",
        "parameters": {
            "num_stations": {"type": "int", "default": 4, "description": "Number of production stations"},
            "arrival_rate": {"type": "float", "default": 0.2, "description": "Raw material arrivals per minute"},
            "station_times": {"type": "list", "default": [5, 8, 6, 4], "description": "Processing time at each station (minutes)"},
            "buffer_sizes": {"type": "list", "default": [5, 5, 5, 5], "description": "Buffer capacity between stations"},
            "simulation_time": {"type": "float", "default": 1000, "description": "Simulation duration (minutes)"},
            "seed": {"type": "int", "default": 42, "description": "Random seed"}
        },
        "code": '''
import simulus
from random import seed, expovariate, gauss

NUM_STATIONS = {num_stations}
ARRIVAL_RATE = {arrival_rate}
STATION_TIMES = {station_times}
BUFFER_SIZES = {buffer_sizes}
SIMULATION_TIME = {simulation_time}
SEED = {seed}

seed(SEED)

metrics = {{
    "parts_entered": 0,
    "parts_completed": 0,
    "blocked_at_station": [0] * NUM_STATIONS,
    "station_utilization": [0] * NUM_STATIONS,
    "cycle_times": [],
    "wip_levels": []
}}

def station_process(station_id, part_id, entry_time):
    """Process a part at a station"""
    station = stations[station_id]
    base_time = STATION_TIMES[station_id] if station_id < len(STATION_TIMES) else 5
    
    # Processing time with variability
    proc_time = max(1, gauss(base_time, base_time * 0.2))
    
    station["resource"].acquire()
    station["busy_time"] += proc_time
    sim.sleep(proc_time)
    station["resource"].release()
    
    # Move to next station or complete
    if station_id + 1 < NUM_STATIONS:
        # Check if next buffer has space
        next_buffer = buffers[station_id + 1]
        if len(next_buffer._items) < BUFFER_SIZES[station_id + 1] if hasattr(next_buffer, '_items') else True:
            next_buffer.put(part_id)
        else:
            metrics["blocked_at_station"][station_id] += 1
    else:
        # Completed
        cycle_time = sim.now - entry_time
        metrics["cycle_times"].append(cycle_time)
        metrics["parts_completed"] += 1

def material_generator():
    """Generate raw materials"""
    part_id = 0
    while True:
        part_id += 1
        inter_arrival = expovariate(ARRIVAL_RATE)
        sim.sleep(inter_arrival)
        
        # Check if first buffer has space
        if len(buffers[0]._items) < BUFFER_SIZES[0] if hasattr(buffers[0], '_items') else True:
            buffers[0].put(part_id)
            metrics["parts_entered"] += 1
            entry_time = sim.now
            sim.process(station_process, 0, part_id, entry_time)

def buffer_monitor():
    """Monitor WIP levels"""
    while True:
        sim.sleep(10)
        total_wip = sum(len(b._items) if hasattr(b, '_items') else 0 for b in buffers)
        total_wip += sum(1 for s in stations if s["resource"]._n if hasattr(s["resource"], '_n') else 0)
        metrics["wip_levels"].append(total_wip)

# Setup
sim = simulus.simulator()

# Create buffers between stations
buffers = [sim.store(capacity=BUFFER_SIZES[i]) for i in range(NUM_STATIONS)]

# Create station resources
stations = [{{
    "resource": sim.resource(capacity=1),
    "busy_time": 0
}} for _ in range(NUM_STATIONS)]

sim.process(material_generator)
sim.process(buffer_monitor)
sim.run(SIMULATION_TIME)

# Results
avg_cycle = sum(metrics["cycle_times"]) / len(metrics["cycle_times"]) if metrics["cycle_times"] else 0
avg_wip = sum(metrics["wip_levels"]) / len(metrics["wip_levels"]) if metrics["wip_levels"] else 0

station_util = []
for i, station in enumerate(stations):
    util = station["busy_time"] / SIMULATION_TIME
    station_util.append(round(util, 4))

results = {{
    "parts_entered": metrics["parts_entered"],
    "parts_completed": metrics["parts_completed"],
    "yield_rate": round(metrics["parts_completed"] / max(1, metrics["parts_entered"]), 4),
    "avg_cycle_time": round(avg_cycle, 4),
    "avg_wip": round(avg_wip, 4),
    "throughput_per_hour": round(metrics["parts_completed"] / (SIMULATION_TIME / 60), 2),
    "station_utilization": station_util,
    "blocked_events": metrics["blocked_at_station"]
}}

print(json.dumps(results, indent=2))
'''
    }
}


# =============================================================================
# Helper Functions
# =============================================================================

def parse_description_to_model(description: str) -> tuple[str, dict]:
    """
    Parse a natural language description to determine the best model template
    and extract parameters.
    """
    desc_lower = description.lower()
    
    # Determine model type based on keywords
    if any(kw in desc_lower for kw in ["coffee", "cafe", "barista", "espresso", "latte"]):
        template_key = "coffee_shop"
        params = extract_coffee_shop_params(desc_lower)
    elif any(kw in desc_lower for kw in ["bank", "teller", "loan", "deposit", "withdrawal"]):
        template_key = "bank_teller"
        params = extract_bank_params(desc_lower)
    elif any(kw in desc_lower for kw in ["manufacturing", "factory", "production", "assembly", "workstation"]):
        template_key = "manufacturing_line"
        params = extract_manufacturing_params(desc_lower)
    else:
        # Default to M/M/1 queue
        template_key = "mm1_queue"
        params = extract_mm1_params(desc_lower)
    
    return template_key, params


def extract_number_before(text: str, keyword: str) -> Optional[int]:
    """Extract a number appearing before a keyword"""
    pattern = rf'(\d+)\s*{keyword}'
    match = re.search(pattern, text)
    if match:
        return int(match.group(1))
    return None


def extract_number_after(text: str, keyword: str) -> Optional[int]:
    """Extract a number appearing after a keyword"""
    pattern = rf'{keyword}\s*(\d+)'
    match = re.search(pattern, text)
    if match:
        return int(match.group(1))
    return None


def extract_float_before(text: str, keyword: str) -> Optional[float]:
    """Extract a float appearing before a keyword"""
    pattern = rf'(\d+\.?\d*)\s*{keyword}'
    match = re.search(pattern, text)
    if match:
        return float(match.group(1))
    return None


def extract_coffee_shop_params(desc: str) -> dict:
    """Extract coffee shop specific parameters"""
    params = {}
    
    # Number of baristas
    num_baristas = extract_number_before(desc, "barista")
    if num_baristas:
        params["num_baristas"] = num_baristas
    
    # Arrival rate
    if "per minute" in desc or "per min" in desc:
        rate = extract_float_before(desc, "per")
        if rate:
            params["customer_arrival_rate"] = rate
    elif "per hour" in desc or "per hr" in desc:
        rate = extract_float_before(desc, "per")
        if rate:
            params["customer_arrival_rate"] = rate / 60  # Convert to per minute
    
    # Simulation time
    if "hour" in desc:
        hours = extract_number_before(desc, "hour")
        if hours:
            params["simulation_time"] = hours * 60
    
    return params


def extract_bank_params(desc: str) -> dict:
    """Extract bank teller specific parameters"""
    params = {}
    
    # Number of tellers
    num_tellers = extract_number_before(desc, "teller")
    if num_tellers:
        params["num_tellers"] = num_tellers
    
    # Arrival rate
    if "per minute" in desc or "per min" in desc:
        rate = extract_float_before(desc, "per")
        if rate:
            params["customer_arrival_rate"] = rate
    elif "per hour" in desc:
        rate = extract_float_before(desc, "per")
        if rate:
            params["customer_arrival_rate"] = rate / 60
    
    return params


def extract_manufacturing_params(desc: str) -> dict:
    """Extract manufacturing line specific parameters"""
    params = {}
    
    # Number of stations
    num_stations = extract_number_before(desc, "station")
    if num_stations:
        params["num_stations"] = num_stations
    
    return params


def extract_mm1_params(desc: str) -> dict:
    """Extract M/M/1 queue specific parameters"""
    params = {}
    
    # Try to find arrival rate
    if "arrival" in desc:
        rate = extract_float_before(desc, "arrival") or extract_number_after(desc, "arrival rate")
        if rate:
            params["arrival_rate"] = rate
    
    # Try to find service rate
    if "service" in desc:
        rate = extract_float_before(desc, "service") or extract_number_after(desc, "service rate")
        if rate:
            params["service_rate"] = rate
    
    return params


def generate_simulus_code(template_key: str, params: dict) -> str:
    """Generate Simulus Python code from template and parameters"""
    template = MODEL_TEMPLATES[template_key]
    code_template = template["code"]
    
    # Merge with defaults
    final_params = {}
    for key, config in template["parameters"].items():
        final_params[key] = params.get(key, config["default"])
    
    # Format the code template
    try:
        code = code_template.format(**final_params)
    except KeyError as e:
        # Fallback to safe formatting
        code = code_template
        for key, value in final_params.items():
            code = code.replace(f"{{{key}}}", str(value))
    
    return code


def execute_simulus_code(code: str, duration: float = None, extra_params: dict = None) -> dict:
    """
    Execute Simulus code safely and return metrics.
    """
    # Create isolated namespace
    namespace = {
        "simulus": simulus,
        "json": json,
        "__name__": "__main__",
    }
    
    # Add random and math modules
    import random
    import math
    namespace["random"] = random
    namespace["math"] = math
    namespace["seed"] = random.seed
    namespace["expovariate"] = random.expovariate
    namespace["gauss"] = random.gauss
    namespace["choice"] = random.choice
    
    # Capture stdout
    stdout_capture = StringIO()
    stderr_capture = StringIO()
    
    try:
        with redirect_stdout(stdout_capture), redirect_stderr(stderr_capture):
            exec(code, namespace)
        
        # Try to parse JSON output
        output = stdout_capture.getvalue()
        
        # Look for JSON in output
        json_match = re.search(r'\{[\s\S]*\}', output)
        if json_match:
            try:
                results = json.loads(json_match.group())
                return {
                    "success": True,
                    "metrics": results,
                    "raw_output": output,
                    "stderr": stderr_capture.getvalue()
                }
            except json.JSONDecodeError:
                pass
        
        # Return raw output if JSON parsing fails
        return {
            "success": True,
            "metrics": {},
            "raw_output": output,
            "stderr": stderr_capture.getvalue()
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "traceback": traceback.format_exc(),
            "stderr": stderr_capture.getvalue()
        }


def explain_metrics_natural_language(metrics: dict, query: str) -> str:
    """Generate natural language explanation of simulation results"""
    
    explanations = []
    
    # General overview
    if "total_arrivals" in metrics or "customers_arrived" in metrics:
        total = metrics.get("total_arrivals") or metrics.get("customers_arrived")
        explanations.append(f"The simulation processed {total} arrivals.")
    
    # Service metrics
    if "customers_served" in metrics or "total_departures" in metrics:
        served = metrics.get("customers_served") or metrics.get("total_departures")
        explanations.append(f"Of these, {served} were successfully served.")
    
    # Wait time analysis
    if "avg_wait_time" in metrics:
        wait = metrics["avg_wait_time"]
        explanations.append(f"Customers waited an average of {wait:.2f} time units.")
        
        if wait < 1:
            explanations.append("This indicates excellent service with minimal waiting.")
        elif wait < 5:
            explanations.append("Wait times are reasonable for this type of system.")
        else:
            explanations.append("Consider adding more resources to reduce wait times.")
    
    # Utilization
    if "server_utilization" in metrics:
        util = metrics["server_utilization"]
        explanations.append(f"Server utilization was {util*100:.1f}%.")
        
        if util < 0.5:
            explanations.append("The server is underutilized - you could handle more load or reduce resources.")
        elif util < 0.8:
            explanations.append("Utilization is in a healthy range.")
        else:
            explanations.append("The server is heavily utilized - consider adding capacity to prevent bottlenecks.")
    
    # Throughput
    if "throughput" in metrics or "throughput_per_hour" in metrics:
        throughput = metrics.get("throughput") or metrics.get("throughput_per_hour")
        unit = "per hour" if "throughput_per_hour" in metrics else "per time unit"
        explanations.append(f"System throughput: {throughput:.2f} customers {unit}.")
    
    # Queue analysis
    if "avg_queue_length" in metrics:
        queue_len = metrics["avg_queue_length"]
        explanations.append(f"Average queue length: {queue_len:.2f} customers.")
    
    # Abandonment
    if "abandoned" in metrics and metrics["abandoned"] > 0:
        explanations.append(f"Note: {metrics['abandoned']} customers abandoned due to long waits.")
    
    # Manufacturing specific
    if "parts_completed" in metrics:
        explanations.append(f"Production completed {metrics['parts_completed']} parts.")
    if "yield_rate" in metrics:
        explanations.append(f"Production yield: {metrics['yield_rate']*100:.1f}%.")
    if "avg_cycle_time" in metrics:
        explanations.append(f"Average cycle time through the line: {metrics['avg_cycle_time']:.2f} time units.")
    
    # Transaction breakdown
    if "by_transaction_type" in metrics:
        explanations.append("\nBreakdown by transaction type:")
        for ttype, data in metrics["by_transaction_type"].items():
            explanations.append(f"  - {ttype}: {data.get('count', 0)} transactions, avg wait {data.get('avg_wait', 0):.2f}")
    
    # Answer specific query
    if query:
        query_lower = query.lower()
        if "bottleneck" in query_lower:
            if "station_utilization" in metrics:
                utils = metrics["station_utilization"]
                max_util = max(utils)
                bottleneck_idx = utils.index(max_util)
                explanations.append(f"\nBottleneck analysis: Station {bottleneck_idx + 1} has the highest utilization at {max_util*100:.1f}%.")
        elif "improve" in query_lower or "optimize" in query_lower:
            explanations.append("\nOptimization suggestions:")
            if "server_utilization" in metrics and metrics["server_utilization"] > 0.8:
                explanations.append("- Add more servers to reduce utilization")
            if "avg_wait_time" in metrics and metrics["avg_wait_time"] > 5:
                explanations.append("- Consider faster service times or additional capacity")
            if "abandoned" in metrics and metrics["abandoned"] > 0:
                explanations.append("- Implement queue management to reduce abandonment")
    
    return "\n".join(explanations) if explanations else "No specific insights available for these metrics."


# =============================================================================
# MCP Tools
# =============================================================================

@mcp.tool()
def generate_model(description: str) -> str:
    """
    Takes a natural language description and returns Simulus Python code.
    
    Args:
        description: Natural language description of the simulation model
                    (e.g., "A coffee shop with 2 baristas serving 10 customers per hour")
    
    Returns:
        JSON string containing the generated Simulus code and model metadata
    """
    try:
        # Parse description to determine model type and parameters
        template_key, params = parse_description_to_model(description)
        template = MODEL_TEMPLATES[template_key]
        
        # Generate the code
        code = generate_simulus_code(template_key, params)
        
        result = {
            "success": True,
            "model_type": template_key,
            "model_name": template["name"],
            "description": template["description"],
            "parameters_used": params,
            "code": code,
            "message": f"Generated {template['name']} model based on your description."
        }
        
        return json.dumps(result, indent=2)
        
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e),
            "traceback": traceback.format_exc()
        }, indent=2)


@mcp.tool()
def run_simulation(code: str, duration: float = None, parameters: dict = None) -> str:
    """
    Executes Simulus code and returns simulation metrics.
    
    Args:
        code: Simulus Python code to execute
        duration: Optional simulation duration override (not used if code defines its own)
        parameters: Optional dictionary of parameters to inject into the code
    
    Returns:
        JSON string containing simulation results and metrics
    """
    try:
        # Execute the code
        result = execute_simulus_code(code, duration, parameters)
        
        # Add simulation ID for traceability
        result["simulation_id"] = str(uuid.uuid4())[:8]
        result["timestamp"] = datetime.now().isoformat()
        
        return json.dumps(result, indent=2)
        
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e),
            "traceback": traceback.format_exc()
        }, indent=2)


@mcp.tool()
def explain_results(metrics: dict, query: str = "") -> str:
    """
    Provides natural language interpretation of simulation results.
    
    Args:
        metrics: Dictionary of simulation metrics from run_simulation
        query: Optional specific question about the results
    
    Returns:
        Natural language explanation of the simulation results
    """
    try:
        explanation = explain_metrics_natural_language(metrics, query)
        
        result = {
            "success": True,
            "explanation": explanation,
            "query": query
        }
        
        return json.dumps(result, indent=2)
        
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e),
            "traceback": traceback.format_exc()
        }, indent=2)


@mcp.tool()
def list_examples() -> str:
    """
    Returns available example model templates.
    
    Returns:
        JSON string containing descriptions of all available model templates
    """
    try:
        examples = {}
        for key, template in MODEL_TEMPLATES.items():
            examples[key] = {
                "name": template["name"],
                "description": template["description"],
                "parameters": template["parameters"]
            }
        
        result = {
            "success": True,
            "count": len(examples),
            "examples": examples
        }
        
        return json.dumps(result, indent=2)
        
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e)
        }, indent=2)


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    # Run the MCP server
    mcp.run(transport='stdio')
