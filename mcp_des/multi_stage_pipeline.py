"""
Multi-Stage Pipeline for MCP-DES

Detects and processes sequential stages in simulation descriptions.
"""

import re
from typing import List, Dict, Any, Tuple


class MultiStagePipeline:
    """Handle multi-stage simulation descriptions."""
    
    # Keywords that indicate sequential processing
    STAGE_SEPARATORS = [
        r'followed\s+by',
        r'then',
        r'and\s+then',
        r'after\s+that',
        r'subsequently',
        r'next',
    ]
    
    # Stage indicator patterns
    STAGE_PATTERNS = [
        r'stage\s*(\d+)',
        r'phase\s*(\d+)',
        r'step\s*(\d+)',
        r'level\s*(\d+)',
    ]
    
    @staticmethod
    def detect_stages(description: str) -> Tuple[bool, List[str]]:
        """
        Detect if description has multiple stages and split them.
        
        Returns:
            (is_multi_stage, list_of_stage_descriptions)
        """
        desc_lower = description.lower()
        
        # First, check for common multi-stage patterns (prioritize named stages)
        multi_stage_keywords = [
            (r'triage.*treatment', ['triage', 'treatment']),
            (r'check-?in.*security.*board', ['check-in', 'security', 'boarding']),
            (r'arrival.*service.*departure', ['arrival', 'service', 'departure']),
            (r'order.*prepare.*deliver', ['order', 'prepare', 'deliver']),
        ]
        
        for pattern, stage_names in multi_stage_keywords:
            if re.search(pattern, desc_lower):
                # Try to extract each stage's details
                stages = MultiStagePipeline._extract_named_stages(description, stage_names)
                if stages:
                    return True, stages
        
        # Try to split on explicit separators
        for separator in MultiStagePipeline.STAGE_SEPARATORS:
            parts = re.split(separator, desc_lower, flags=re.IGNORECASE)
            if len(parts) > 1:
                # Clean up each part
                stages = [p.strip() for p in parts if p.strip()]
                if len(stages) > 1:
                    return True, stages
        
        # Try to find numbered stages
        stage_matches = []
        for pattern in MultiStagePipeline.STAGE_PATTERNS:
            matches = list(re.finditer(pattern, desc_lower, re.IGNORECASE))
            stage_matches.extend(matches)
        
        if len(stage_matches) >= 2:
            # Sort by position
            stage_matches.sort(key=lambda m: m.start())
            
            # Extract text between stage indicators
            stages = []
            for i, match in enumerate(stage_matches):
                start = match.start()
                if i < len(stage_matches) - 1:
                    end = stage_matches[i + 1].start()
                    stage_text = description[start:end].strip()
                else:
                    stage_text = description[start:].strip()
                stages.append(stage_text)
            
            return True, stages
        
        return False, [description]
    
    @staticmethod
    def _extract_named_stages(description: str, stage_names: List[str]) -> List[Dict[str, str]]:
        """Extract stage descriptions and names based on known stage names."""
        stages = []
        desc_lower = description.lower()
        
        for i, name in enumerate(stage_names):
            # Find this stage name (handle hyphens by making them optional)
            name_pattern = name.replace('-', '-?')
            pattern = rf'\b{name_pattern}\b'
            match = re.search(pattern, desc_lower)
            
            if match:
                # For first stage, include some context before
                # For subsequent stages, start from the stage name itself
                if i == 0:
                    start = max(0, match.start() - 30)
                else:
                    start = match.start()
                
                if i < len(stage_names) - 1:
                    # Find next stage
                    next_name = stage_names[i + 1]
                    next_pattern = rf'\b{re.escape(next_name)}\b'
                    next_match = re.search(next_pattern, desc_lower)
                    if next_match:
                        end = next_match.start()
                    else:
                        end = len(description)
                else:
                    end = len(description)
                
                stage_desc = description[start:end].strip()
                stages.append({
                    "name": name,
                    "description": stage_desc
                })
        
        return stages if len(stages) == len(stage_names) else []
    
    @staticmethod
    def parse_stage_parameters(stage_description: str, model_type: str, llm_parser=None) -> Dict[str, Any]:
        """
        Parse parameters for a single stage.
        Uses structured LLM output for better accuracy.
        """
        # Try structured LLM extraction first
        if llm_parser:
            try:
                from .structured_llm import extract_parameters_structured
                params = extract_parameters_structured(stage_description, llm_parser)
                
                # Remove metadata
                params.pop('model_type', None)
                params.pop('error', None)
                params.pop('partial', None)
                
                params['_stage_description'] = stage_description
                return params
            except Exception as e:
                pass  # Fall through to regex
        
        # Fallback to regex extraction
        from .parameter_extraction import extract_parameters_from_description
        
        params = extract_parameters_from_description(stage_description, model_type)
        
        # Also extract stage-specific patterns that might be abbreviated
        desc_lower = stage_description.lower()
        
        # Look for abbreviated time patterns
        time_patterns = [
            (r'(\d+)\s*min', lambda x: round(1.0 / float(x), 3)),
            (r'(\d+)\s*sec', lambda x: round(60.0 / float(x), 3)),
        ]
        
        for pattern, converter in time_patterns:
            match = re.search(pattern, desc_lower)
            if match:
                rate = converter(match.group(1))
                if 'service_rate' not in params:
                    params['service_rate'] = rate
                break
        
        # Extract server count from context
        server_patterns = [
            r'(\d+)\s+(?:nurse|doctor|agent|server|counter|lane|gate)',
            r'(\d+)\s+(?:barista|worker|staff)',
        ]
        
        for pattern in server_patterns:
            match = re.search(pattern, desc_lower)
            if match:
                if 'num_servers' not in params:
                    params['num_servers'] = int(match.group(1))
                break
        
        params['_stage_description'] = stage_description
        return params
    
    @staticmethod
    def build_multi_stage_prompt(description: str, stages: List[str]) -> str:
        """
        Build a prompt for multi-stage analysis.
        """
        prompt_parts = [
            "You are analyzing a multi-stage simulation.",
            f"\nOriginal description: {description}",
            f"\nDetected {len(stages)} stages:",
        ]
        
        for i, stage in enumerate(stages, 1):
            prompt_parts.append(f"\nStage {i}: {stage}")
        
        prompt_parts.extend([
            "\n\nFor each stage, identify:",
            "1. The model type (GGcQueue, InventorySystem, etc.)",
            "2. The number of servers/resources",
            "3. Service times or rates",
            "4. Any stage-specific parameters",
            "\nRespond with:",
            "<STAGE_1>",
            "model: [type]",
            "name: [stage_name]",
            "num_servers: [count]",
            "service_rate: [rate]",
            "[other params]",
            "</STAGE_1>",
            "<STAGE_2>",
            "...",
            "</STAGE_2>",
        ])
        
        return "\n".join(prompt_parts)
    
    @staticmethod
    def create_stage_connections(stages: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        """
        Create sequential connections between stages.
        """
        connections = []
        
        for i in range(len(stages) - 1):
            from_stage = stages[i]
            to_stage = stages[i + 1]
            
            connections.append({
                "from": from_stage.get("name", f"stage_{i}"),
                "to": to_stage.get("name", f"stage_{i+1}"),
                "type": "sequential",
                "description": f"Output from {from_stage.get('name')} feeds into {to_stage.get('name')}"
            })
        
        return connections


def analyze_multi_stage(description: str, llm_parser=None) -> Dict[str, Any]:
    """
    Analyze a description for multi-stage scenarios.
    
    Returns:
        {
            "is_multi_stage": bool,
            "stages": [stage_info],
            "connections": [connection_info],
            "full_description": original description
        }
    """
    pipeline = MultiStagePipeline()
    
    # Detect stages
    is_multi, stage_descriptions = pipeline.detect_stages(description)
    
    if not is_multi or len(stage_descriptions) < 2:
        return {
            "is_multi_stage": False,
            "stages": [],
            "connections": [],
            "full_description": description
        }
    
    # Analyze each stage
    stages = []
    for i, stage_item in enumerate(stage_descriptions):
        # Handle both string and dict formats
        if isinstance(stage_item, dict):
            stage_desc = stage_item.get("description", "")
            stage_name = stage_item.get("name", f"stage_{i+1}")
        else:
            stage_desc = stage_item
            stage_name = f"stage_{i+1}"
        
        # Use LLM to classify each stage if available
        if llm_parser:
            try:
                analysis = llm_parser.analyze_description_delimited(stage_desc)
                model_type = analysis.intent.model_type
            except:
                model_type = "GGcQueue"  # Default
        else:
            model_type = "GGcQueue"  # Default
        
        # Extract parameters for this stage
        params = pipeline.parse_stage_parameters(stage_desc, model_type)
        
        stage_info = {
            "name": stage_name,
            "description": stage_desc,
            "model_type": model_type,
            "parameters": params
        }
        stages.append(stage_info)
    
    # Create connections
    connections = pipeline.create_stage_connections(stages)
    
    return {
        "is_multi_stage": True,
        "stages": stages,
        "connections": connections,
        "full_description": description
    }
