"""
MCP Server Integration for Dynamic Template Generation and Composition

Adds new MCP tools:
- create_template(description): Generate template from natural language
- compose_models(template_names, connections): Compose multiple templates
- validate_composition(template_names, connections): Validate without composing
- get_template_registry(): List available templates
"""

import json
from typing import Any, Dict, List, Optional

try:
    from .dynamic_generator import (
        generate_template_from_description,
        get_template_registry,
        get_template,
        ValidationLevel
    )
    from .composer import (
        compose_models,
        validate_composition,
        TemplateComposer
    )
except ImportError:
    from dynamic_generator import (
        generate_template_from_description,
        get_template_registry,
        get_template,
        ValidationLevel
    )
    from composer import (
        compose_models,
        validate_composition,
        TemplateComposer
    )


class MCPDesTools:
    """
    MCP tools for dynamic template generation and composition.
    Integrates with the MCP server to provide natural language
    to simulation model capabilities.
    """
    
    def __init__(self):
        self.composer = TemplateComposer(get_template_registry())
    
    def create_template(self, description: str, validate: bool = True, parser=None) -> str:
        """
        Create a simulation template from natural language description.
        
        Args:
            description: Natural language description of the desired model
            validate: Whether to run full validation (default: True)
            parser: Optional LLMParser instance to use for parsing
            
        Returns:
            JSON string with template proposal and validation results
        """
        try:
            # If a custom parser is provided, temporarily inject it into the generator
            if parser is not None:
                from .dynamic_generator import _get_generator
                gen = _get_generator()
                gen._llm_parser = parser
                gen.use_llm_parsing = True
            
            result = generate_template_from_description(description)
            return json.dumps(result, indent=2)
        except Exception as e:
            return json.dumps({
                "success": False,
                "error": str(e),
                "description": description
            }, indent=2)
    
    def compose_models_tool(
        self,
        template_names: List[str],
        connections: List[Dict[str, Any]],
        shared_resources: Optional[List[Dict[str, Any]]] = None,
        time_scales: Optional[List[Dict[str, Any]]] = None,
        composition_name: str = "composed_model"
    ) -> str:
        """
        Compose multiple templates into a unified model.
        
        Args:
            template_names: List of template names to compose
            connections: Connection specifications between templates
            shared_resources: Optional shared resource specifications
            time_scales: Optional time scale specifications
            composition_name: Name for the composed model
            
        Returns:
            JSON string with composition results and generated code
        """
        try:
            # Update composer with latest templates
            self.composer.template_registry = get_template_registry()
            
            result = compose_models(
                template_names=template_names,
                connections=connections,
                shared_resources=shared_resources or [],
                time_scales=time_scales or [],
                composition_name=composition_name,
                template_registry=self.composer.template_registry
            )
            
            return json.dumps(result, indent=2)
        except Exception as e:
            return json.dumps({
                "success": False,
                "error": str(e),
                "template_names": template_names
            }, indent=2)
    
    def validate_composition_tool(
        self,
        template_names: List[str],
        connections: List[Dict[str, Any]],
        shared_resources: Optional[List[Dict[str, Any]]] = None,
        time_scales: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """
        Validate a composition without generating code.
        
        Args:
            template_names: List of template names to compose
            connections: Connection specifications
            shared_resources: Optional shared resource specifications
            time_scales: Optional time scale specifications
            
        Returns:
            JSON string with validation issues
        """
        try:
            issues = validate_composition(
                template_names=template_names,
                connections=connections,
                shared_resources=shared_resources or [],
                time_scales=time_scales or [],
                template_registry=get_template_registry()
            )
            
            return json.dumps({
                "success": True,
                "valid": len([i for i in issues if i["severity"] == "error"]) == 0,
                "issue_count": len(issues),
                "issues": issues
            }, indent=2)
        except Exception as e:
            return json.dumps({
                "success": False,
                "error": str(e)
            }, indent=2)
    
    def get_template_registry_tool(self) -> str:
        """
        Get all registered templates.
        
        Returns:
            JSON string with template registry
        """
        try:
            registry = get_template_registry()
            
            # Format for output
            formatted = {}
            for name, template in registry.items():
                formatted[name] = {
                    "name": name,
                    "description": template.get("description", ""),
                    "primitives_used": template.get("primitives_used", []),
                    "parameter_count": len(template.get("parameters", {})),
                    "validation_level": template.get("validation_level", "unknown")
                }
            
            return json.dumps({
                "success": True,
                "count": len(formatted),
                "templates": formatted
            }, indent=2)
        except Exception as e:
            return json.dumps({
                "success": False,
                "error": str(e)
            }, indent=2)
    
    def get_template_tool(self, name: str) -> str:
        """
        Get a specific template by name.
        
        Args:
            name: Template name
            
        Returns:
            JSON string with template details
        """
        try:
            template = get_template(name)
            
            if template is None:
                return json.dumps({
                    "success": False,
                    "error": f"Template '{name}' not found"
                }, indent=2)
            
            return json.dumps({
                "success": True,
                "template": {
                    "name": name,
                    "description": template.get("description", ""),
                    "primitives_used": template.get("primitives_used", []),
                    "parameters": template.get("parameters", {}),
                    "process_flow": template.get("process_flow", []),
                    "validation_level": template.get("validation_level", "unknown")
                }
            }, indent=2)
        except Exception as e:
            return json.dumps({
                "success": False,
                "error": str(e)
            }, indent=2)


# Singleton instance
_tools_instance = None

def get_mcp_tools() -> MCPDesTools:
    """Get or create the singleton MCP tools instance"""
    global _tools_instance
    if _tools_instance is None:
        _tools_instance = MCPDesTools()
    return _tools_instance


# Convenience functions for direct use
def create_template(description: str, parser=None) -> str:
    """Create a template from natural language description"""
    return get_mcp_tools().create_template(description, parser=parser)


def compose_models_tool(
    template_names: List[str],
    connections: List[Dict[str, Any]],
    shared_resources: Optional[List[Dict[str, Any]]] = None,
    time_scales: Optional[List[Dict[str, Any]]] = None,
    composition_name: str = "composed_model"
) -> str:
    """Compose multiple templates"""
    return get_mcp_tools().compose_models_tool(
        template_names, connections, shared_resources, time_scales, composition_name
    )


def validate_composition_tool(
    template_names: List[str],
    connections: List[Dict[str, Any]],
    shared_resources: Optional[List[Dict[str, Any]]] = None,
    time_scales: Optional[List[Dict[str, Any]]] = None
) -> str:
    """Validate a composition"""
    return get_mcp_tools().validate_composition_tool(
        template_names, connections, shared_resources, time_scales
    )


def get_template_registry_tool() -> str:
    """Get template registry"""
    return get_mcp_tools().get_template_registry_tool()


def get_template_tool(name: str) -> str:
    """Get a specific template"""
    return get_mcp_tools().get_template_tool(name)


def analyze_description_tool(description: str, parser=None) -> str:
    """
    Analyze a natural language description and return structured information
    including detected model type, extractable parameters, missing info,
    and clarifying questions for multi-turn conversation.
    
    Args:
        description: Natural language description
        parser: Optional LLMParser instance
        
    Returns:
        JSON string with analysis results
    """
    try:
        from .llm_parser import LLMParser
        
        if parser is None:
            parser = LLMParser()
        
        result = parser.analyze_description(description)
        
        return json.dumps({
            "success": True,
            "analysis": {
                "intent": {
                    "model_type": result.intent.model_type,
                    "confidence": result.intent.confidence,
                    "alternatives": result.intent.alternative_suggestions,
                    "reasoning": result.intent.reasoning
                },
                "parameters": {
                    "extracted": result.parameters.parameters,
                    "distributions": result.parameters.distributions,
                    "time_units": result.parameters.time_units,
                    "missing_required": result.parameters.missing_required,
                    "extraction_notes": result.parameters.extraction_notes
                },
                "missing_info": result.missing_info,
                "clarifying_questions": result.clarifying_questions,
                "suggested_composition": result.suggested_composition
            },
            "can_proceed": len(result.parameters.missing_required) == 0 and result.intent.confidence > 0.7
        }, indent=2)
    except Exception as e:
        import traceback
        return json.dumps({
            "success": False,
            "error": str(e),
            "traceback": traceback.format_exc()
        }, indent=2)
