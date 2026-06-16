# MCP-DES Structured Output Schema

## Model Type Selection Guide

Choose the appropriate model type based on the description:

| Model Type | Use When | Example |
|------------|----------|---------|
| GGcQueue | Service systems with arrivals and processing (queues, servers, customers) | Coffee shop, call center, hospital triage |
| InventorySystem | Stock management with reorder points | Warehouse, pharmacy inventory |
| AssemblyStation | Manufacturing that assembles multiple components/parts into a product | Factory assembly line, circuit board manufacturing |
| ForkJoin | Parallel processing where tasks split and later synchronize | Parallel computing, synchronized workflows |
| BatchProcess | Processing items in batches with timeout | Batch manufacturing, bulk processing |
| JobRouter | Routing entities based on attributes | Job scheduling, packet routing |
| Sequencer | Ordering entities by priority or sequence | Priority queues, ordered processing |
| LoadBalancer | Distributing load across multiple targets | Load balancers, request distribution |

**Key Distinction - AssemblyStation vs ForkJoin:**
- AssemblyStation: Sequential assembly of parts into a product (e.g., "combining 6 parts into a circuit board")
- ForkJoin: Parallel processing that forks into branches and joins later (e.g., "parallel computation with synchronization")

## Response Schema Definition

The LLM MUST respond with valid JSON matching this exact schema:

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "required": ["intent", "parameters", "composition"],
  "properties": {
    "intent": {
      "type": "object",
      "required": ["model_type", "confidence", "reasoning"],
      "properties": {
        "model_type": {
          "type": "string",
          "enum": ["GGcQueue", "MMcQueue", "InventorySystem", "AssemblyStation", "ForkJoin", "BatchProcess", "JobRouter", "Sequencer", "LoadBalancer", "ResourcePool", "Store"]
        },
        "confidence": {
          "type": "number",
          "minimum": 0,
          "maximum": 1
        },
        "reasoning": {
          "type": "string"
        }
      }
    },
    "parameters": {
      "type": "object",
      "required": ["values", "missing_required"],
      "properties": {
        "values": {
          "type": "object",
          "description": "Extracted numeric parameters"
        },
        "missing_required": {
          "type": "array",
          "items": {"type": "string"}
        }
      }
    },
    "composition": {
      "type": "object",
      "required": ["is_multi_primitive", "stages"],
      "properties": {
        "is_multi_primitive": {
          "type": "boolean"
        },
        "stages": {
          "type": "array",
          "items": {
            "type": "object",
            "required": ["name", "model_type", "parameters"],
            "properties": {
              "name": {"type": "string"},
              "model_type": {"type": "string"},
              "parameters": {"type": "object"}
            }
          }
        }
      }
    }
  }
}
```

## Extraction Rules

### Rule 1: Sequential Stage Detection
If the description contains these patterns, set `is_multi_primitive: true`:
- "X followed by Y"
- "first... then..."
- "stage 1... stage 2"
- "triage... treatment"
- "check-in... security... boarding"

### Rule 2: Rate Conversions (MANDATORY)
Convert ALL time expressions to rates:

| Input Pattern | Output Parameter | Formula |
|--------------|------------------|---------|
| "X per hour" | arrival_rate | X / 60.0 |
| "X per minute" | arrival_rate | X |
| "Y minutes each" | service_rate | 1.0 / Y |
| "Y minutes service" | service_rate | 1.0 / Y |
| "Z seconds" | rate | 60.0 / Z |
| "every N minutes" | rate | 1.0 / N |

### Rule 3: Server/Resource Extraction
Extract counts from:
- "N servers" → num_servers: N
- "N baristas" → num_servers: N
- "N nurses" → num_servers: N
- "N agents" → num_servers: N

### Rule 4: Inventory Extraction
- "initial stock N" → initial_level: N
- "reorder at N" → reorder_point: N
- "order up to N" → order_up_to: N
- "N day lead time" → lead_time: N

### Rule 5: Distribution Type Extraction (for GGcQueue)
When the description specifies a distribution type, extract it as service_dist or arrival_dist:

| Input Pattern | Output Parameter | Value Format |
|--------------|------------------|--------------|
| "deterministic X minutes" | service_dist | {"type": "deterministic", "value": X} |
| "uniform between X and Y" | service_dist | {"type": "uniform", "low": X, "high": Y} |
| "exponential" or no distribution specified | service_rate | 1.0 / mean_time |
| "lognormal with mean X, sigma Y" | service_dist | {"type": "lognormal", "mean": X, "sigma": Y} |
| "triangular min X, mode Y, max Z" | service_dist | {"type": "triangular", "low": X, "mode": Y, "high": Z} |

**Important**: When a specific distribution is mentioned (deterministic, uniform, lognormal, triangular), use service_dist/arrival_dist instead of service_rate/arrival_rate.

### Rule 6: Multi-Stage Parameter Extraction
For multi-stage scenarios (indicated by "then", "followed by", multiple stages), extract parameters for EACH stage:

| Input Pattern | Output Parameter | Example |
|--------------|------------------|---------|
| "stage_name (N servers/chefs/doctors)" | stage_name_num_servers | food_preparation_num_servers: 2 |
| "stage_name (X minutes)" | stage_name_service_rate | food_preparation_service_rate: 0.2 |

**Important**: Prefix the parameter name with the stage name for multi-stage scenarios.

## Examples

### Example 1: Simple Queue
Input: "Coffee shop with 2 baristas, 10 customers per hour, 5 minute service"

```json
{
  "intent": {
    "model_type": "GGcQueue",
    "confidence": 0.95,
    "reasoning": "Service system with multiple servers and arrivals"
  },
  "parameters": {
    "values": {
      "num_servers": 2,
      "arrival_rate": 0.167,
      "service_rate": 0.2
    },
    "missing_required": []
  },
  "composition": {
    "is_multi_primitive": false,
    "stages": [
      {
        "name": "coffee_shop",
        "model_type": "GGcQueue",
        "parameters": {
          "num_servers": 2,
          "arrival_rate": 0.167,
          "service_rate": 0.2
        }
      }
    ]
  }
}
```

### Example 2: Multi-Stage Hospital
Input: "Hospital with triage (2 nurses, 5 min) then treatment (3 doctors, 20 min), 15 patients/hour"

```json
{
  "intent": {
    "model_type": "GGcQueue",
    "confidence": 0.9,
    "reasoning": "Sequential service stages with different resources"
  },
  "parameters": {
    "values": {
      "arrival_rate": 0.25
    },
    "missing_required": []
  },
  "composition": {
    "is_multi_primitive": true,
    "stages": [
      {
        "name": "triage",
        "model_type": "GGcQueue",
        "parameters": {
          "num_servers": 2,
          "arrival_rate": 0.25,
          "service_rate": 0.2
        }
      },
      {
        "name": "treatment",
        "model_type": "GGcQueue",
        "parameters": {
          "num_servers": 3,
          "service_rate": 0.05
        }
      }
    ]
  }
}
```

### Example 3: Inventory System
Input: "Warehouse with initial stock 100, reorder at 20, order up to 150, 3 day lead time"

```json
{
  "intent": {
    "model_type": "InventorySystem",
    "confidence": 0.95,
    "reasoning": "Inventory management with reorder point policy"
  },
  "parameters": {
    "values": {
      "initial_level": 100,
      "reorder_point": 20,
      "order_up_to": 150,
      "lead_time": 3
    },
    "missing_required": ["demand_rate"]
  },
  "composition": {
    "is_multi_primitive": false,
    "stages": [
      {
        "name": "warehouse",
        "model_type": "InventorySystem",
        "parameters": {
          "initial_level": 100,
          "reorder_point": 20,
          "order_up_to": 150,
          "lead_time": 3
        }
      }
    ]
  }
}
```

### Example 4: Load Balancer
Input: "Cloud system with load balancer distributing to 4 servers using round-robin, 100ms processing"

```json
{
  "intent": {
    "model_type": "LoadBalancer",
    "confidence": 0.9,
    "reasoning": "Explicit load balancing with distribution strategy"
  },
  "parameters": {
    "values": {
      "num_targets": 4,
      "strategy": "round_robin",
      "service_rate": 600
    },
    "missing_required": ["arrival_rate"]
  },
  "composition": {
    "is_multi_primitive": false,
    "stages": [
      {
        "name": "load_balancer",
        "model_type": "LoadBalancer",
        "parameters": {
          "num_targets": 4,
          "strategy": "round_robin",
          "service_rate": 600
        }
      }
    ]
  }
}
```

## Common Mistakes to Avoid

1. **Don't return time values** - Always convert to rates
   - ❌ "service_time": 5
   - ✅ "service_rate": 0.2

2. **Don't ignore units** - Convert everything to per-minute rates
   - ❌ "arrival_rate": 10 (per hour)
   - ✅ "arrival_rate": 0.167 (per minute)

3. **Don't miss sequential stages** - Look for "followed by", "then", "stage"
   - ❌ Single MMcQueue for "triage then treatment"
   - ✅ Two MMcQueue stages with is_multi_primitive: true

4. **Don't forget required parameters** - Check schema for each model type
