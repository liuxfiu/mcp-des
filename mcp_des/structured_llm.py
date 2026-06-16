"""
Structured LLM Output Parser for MCP-DES

Uses constrained decoding to force LLM to return valid JSON with exact parameter schema.
"""

import json
import re
from typing import Dict, Any, Optional


class StructuredLLMParser:
    """Parse simulation descriptions using structured LLM output."""
    
    # JSON schemas for each model type
    SCHEMAS = {
        "GGcQueue": {
            "type": "object",
            "properties": {
                "model_type": {"type": "string", "enum": ["GGcQueue"]},
                "num_servers": {"type": "integer", "minimum": 1, "maximum": 100},
                "arrival_rate": {"type": "number", "minimum": 0.001, "maximum": 1000},
                "service_rate": {"type": "number", "minimum": 0.001, "maximum": 1000},
                "capacity": {"type": "integer", "minimum": 1, "maximum": 10000},
                "arrival_dist": {"type": "object"},
                "service_dist": {"type": "object"}
            },
            "required": ["model_type", "num_servers"]
        },
        "MMcQueue": {
            "type": "object",
            "properties": {
                "model_type": {"type": "string", "enum": ["MMcQueue"]},
                "num_servers": {"type": "integer", "minimum": 1, "maximum": 100},
                "arrival_rate": {"type": "number", "minimum": 0.001, "maximum": 1000},
                "service_rate": {"type": "number", "minimum": 0.001, "maximum": 1000},
                "capacity": {"type": "integer", "minimum": 1, "maximum": 10000}
            },
            "required": ["model_type", "num_servers", "arrival_rate", "service_rate"]
        },
        "InventorySystem": {
            "type": "object",
            "properties": {
                "model_type": {"type": "string", "enum": ["InventorySystem"]},
                "initial_stock": {"type": "integer", "minimum": 0, "maximum": 10000},
                "reorder_point": {"type": "integer", "minimum": 0, "maximum": 10000},
                "reorder_quantity": {"type": "integer", "minimum": 1, "maximum": 10000},
                "lead_time": {"type": "number", "minimum": 0.001, "maximum": 1000}
            },
            "required": ["model_type", "initial_stock", "reorder_point", "reorder_quantity", "lead_time"]
        },
        "AssemblyStation": {
            "type": "object",
            "properties": {
                "model_type": {"type": "string", "enum": ["AssemblyStation"]},
                "num_inputs": {"type": "integer", "minimum": 1, "maximum": 10},
                "processing_time": {"type": "number", "minimum": 0.001, "maximum": 10000},
                "capacity": {"type": "integer", "minimum": 1, "maximum": 100}
            },
            "required": ["model_type", "num_inputs", "processing_time"]
        }
    }
    
    @staticmethod
    def build_structured_prompt(description: str, model_type: str) -> str:
        """
        Build a prompt that forces structured JSON output.
        """
        schema = StructuredLLMParser.SCHEMAS.get(model_type, StructuredLLMParser.SCHEMAS.get("GGcQueue", StructuredLLMParser.SCHEMAS["MMcQueue"]))
        
        prompt = f"""You are a simulation parameter extraction system. 

Analyze this description and extract parameters as JSON.

Description: "{description}"

You MUST respond with a valid JSON object matching this exact schema:
{json.dumps(schema, indent=2)}

CRITICAL RULES:
1. Convert "X per hour" to arrival_rate = X/60 (per minute)
2. Convert "Y minutes" to service_rate = 1/Y (per minute)
3. Extract ALL numeric values mentioned
4. Use ONLY the parameter names shown in the schema
5. Return ONLY the JSON object, no markdown, no explanation

Example for "Coffee shop with 2 baristas, 10 per hour, 5 min service":
{{"model_type": "GGcQueue", "num_servers": 2, "arrival_rate": 0.167, "service_rate": 0.2, "capacity": 1000}}

Your response (JSON only):"""
        
        return prompt
    
    @staticmethod
    def parse_response(response_text: str, model_type: str) -> Dict[str, Any]:
        """
        Parse and validate the LLM response.
        """
        # Clean up response - extract JSON if wrapped in markdown
        text = response_text.strip()
        
        # Remove markdown code blocks
        if text.startswith("```json"):
            text = text[7:]
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        
        text = text.strip()
        
        # Try to find JSON object
        try:
            # Try direct parsing
            result = json.loads(text)
        except json.JSONDecodeError:
            # Try to extract JSON from text
            json_match = re.search(r'\{[^}]+\}', text)
            if json_match:
                try:
                    result = json.loads(json_match.group(0))
                except json.JSONDecodeError:
                    return {"error": "Invalid JSON in response", "raw": response_text}
            else:
                return {"error": "No JSON found in response", "raw": response_text}
        
        # Validate against schema
        schema = StructuredLLMParser.SCHEMAS.get(model_type, {})
        required = schema.get("required", [])
        
        # Check required fields
        missing = [field for field in required if field not in result]
        if missing:
            return {"error": f"Missing required fields: {missing}", "partial": result}
        
        # Validate types and ranges
        properties = schema.get("properties", {})
        for field, value in result.items():
            if field in properties:
                prop = properties[field]
                expected_type = prop.get("type")
                
                # Type checking
                if expected_type == "integer" and not isinstance(value, int):
                    try:
                        result[field] = int(value)
                    except:
                        return {"error": f"Field {field} should be integer", "partial": result}
                
                elif expected_type == "number" and not isinstance(value, (int, float)):
                    try:
                        result[field] = float(value)
                    except:
                        return {"error": f"Field {field} should be number", "partial": result}
                
                # Range checking
                min_val = prop.get("minimum")
                max_val = prop.get("maximum")
                if min_val is not None and value < min_val:
                    result[field] = min_val
                if max_val is not None and value > max_val:
                    result[field] = max_val
        
        return result
    
    @staticmethod
    def extract_with_fallback(description: str, llm_parser) -> Dict[str, Any]:
        """
        Extract parameters using structured output with fallback.
        
        1. Try structured extraction
        2. If fails, try to detect model type first, then structured
        3. If still fails, use regex fallback
        """
        from .parameter_extraction import extract_parameters_from_description
        
        # Step 1: Try to detect model type
        model_type = StructuredLLMParser._detect_model_type(description, llm_parser)
        
        # Step 2: Try structured extraction
        try:
            prompt = StructuredLLMParser.build_structured_prompt(description, model_type)
            response = llm_parser._call_llm(prompt)
            
            # Extract text from response
            if isinstance(response, dict):
                if "content" in response:
                    text = response["content"][0]["text"] if isinstance(response["content"], list) else str(response)
                else:
                    text = str(response)
            else:
                text = str(response)
            
            result = StructuredLLMParser.parse_response(text, model_type)
            
            if "error" not in result:
                return result
            
        except Exception as e:
            pass
        
        # Step 3: Fallback to regex extraction
        fallback_params = extract_parameters_from_description(description, model_type)
        
        # Build result from fallback
        result = {"model_type": model_type}
        result.update(fallback_params)
        
        return result
    
    @staticmethod
    def _detect_model_type(description: str, llm_parser) -> str:
        """Quick model type detection."""
        desc_lower = description.lower()
        
        # Quick keyword matching
        if any(word in desc_lower for word in ["stock", "inventory", "reorder", "warehouse"]):
            return "InventorySystem"
        elif any(word in desc_lower for word in ["assemble", "assembly", "component", "part", "build"]):
            return "AssemblyStation"
        else:
            return "GGcQueue"


# Convenience function
def extract_parameters_structured(description: str, llm_parser) -> Dict[str, Any]:
    """Extract parameters using structured LLM output."""
    return StructuredLLMParser.extract_with_fallback(description, llm_parser)
