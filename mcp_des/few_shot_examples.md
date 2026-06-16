# MCP-DES Few-Shot Examples for LLM

## Example 1: Simple MMcQueue (Coffee Shop)
**Description**: "A coffee shop with 2 baristas serving customers every 3 minutes on average"

**Analysis**:
```json
{
  "intent": {
    "model_type": "MMcQueue",
    "confidence": 0.95,
    "alternatives": [],
    "reasoning": "Service system with multiple servers and customer arrivals"
  },
  "parameters": {
    "parameters": {
      "num_servers": 2,
      "arrival_rate": 0.333,
      "service_rate": 0.333
    },
    "distributions": {
      "inter_arrival": {
        "type": "exponential",
        "params": [0.333],
        "unit": "per_minute"
      },
      "service_time": {
        "type": "exponential", 
        "params": [0.333],
        "unit": "per_minute"
      }
    },
    "time_units": {
      "arrival_rate": "per_minute",
      "service_rate": "per_minute"
    },
    "missing_required": [],
    "extraction_notes": [
      "2 baristas → num_servers=2",
      "every 3 minutes → arrival_rate=1/3=0.333 per minute",
      "3 minutes service → service_rate=1/3=0.333 per minute"
    ]
  },
  "missing_info": [],
  "clarifying_questions": [],
  "suggested_composition": ["MMcQueue"]
}
```

## Example 2: Multi-Stage Hospital (Triage → Treatment)
**Description**: "A hospital emergency room with triage (2 nurses) followed by treatment (3 doctors), 15 patients arrive per hour"

**Analysis**:
```json
{
  "intent": {
    "model_type": "MMcQueue",
    "confidence": 0.9,
    "alternatives": [],
    "reasoning": "Multi-stage service system with sequential processing"
  },
  "parameters": {
    "parameters": {
      "triage_num_servers": 2,
      "treatment_num_servers": 3,
      "arrival_rate": 0.25
    },
    "distributions": {},
    "time_units": {},
    "missing_required": ["triage_service_rate", "treatment_service_rate"],
    "extraction_notes": [
      "2 nurses in triage → triage_num_servers=2",
      "3 doctors in treatment → treatment_num_servers=3", 
      "15 patients/hour → arrival_rate=15/60=0.25 per minute"
    ]
  },
  "missing_info": ["Triage service time", "Treatment service time"],
  "clarifying_questions": [
    "How long does triage typically take?",
    "How long does treatment typically take?"
  ],
  "suggested_composition": ["MMcQueue(triage)", "MMcQueue(treatment)"]
}
```

## Example 3: Inventory System with Reorder Policy
**Description**: "A warehouse with initial stock of 100, reorder point at 20, order up to 150, 3-day lead time"

**Analysis**:
```json
{
  "intent": {
    "model_type": "InventorySystem",
    "confidence": 0.95,
    "alternatives": [],
    "reasoning": "Inventory management with reorder point policy"
  },
  "parameters": {
    "parameters": {
      "initial_level": 100,
      "reorder_point": 20,
      "order_up_to": 150,
      "lead_time": 3
    },
    "distributions": {},
    "time_units": {
      "lead_time": "days"
    },
    "missing_required": ["demand_rate"],
    "extraction_notes": [
      "initial stock 100 → initial_level=100",
      "reorder at 20 → reorder_point=20",
      "order up to 150 → order_up_to=150",
      "3-day lead time → lead_time=3"
    ]
  },
  "missing_info": ["Customer demand rate or pattern"],
  "clarifying_questions": [
    "What is the customer demand rate (items per day)?",
    "Is demand constant or variable?"
  ],
  "suggested_composition": ["InventorySystem"]
}
```

## Example 4: Load Balancer for Cloud Computing
**Description**: "A cloud system with a load balancer distributing requests to 4 servers using round-robin, each server takes 100ms to process"

**Analysis**:
```json
{
  "intent": {
    "model_type": "LoadBalancer",
    "confidence": 0.95,
    "alternatives": [{"model_type": "MMcQueue", "confidence": 0.6}],
    "reasoning": "Explicit load balancing across multiple servers with distribution strategy"
  },
  "parameters": {
    "parameters": {
      "num_targets": 4,
      "strategy": "round_robin",
      "service_rate": 600
    },
    "distributions": {},
    "time_units": {
      "service_rate": "per_minute"
    },
    "missing_required": ["arrival_rate"],
    "extraction_notes": [
      "4 servers → num_targets=4",
      "round-robin → strategy='round_robin'",
      "100ms processing → service_rate=600 per minute (60/0.1=600)"
    ]
  },
  "missing_info": ["Request arrival rate"],
  "clarifying_questions": [
    "How many requests arrive per second or minute?"
  ],
  "suggested_composition": ["LoadBalancer", "MMcQueue(servers)"]
}
```

## Example 5: Job Router for Manufacturing
**Description**: "A job shop that routes urgent jobs to fast track (2 machines) and standard jobs to normal processing (5 machines)"

**Analysis**:
```json
{
  "intent": {
    "model_type": "JobRouter",
    "confidence": 0.9,
    "alternatives": [{"model_type": "MMcQueue", "confidence": 0.5}],
    "reasoning": "Routing based on job priority/urgency to different processing paths"
  },
  "parameters": {
    "parameters": {
      "routing_attribute": "priority",
      "fast_track_servers": 2,
      "normal_servers": 5
    },
    "distributions": {},
    "time_units": {},
    "missing_required": ["routing_rules", "arrival_rate", "service_rates"],
    "extraction_notes": [
      "urgent vs standard → routing by priority attribute",
      "2 fast track machines → fast_track_servers=2",
      "5 normal machines → normal_servers=5"
    ]
  },
  "missing_info": ["Job arrival rate", "Processing times for each track", "Percentage of urgent jobs"],
  "clarifying_questions": [
    "What percentage of jobs are urgent?",
    "How long does fast track processing take?",
    "How long does normal processing take?"
  ],
  "suggested_composition": ["JobRouter", "MMcQueue(fast_track)", "MMcQueue(normal)"]
}
```

## Example 6: Sequencer for Assembly Line
**Description**: "An assembly line that processes jobs in order by sequence number, releasing batches of 10 every 30 minutes"

**Analysis**:
```json
{
  "intent": {
    "model_type": "Sequencer",
    "confidence": 0.9,
    "alternatives": [{"model_type": "BatchProcess", "confidence": 0.7}],
    "reasoning": "Ordering by sequence number with batch release"
  },
  "parameters": {
    "parameters": {
      "sequence_attribute": "sequence_number",
      "batch_size": 10,
      "max_wait_time": 30
    },
    "distributions": {},
    "time_units": {
      "max_wait_time": "minutes"
    },
    "missing_required": ["processing_time"],
    "extraction_notes": [
      "order by sequence number → sequence_attribute='sequence_number'",
      "batches of 10 → batch_size=10",
      "every 30 minutes → max_wait_time=30"
    ]
  },
  "missing_info": ["Assembly processing time"],
  "clarifying_questions": [
    "How long does assembly take per batch?"
  ],
  "suggested_composition": ["Sequencer", "AssemblyStation"]
}
```

## Example 7: Fork-Join Parallel Processing
**Description**: "A parallel computing system where jobs split into 4 branches, each processed by a different server, and results merged"

**Analysis**:
```json
{
  "intent": {
    "model_type": "ForkJoin",
    "confidence": 0.95,
    "alternatives": [],
    "reasoning": "Explicit fork-join pattern with parallel branches and synchronization"
  },
  "parameters": {
    "parameters": {
      "num_branches": 4,
      "branch_capacities": [1, 1, 1, 1]
    },
    "distributions": {},
    "time_units": {},
    "missing_required": ["service_time_dists"],
    "extraction_notes": [
      "4 branches → num_branches=4",
      "each server → branch_capacities=[1,1,1,1]"
    ]
  },
  "missing_info": ["Service time for each branch"],
  "clarifying_questions": [
    "What is the processing time for each branch?",
    "Are all branches identical or different?"
  ],
  "suggested_composition": ["ForkJoin"]
}
```

## Rate Conversion Reference

Always convert time descriptions to rates:
- "X per hour" → rate = X/60 per minute
- "Y minutes each" → rate = 1/Y per minute  
- "Z seconds" → rate = 60/Z per minute
- "every N minutes" → rate = 1/N per minute

Examples:
- "10 customers per hour" → arrival_rate = 10/60 = 0.167 per minute
- "5 minutes service" → service_rate = 1/5 = 0.2 per minute
- "100ms processing" → service_rate = 60/0.1 = 600 per minute
