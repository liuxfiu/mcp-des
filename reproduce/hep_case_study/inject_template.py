#!/usr/bin/env python3
"""
Inject FlexibleTheatreSession template into MCP-DES registry
Run this on the host to add the HEP-specific template
"""

import sys
import os

# Add simulus-mcp to path
sys.path.insert(0, '/tmp/simulus-mcp-experiment')

from mcp_des.dynamic_generator import DynamicTemplateGenerator, get_template_registry

# Read the template code
with open('/tmp/simulus-mcp-experiment/wsc26-paper/flexible_theatre_session_template.py', 'r') as f:
    template_code = f.read()

# Create template proposal
proposal = {
    "name": "FlexibleTheatreSession",
    "description": "Theatre session with flexible 2P_or_1R allocation for orthopaedic surgeries",
    "primitives_used": ["ResourcePool", "Process"],
    "parameters": {
        "num_theatres": {"type": "int", "default": 4, "min": 1, "max": 20},
        "daily_schedule": {"type": "list", "default": ["2P_or_1R", "2P_or_1R", "1P"]},
        "primary_mix": {"type": "dict", "default": {"p_hip": 0.51, "p_knee": 0.38, "uni_knee": 0.11}},
        "revision_mix": {"type": "dict", "default": {"r_hip": 0.55, "r_knee": 0.45}},
        "surgery_durations": {"type": "dict", "default": {"p_hip": 2.5, "p_knee": 2.3, "uni_knee": 1.8, "r_hip": 5.0, "r_knee": 4.8}},
        "simulation_days": {"type": "int", "default": 70, "min": 1, "max": 365},
        "warmup_days": {"type": "int", "default": 35, "min": 0, "max": 100},
        "seed": {"type": "int", "default": 42, "min": 0, "max": 1000000}
    },
    "code": template_code
}

# Get generator and add to registry
gen = DynamicTemplateGenerator()
gen.registry["FlexibleTheatreSession"] = proposal

print(f"Added FlexibleTheatreSession to registry")
print(f"Available templates: {list(gen.registry.keys())}")

# Also update the global registry
import mcp_des.dynamic_generator as dg
dg._generator = gen

print("Template injection complete!")
