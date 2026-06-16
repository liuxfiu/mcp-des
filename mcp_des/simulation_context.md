# MCP-DES Simulation Context

## Simulus Framework Overview

Simulus is a Python-based discrete-event simulation (DES) framework using greenlet-based processes.

### Core Concepts

**Simulator**: The main simulation object that manages time and events.
```python
sim = simulus.simulator()
```

**Resources**: Limited capacity resources that entities acquire and release.
```python
resource = sim.resource(capacity=2)  # 2 servers
resource.acquire()
resource.release()
```

**Stores**: Countable inventory with put/get semantics.
```python
store = sim.store(capacity=100)
store.put(item)
item = store.get()
```

**Processes**: Greenlet-based simulation processes.
```python
def my_process():
    sim.sleep(10)  # Wait 10 time units
    
sim.process(my_process)
```

**Random Distributions**: Use Python's random module.
```python
from random import expovariate, gauss, uniform, seed
expovariate(0.1)  # Exponential with rate 0.1 (mean 10)
gauss(5, 1)       # Normal with mean 5, std 1
uniform(2, 5)     # Uniform between 2 and 5
```

## Available Primitives

### MMcQueue
Multi-server queue with Poisson arrivals and exponential service.

**Use for**: Call centers, coffee shops, hospital queues, any service system

**Key Parameters**:
- `arrival_rate`: Arrivals per time unit (e.g., 10 per hour)
- `service_rate`: Services per time unit per server (e.g., 4 per hour)
- `num_servers` (c): Number of parallel servers

**Rate Conversion**:
- "10 customers per hour" → arrival_rate = 10/60 = 0.167 per minute
- "5 minutes per customer" → service_rate = 1/5 = 0.2 per minute
- "2 baristas" → num_servers = 2

### InventorySystem
(s,S) inventory system with reorder point policy.

**Use for**: Warehouses, pharmacies, supply chain, stock management

**Key Parameters**:
- `initial_level`: Starting inventory
- `reorder_point` (s): Order when inventory ≤ this
- `order_up_to` (S): Order up to this level
- `lead_time`: Time between order and delivery

### AssemblyStation
Multi-input assembly with resource constraints.

**Use for**: Manufacturing lines, surgery preparation, multi-component processes

**Key Parameters**:
- `num_inputs`: Number of component types
- `components_per_assembly`: List of quantities needed
- `assembly_time`: Time to complete assembly

### ResourcePool
Generic resource pool with queue discipline.

**Use for**: Staff pools, equipment pools, general resource management

**Key Parameters**:
- `capacity`: Number of resources
- `queue_discipline`: FIFO, LIFO, or PRIORITY

### Store
Countable inventory store.

**Use for**: Buffers, staging areas, intermediate storage

**Key Parameters**:
- `capacity`: Maximum items
- `initial_level`: Starting items

### ForkJoin
Parallel processing with synchronization.

**Use for**: Parallel computing, distributed tasks, concurrent operations

### BatchProcess
Batch processing with timeout.

**Use for**: Bulk processing, batch manufacturing, group operations

## Time Unit Handling

**Always be explicit about time units**:
- Convert all rates to the same time base
- Common bases: minutes, hours, days
- Example: If arrival is "10 per hour" and service is "5 minutes", convert both to minutes

**Rate Calculations**:
```
Arrival rate λ = 1 / mean_interarrival_time
Service rate μ = 1 / mean_service_time
```

**Examples**:
- "10 customers per hour" in minutes: λ = 10/60 = 0.167 per minute
- "5 minutes service time" in minutes: μ = 1/5 = 0.2 per minute
- "2 per minute" in hours: λ = 2*60 = 120 per hour

## Domain Patterns

### Healthcare
- **Time scale**: Minutes
- **Common primitives**: MMcQueue (triage, treatment), ResourcePool (nurses, doctors), AssemblyStation (surgery prep)
- **Key metrics**: Wait times, throughput, resource utilization

### Manufacturing
- **Time scale**: Minutes to hours
- **Common primitives**: AssemblyStation, InventorySystem, BatchProcess
- **Key metrics**: Cycle time, work-in-progress, throughput

### Retail/Service
- **Time scale**: Minutes
- **Common primitives**: MMcQueue (checkout, service), InventorySystem (stock)
- **Key metrics**: Customer wait time, queue length, service level

### Supply Chain
- **Time scale**: Days
- **Common primitives**: InventorySystem, Store (warehouses), MMcQueue (transport)
- **Key metrics**: Stock levels, lead times, stockout frequency

## Code Generation Patterns

### Standard Template Structure
```python
def run_simulation(parameters=None):
    if parameters is None:
        parameters = {}
    
    seed(parameters.get("seed", 42))
    sim = simulus.simulator()
    metrics = {}
    
    # Create resources/stores
    resource = sim.resource(capacity=parameters.get("num_servers", 1))
    
    # Define entity process
    def entity_process():
        arrival_time = sim.now
        resource.acquire()
        wait_time = sim.now - arrival_time
        # ... service logic ...
        resource.release()
    
    # Define arrival process
    def arrival_process():
        while True:
            inter_arrival = expovariate(parameters.get("arrival_rate", 1.0))
            sim.sleep(inter_arrival)
            sim.process(entity_process)
    
    sim.process(arrival_process)
    sim.run(parameters.get("simulation_time", 1000))
    
    return {"metrics": metrics, "simulation_time": sim_time}
```

### Metrics Collection Pattern
```python
metrics["queue_name"] = {
    "arrivals": 0,
    "departures": 0,
    "wait_times": [],
    "queue_lengths": []
}

# In arrival process:
metrics["queue_name"]["arrivals"] += 1
metrics["queue_name"]["queue_lengths"].append(len(resource._waiters))

# In service process:
wait_time = sim.now - arrival_time
metrics["queue_name"]["wait_times"].append(wait_time)
metrics["queue_name"]["departures"] += 1
```

## Common Mistakes to Avoid

1. **Time unit mismatch**: Always convert rates to consistent time base
2. **Rate vs time**: arrival_rate = 1/mean_interarrival, not the time itself
3. **Resource capacity**: Don't forget to set capacity > 1 for multi-server
4. **Seed for reproducibility**: Always use seed() for deterministic results
5. **Metrics initialization**: Initialize metrics dict before processes use it

## Examples

### Coffee Shop
"A coffee shop with 2 baristas serving 10 customers per hour, taking 5 minutes each"

Parameters:
- num_servers = 2 (baristas)
- arrival_rate = 10/60 = 0.167 per minute
- service_rate = 1/5 = 0.2 per minute

### Hospital Triage
"An ER with triage (2 nurses) and treatment (3 doctors), 20 patients per hour"

Composition:
- Triage queue: MMcQueue with num_servers=2
- Treatment queue: MMcQueue with num_servers=3
- Connection: triage output → treatment input

### Warehouse
"A warehouse with 100 initial stock, reorder at 20, order up to 150, 3-day lead time"

Parameters:
- initial_level = 100
- reorder_point = 20
- order_up_to = 150
- lead_time = 3 days
