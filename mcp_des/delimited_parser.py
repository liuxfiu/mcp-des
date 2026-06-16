"""
Structured Delimiter Parser for LLM Responses

Replaces JSON parsing with XML-like delimiter parsing.
LLMs handle this format better than JSON for complex outputs.
"""

import re
from typing import Dict, Any, Optional

try:
    from .rag_store import get_rag_store
    RAG_AVAILABLE = True
except ImportError:
    RAG_AVAILABLE = False


class DelimitedParser:
    """Parse LLM responses using XML-like delimiters."""
    
    @staticmethod
    def parse_analysis(response: str) -> Dict[str, Any]:
        """
        Parse analysis response with delimiters.
        
        Expected format:
        <MODEL>
        type: GGcQueue
        confidence: 0.95
        </MODEL>
        
        <PARAMETERS>
        num_servers: 2
        arrival_rate: 0.167
        </PARAMETERS>
        
        <REASONING>
        explanation here
        </REASONING>
        """
        result = {
            'model_type': None,
            'confidence': 0.0,
            'parameters': {},
            'reasoning': '',
            'success': False
        }
        
        try:
            # Extract MODEL section
            model_section = DelimitedParser._extract_section(response, 'MODEL')
            if model_section:
                model_data = DelimitedParser._parse_key_value(model_section)
                result['model_type'] = model_data.get('type')
                result['confidence'] = DelimitedParser._parse_float(model_data.get('confidence', 0))
            
            # Extract PARAMETERS section
            params_section = DelimitedParser._extract_section(response, 'PARAMETERS')
            if params_section:
                result['parameters'] = DelimitedParser._parse_parameters(params_section)
            else:
                # Try to extract parameters from anywhere in the response
                # Look for patterns like "param_name: value"
                result['parameters'] = DelimitedParser._extract_inline_parameters(response)
            
            # Extract REASONING section
            reasoning_section = DelimitedParser._extract_section(response, 'REASONING')
            if reasoning_section:
                result['reasoning'] = reasoning_section.strip()
            
            # Check if we got meaningful data
            # Relax requirement: model_type is enough, parameters can be filled by regex
            if result['model_type']:
                result['success'] = True
            
        except Exception as e:
            result['error'] = str(e)
        
        return result
    
    @staticmethod
    def parse_multi_stage(response: str) -> Dict[str, Any]:
        """
        Parse multi-stage response.
        
        Expected format:
        <MULTI_STAGE>
        is_multi_stage: true
        num_stages: 2
        </MULTI_STAGE>
        
        <STAGE_1>
        name: triage
        model: GGcQueue
        num_servers: 2
        service_rate: 0.2
        </STAGE_1>
        
        <STAGE_2>
        name: treatment
        model: GGcQueue
        num_servers: 3
        service_rate: 0.05
        </STAGE_2>
        """
        result = {
            'is_multi_stage': False,
            'stages': [],
            'success': False
        }
        
        try:
            # Check if multi-stage
            multi_section = DelimitedParser._extract_section(response, 'MULTI_STAGE')
            if multi_section:
                multi_data = DelimitedParser._parse_key_value(multi_section)
                is_multi = multi_data.get('is_multi_stage', 'false').lower()
                result['is_multi_stage'] = is_multi in ['true', 'yes', '1']
            
            # Extract stages
            stage_num = 1
            while True:
                stage_section = DelimitedParser._extract_section(response, f'STAGE_{stage_num}')
                if not stage_section:
                    break
                
                stage_data = DelimitedParser._parse_key_value(stage_section)
                # Separate model params from other params
                stage_info = {
                    'name': stage_data.get('name', f'stage_{stage_num}'),
                    'model_type': stage_data.get('model', 'MMcQueue'),
                    'parameters': {}
                }
                
                # All other keys are parameters
                for key, value in stage_data.items():
                    if key not in ['name', 'model']:
                        try:
                            stage_info['parameters'][key] = float(value)
                        except:
                            stage_info['parameters'][key] = value
                
                result['stages'].append(stage_info)
                stage_num += 1
            
            if result['stages']:
                result['success'] = True
                
        except Exception as e:
            result['error'] = str(e)
        
        return result
    
    @staticmethod
    def _extract_inline_parameters(text: str) -> Dict[str, Any]:
        """Extract parameters from anywhere in text."""
        params = {}
        # Look for patterns like "param_name: 123" or "- param_name: 123"
        pattern = r'(?:^|\n)\s*(?:-|\*)?\s*([a-z_]+)\s*:\s*(\d+(?:\.\d+)?)'
        matches = re.findall(pattern, text, re.IGNORECASE)
        for name, value in matches:
            try:
                if '.' in value:
                    params[name] = float(value)
                else:
                    params[name] = int(value)
            except:
                pass
        return params
    
    @staticmethod
    def _extract_section(text: str, section_name: str) -> Optional[str]:
        """Extract content between delimiters."""
        pattern = f'<{section_name}>(.*?)</{section_name}>'
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
        if match:
            return match.group(1).strip()
        return None
    
    @staticmethod
    def _parse_key_value(text: str) -> Dict[str, str]:
        """Parse key: value pairs from text."""
        result = {}
        for line in text.split('\n'):
            line = line.strip()
            if ':' in line and not line.startswith('#'):
                key, value = line.split(':', 1)
                result[key.strip()] = value.strip()
        return result
    
    @staticmethod
    def _parse_parameters(text: str) -> Dict[str, Any]:
        """Parse parameters section with type conversion."""
        params = {}
        data = DelimitedParser._parse_key_value(text)
        
        for key, value in data.items():
            # Try to convert to number
            try:
                # Check if it's an integer
                if '.' not in value:
                    params[key] = int(value)
                else:
                    params[key] = float(value)
            except:
                # Keep as string
                params[key] = value
        
        return params
    
    @staticmethod
    def _parse_float(value: Any) -> float:
        """Safely parse float."""
        try:
            return float(value)
        except:
            return 0.0


def build_delimited_prompt(description: str, context: str = "", use_rag: bool = True) -> str:
    """
    Build a prompt that requests delimited output.
    Optionally includes RAG examples.
    """
    # Get RAG examples if available
    rag_context = ""
    if use_rag and RAG_AVAILABLE:
        try:
            rag_store = get_rag_store()
            rag_context = rag_store.get_prompt_context(description, k=3)
            if rag_context:
                rag_context = "\n" + rag_context + "\n"
        except Exception as e:
            print(f"[RAG] Warning: Failed to retrieve examples: {e}")
    
    return f"""You are an expert in discrete-event simulation using Simulus.

{context}{rag_context}
Analyze this simulation description:
"{description}"

Respond using these exact delimiters:

<MODEL>
type: [MMcQueue|InventorySystem|AssemblyStation|ForkJoin|BatchProcess|JobRouter|Sequencer|LoadBalancer]
confidence: [0.0-1.0]
</MODEL>

<PARAMETERS>
[List ALL numeric parameters with converted values]
num_servers: [count]
arrival_rate: [per minute]
service_rate: [per minute]
[other parameters...]
</PARAMETERS>

<REASONING>
[Brief explanation of your analysis and conversions]
</REASONING>

CRITICAL RULES:
1. Use ONLY the delimiters shown above
2. Convert "X per hour" to rate = X/60 per minute
3. Convert "Y minutes" to rate = 1/Y per minute  
4. Convert "Z seconds" to rate = 60/Z per minute
5. Extract ALL numeric values mentioned in the description
6. Set confidence < 0.7 if information is missing or unclear

Examples:
- "10 customers per hour" → arrival_rate: 0.167
- "5 minutes service" → service_rate: 0.2
- "2 baristas" → num_servers: 2"""


def build_multi_stage_prompt(description: str) -> str:
    """
    Build a prompt specifically for multi-stage detection.
    """
    return f"""You are an expert in discrete-event simulation.

Analyze this description for MULTIPLE sequential stages:
"{description}"

Look for patterns like:
- "X followed by Y"
- "first... then..."
- "stage 1... stage 2"
- "triage... treatment"
- "check-in... security... boarding"

Respond using these exact delimiters:

<MULTI_STAGE>
is_multi_stage: [true|false]
num_stages: [number]
</MULTI_STAGE>

If is_multi_stage is true, include stage details:

<STAGE_1>
name: [stage name]
model: [MMcQueue|InventorySystem|...]
num_servers: [count]
arrival_rate: [per minute]
service_rate: [per minute]
</STAGE_1>

<STAGE_2>
name: [stage name]
model: [MMcQueue|InventorySystem|...]
num_servers: [count]
[other params...]
</STAGE_2>

[Add more stages as needed]

If is_multi_stage is false, include single stage in STAGE_1."""
