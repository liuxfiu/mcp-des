"""
Post-processing parameter extraction for LLM responses.
Uses regex patterns to extract numeric values from descriptions.
"""

import re
from typing import Dict, Any, Tuple


def extract_parameters_from_description(description: str, model_type: str) -> Dict[str, Any]:
    """
    Extract parameters from description using regex patterns.
    This is a fallback when LLM extraction fails.
    """
    params = {}
    desc_lower = description.lower()
    
    if model_type in ["GGcQueue", "MMcQueue"]:
        # Extract num_servers
        server_patterns = [
            r'(\d+)\s+(?:server|barista|nurse|doctor|agent|staff|worker)',
            r'(\d+)\s+parallel',
        ]
        for pattern in server_patterns:
            match = re.search(pattern, desc_lower)
            if match:
                params['num_servers'] = int(match.group(1))
                break
        
        # Extract arrival rate
        arrival_patterns = [
            (r'(\d+(?:\.\d+)?)\s+customers?\s+per\s+hour', lambda x: float(x) / 60),
            (r'(\d+(?:\.\d+)?)\s+arrivals?\s+per\s+hour', lambda x: float(x) / 60),
            (r'(\d+(?:\.\d+)?)\s+patients?\s+per\s+hour', lambda x: float(x) / 60),
            (r'(\d+(?:\.\d+)?)\s+calls?\s+per\s+hour', lambda x: float(x) / 60),
            (r'(\d+(?:\.\d+)?)\s+requests?\s+per\s+hour', lambda x: float(x) / 60),
            (r'(\d+(?:\.\d+)?)\s+jobs?\s+per\s+hour', lambda x: float(x) / 60),
            (r'arrival\s+rate\s+(?:of\s+)?(\d+(?:\.\d+)?)', lambda x: float(x)),
        ]
        for pattern, converter in arrival_patterns:
            match = re.search(pattern, desc_lower)
            if match:
                params['arrival_rate'] = round(converter(match.group(1)), 3)
                break
        
        # Extract service rate from service time
        service_patterns = [
            (r'(\d+(?:\.\d+)?)\s+minutes?\s+(?:service|each)', lambda x: round(1.0 / float(x), 3)),
            (r'service\s+time\s+(?:of\s+)?(\d+(?:\.\d+)?)\s+minutes?', lambda x: round(1.0 / float(x), 3)),
            (r'taking\s+(\d+(?:\.\d+)?)\s+minutes?', lambda x: round(1.0 / float(x), 3)),
            (r'(\d+(?:\.\d+)?)\s+min\s+service', lambda x: round(1.0 / float(x), 3)),
            (r'(\d+(?:\.\d+)?)\s*ms', lambda x: round(60.0 / (float(x) / 1000), 3)),
            (r'(\d+(?:\.\d+)?)\s*seconds?', lambda x: round(60.0 / float(x), 3)),
        ]
        for pattern, converter in service_patterns:
            match = re.search(pattern, desc_lower)
            if match:
                params['service_rate'] = converter(match.group(1))
                break
    
    elif model_type == "InventorySystem":
        # Extract inventory parameters
        # Template uses: initial_stock, reorder_point, reorder_quantity, lead_time
        inv_patterns = [
            (r'(\d+)\s+(?:units?|items?)\s+(?:of\s+)?(?:initial\s+)?stock', 'initial_stock'),
            (r'initial\s+stock\s+(?:of\s+)?(\d+)', 'initial_stock'),
            (r'starting\s+(?:with\s+)?(\d+)\s+(?:items?|units?)', 'initial_stock'),
            (r'reorder\s+(?:point\s+|at\s+)(\d+)', 'reorder_point'),
            (r'reorder\s+when\s+(?:below\s+|at\s+)(\d+)', 'reorder_point'),
            (r'order\s+up\s+to\s+(\d+)', 'reorder_quantity'),
            (r'target\s+(?:stock|level)?\s+(\d+)', 'reorder_quantity'),
            (r'target[\s,]+(\d+)', 'reorder_quantity'),
            (r'max\s+(?:stock|level)\s+(?:of\s+)?(\d+)', 'reorder_quantity'),
            (r'(\d+)\s*day', 'lead_time'),
            (r'lead\s+time\s+(?:of\s+)?(\d+)\s*days?', 'lead_time'),
            (r'delivery\s+time\s+(?:of\s+)?(\d+)\s*days?', 'lead_time'),
        ]
        for pattern, param_name in inv_patterns:
            match = re.search(pattern, desc_lower)
            if match:
                params[param_name] = int(match.group(1))
    
    elif model_type == "AssemblyStation":
        # Extract assembly parameters
        # Template uses: processing_time, num_inputs, capacity
        asm_patterns = [
            (r'(\d+)\s+inputs?', 'num_inputs'),
            (r'(\d+)\s+components?', 'num_inputs'),
            (r'(\d+)\s+parts?', 'num_inputs'),
            (r'assembly\s+time\s+(?:of\s+)?(\d+)\s+minutes?', 'processing_time'),
            (r'processing\s+time\s+(?:of\s+)?(\d+)\s+minutes?', 'processing_time'),
            (r'taking\s+(\d+)\s+minutes?\s+per\s+assembly', 'processing_time'),
            (r'taking\s+(\d+)\s+minutes?', 'processing_time'),
            (r'capacity\s+(?:of\s+)?(\d+)', 'capacity'),
        ]
        for pattern, param_name in asm_patterns:
            match = re.search(pattern, desc_lower)
            if match:
                params[param_name] = int(match.group(1))
    
    elif model_type == "LoadBalancer":
        # Extract load balancer parameters
        lb_patterns = [
            (r'(\d+)\s+(?:server|node|target)', 'num_targets'),
            (r'distributing\s+(?:to|across)\s+(\d+)', 'num_targets'),
            (r'round.?robin', 'round_robin'),
            (r'least.?loaded', 'least_loaded'),
            (r'random', 'random'),
        ]
        for pattern, param_name in lb_patterns:
            match = re.search(pattern, desc_lower)
            if match:
                if param_name in ['round_robin', 'least_loaded', 'random']:
                    params['strategy'] = param_name
                else:
                    params[param_name] = int(match.group(1))
    
    return params


def detect_multi_stage(description: str) -> Tuple[bool, list]:
    """
    Detect if description contains multiple sequential stages.
    Returns (is_multi_stage, list of stage descriptions).
    """
    desc_lower = description.lower()
    
    # Multi-stage patterns
    stage_patterns = [
        r'(.+?)\s+followed\s+by\s+(.+)',
        r'(.+?)\s+then\s+(.+)',
        r'first\s+(.+?)\s+then\s+(.+)',
        r'stage\s*1.*stage\s*2',
        r'triage.*treatment',
        r'check-?in.*security.*board',
        r'arrival.*service',
    ]
    
    for pattern in stage_patterns:
        if re.search(pattern, desc_lower):
            # Try to split into stages
            # This is a simple heuristic - could be improved
            return True, []
    
    return False, []
