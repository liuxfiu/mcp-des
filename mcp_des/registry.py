"""
MCP-DES Template Registry

Registry for primitives and composites with JSON schema support.
Enables querying templates by capability and parameter validation.
"""

from __future__ import annotations

import json
from typing import Dict, List, Type, Optional, Any, Callable
from dataclasses import dataclass, field
from enum import Enum

from .primitives import (
    Primitive, EntityGenerator, ResourcePool, Store, 
    EventScheduler, QueueDiscipline
)
from .composites import (
    Composite, GGcQueue, InventorySystem, AssemblyStation,
    ForkJoin, BatchProcess, JobRouter, Sequencer, LoadBalancer
)


class TemplateType(Enum):
    """Type of simulation template."""
    PRIMITIVE = "primitive"
    COMPOSITE = "composite"


@dataclass
class ParameterSchema:
    """Schema for a template parameter."""
    name: str
    type: str
    description: str
    required: bool = True
    default: Any = None
    constraints: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        result = {
            "name": self.name,
            "type": self.type,
            "description": self.description,
            "required": self.required
        }
        if self.default is not None:
            result["default"] = self.default
        if self.constraints:
            result["constraints"] = self.constraints
        return result


@dataclass
class PortSchema:
    """Schema for input/output ports."""
    name: str
    type: str
    description: str
    required: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "type": self.type,
            "description": self.description,
            "required": self.required
        }


@dataclass
class Template:
    """A registered simulation template."""
    name: str
    template_type: TemplateType
    class_type: Type
    description: str
    parameters: List[ParameterSchema]
    inputs: List[PortSchema]
    outputs: List[PortSchema]
    capabilities: List[str]
    
    def to_schema(self) -> Dict[str, Any]:
        """Generate JSON schema for this template."""
        return {
            "name": self.name,
            "type": self.template_type.value,
            "description": self.description,
            "parameters": [p.to_dict() for p in self.parameters],
            "inputs": [i.to_dict() for i in self.inputs],
            "outputs": [o.to_dict() for o in self.outputs],
            "capabilities": self.capabilities
        }
    
    def to_json(self, indent: int = 2) -> str:
        """Generate JSON string representation."""
        return json.dumps(self.to_schema(), indent=indent)


class TemplateRegistry:
    """
    Registry for simulation templates.
    
    Provides:
    - Template registration
    - Schema retrieval
    - Capability-based querying
    - Parameter validation
    """
    
    def __init__(self):
        self._templates: Dict[str, Template] = {}
        self._register_builtin_templates()
    
    def register(self, template: Template):
        """Register a template."""
        self._templates[template.name] = template
    
    def get(self, name: str) -> Optional[Template]:
        """Get a template by name."""
        return self._templates.get(name)
    
    def list_all(self) -> List[str]:
        """List all registered template names."""
        return list(self._templates.keys())
    
    def list_primitives(self) -> List[str]:
        """List all primitive template names."""
        return [
            name for name, t in self._templates.items()
            if t.template_type == TemplateType.PRIMITIVE
        ]
    
    def list_composites(self) -> List[str]:
        """List all composite template names."""
        return [
            name for name, t in self._templates.items()
            if t.template_type == TemplateType.COMPOSITE
        ]
    
    def find_by_capability(self, capability: str) -> List[Template]:
        """Find templates with a specific capability."""
        return [
            t for t in self._templates.values()
            if capability in t.capabilities
        ]
    
    def find_by_primitive(self, primitive_name: str) -> List[Template]:
        """
        Find composites that use a specific primitive.
        
        Args:
            primitive_name: Name of primitive to search for (e.g., "ResourcePool")
        """
        return [
            t for t in self._templates.values()
            if t.template_type == TemplateType.COMPOSITE
            and primitive_name in t.capabilities
        ]
    
    def get_schema(self, name: str) -> Optional[Dict[str, Any]]:
        """Get JSON schema for a template."""
        template = self._templates.get(name)
        return template.to_schema() if template else None
    
    def get_all_schemas(self) -> Dict[str, Any]:
        """Get schemas for all templates."""
        return {
            name: template.to_schema()
            for name, template in self._templates.items()
        }
    
    def validate_parameters(self, name: str, parameters: Dict[str, Any]) -> tuple[bool, List[str]]:
        """
        Validate parameters against a template's schema.
        
        Returns:
            (is_valid, list_of_errors)
        """
        template = self._templates.get(name)
        if not template:
            return False, [f"Template '{name}' not found"]
        
        errors = []
        
        # Check required parameters
        for param in template.parameters:
            if param.required and param.name not in parameters:
                errors.append(f"Missing required parameter: {param.name}")
            
            if param.name in parameters:
                value = parameters[param.name]
                
                # Type checking
                if param.type == "int" and not isinstance(value, int):
                    errors.append(f"Parameter '{param.name}' should be int, got {type(value).__name__}")
                elif param.type == "float" and not isinstance(value, (int, float)):
                    errors.append(f"Parameter '{param.name}' should be float, got {type(value).__name__}")
                elif param.type == "str" and not isinstance(value, str):
                    errors.append(f"Parameter '{param.name}' should be str, got {type(value).__name__}")
                elif param.type == "bool" and not isinstance(value, bool):
                    errors.append(f"Parameter '{param.name}' should be bool, got {type(value).__name__}")
                
                # Constraint checking (only for numeric types)
                if param.type in ("int", "float") and isinstance(value, (int, float)):
                    if "min" in param.constraints and value < param.constraints["min"]:
                        errors.append(f"Parameter '{param.name}' must be >= {param.constraints['min']}")
                    if "max" in param.constraints and value > param.constraints["max"]:
                        errors.append(f"Parameter '{param.name}' must be <= {param.constraints['max']}")
        
        return len(errors) == 0, errors
    
    def _register_builtin_templates(self):
        """Register built-in primitive and composite templates."""
        
        # === PRIMITIVES ===
        
        # EntityGenerator
        self.register(Template(
            name="EntityGenerator",
            template_type=TemplateType.PRIMITIVE,
            class_type=EntityGenerator,
            description="Generates entities according to an inter-arrival time distribution",
            parameters=[
                ParameterSchema(
                    name="inter_arrival_dist",
                    type="callable",
                    description="Function that returns next inter-arrival time",
                    required=True
                ),
                ParameterSchema(
                    name="entity_factory",
                    type="callable",
                    description="Optional function to create custom entities",
                    required=False,
                    default=None
                ),
                ParameterSchema(
                    name="max_entities",
                    type="int",
                    description="Maximum number of entities to generate",
                    required=False,
                    default=None,
                    constraints={"min": 1}
                )
            ],
            inputs=[],
            outputs=[
                PortSchema(
                    name="entity_out",
                    type="Entity",
                    description="Generated entities"
                )
            ],
            capabilities=["generation", "source", "EntityGenerator"]
        ))
        
        # ResourcePool
        self.register(Template(
            name="ResourcePool",
            template_type=TemplateType.PRIMITIVE,
            class_type=ResourcePool,
            description="Server resource with queue management and configurable discipline",
            parameters=[
                ParameterSchema(
                    name="capacity",
                    type="int",
                    description="Number of simultaneous servers",
                    required=False,
                    default=1,
                    constraints={"min": 1}
                ),
                ParameterSchema(
                    name="service_time_dist",
                    type="callable",
                    description="Function returning service time",
                    required=False,
                    default=None
                ),
                ParameterSchema(
                    name="queue_discipline",
                    type="str",
                    description="Queue discipline: FIFO, LIFO, or PRIORITY",
                    required=False,
                    default="FIFO"
                )
            ],
            inputs=[
                PortSchema(
                    name="entity_in",
                    type="Entity",
                    description="Entities to be processed"
                )
            ],
            outputs=[
                PortSchema(
                    name="entity_out",
                    type="Entity",
                    description="Processed entities"
                )
            ],
            capabilities=["processing", "queueing", "ResourcePool", "server"]
        ))
        
        # Store
        self.register(Template(
            name="Store",
            template_type=TemplateType.PRIMITIVE,
            class_type=Store,
            description="Countable inventory store with put/get operations",
            parameters=[
                ParameterSchema(
                    name="initial_level",
                    type="int",
                    description="Starting inventory level",
                    required=False,
                    default=0,
                    constraints={"min": 0}
                ),
                ParameterSchema(
                    name="capacity",
                    type="int",
                    description="Maximum inventory (null for unlimited)",
                    required=False,
                    default=None,
                    constraints={"min": 1}
                )
            ],
            inputs=[
                PortSchema(
                    name="put",
                    type="int",
                    description="Add inventory"
                ),
                PortSchema(
                    name="get",
                    type="int",
                    description="Remove inventory"
                )
            ],
            outputs=[
                PortSchema(
                    name="level",
                    type="int",
                    description="Current inventory level"
                )
            ],
            capabilities=["storage", "inventory", "Store"]
        ))
        
        # EventScheduler
        self.register(Template(
            name="EventScheduler",
            template_type=TemplateType.PRIMITIVE,
            class_type=EventScheduler,
            description="General-purpose discrete event scheduler",
            parameters=[],
            inputs=[
                PortSchema(
                    name="schedule",
                    type="Event",
                    description="Events to schedule"
                )
            ],
            outputs=[
                PortSchema(
                    name="event_out",
                    type="Event",
                    description="Scheduled events"
                )
            ],
            capabilities=["scheduling", "EventScheduler", "timing"]
        ))
        
        # === COMPOSITES ===
        
        # GGcQueue (replaces MMcQueue with support for arbitrary distributions)
        self.register(Template(
            name="GGcQueue",
            template_type=TemplateType.COMPOSITE,
            class_type=GGcQueue,
            description="G/G/c queueing system with configurable arrival and service distributions (exponential, deterministic, uniform, lognormal, triangular). Defaults to M/M/c behavior when distributions not specified.",
            parameters=[
                ParameterSchema(
                    name="arrival_rate",
                    type="float",
                    description="Arrival rate (lambda) - used when arrival_dist not specified",
                    required=False,
                    default=None,
                    constraints={"min": 0}
                ),
                ParameterSchema(
                    name="service_rate",
                    type="float",
                    description="Service rate per server (mu) - used when service_dist not specified",
                    required=False,
                    default=None,
                    constraints={"min": 0}
                ),
                ParameterSchema(
                    name="c",
                    type="int",
                    description="Number of servers",
                    required=False,
                    default=1,
                    constraints={"min": 1}
                ),
                ParameterSchema(
                    name="max_entities",
                    type="int",
                    description="Maximum entities to process",
                    required=False,
                    default=None
                ),
                ParameterSchema(
                    name="arrival_dist",
                    type="dict",
                    description="Arrival distribution spec: {'type': 'exponential'|'deterministic'|'uniform'|'lognormal'|'triangular', ...params}",
                    required=False,
                    default=None
                ),
                ParameterSchema(
                    name="service_dist",
                    type="dict",
                    description="Service distribution spec: {'type': 'exponential'|'deterministic'|'uniform'|'lognormal'|'triangular', ...params}",
                    required=False,
                    default=None
                )
            ],
            inputs=[],
            outputs=[
                PortSchema(
                    name="entity_out",
                    type="Entity",
                    description="Completed entities"
                )
            ],
            capabilities=["queueing", "GGcQueue", "ResourcePool", "EntityGenerator"]
        ))
        
        # InventorySystem
        self.register(Template(
            name="InventorySystem",
            template_type=TemplateType.COMPOSITE,
            class_type=InventorySystem,
            description="(s,S) inventory system with reorder point policy",
            parameters=[
                ParameterSchema(
                    name="initial_level",
                    type="int",
                    description="Starting inventory level",
                    required=True,
                    constraints={"min": 0}
                ),
                ParameterSchema(
                    name="reorder_point",
                    type="int",
                    description="s - reorder when inventory <= this",
                    required=True,
                    constraints={"min": 0}
                ),
                ParameterSchema(
                    name="order_up_to",
                    type="int",
                    description="S - order up to this level",
                    required=True,
                    constraints={"min": 0}
                ),
                ParameterSchema(
                    name="lead_time_dist",
                    type="callable",
                    description="Function returning order lead time",
                    required=True
                ),
                ParameterSchema(
                    name="demand_inter_arrival",
                    type="callable",
                    description="Function returning demand inter-arrival time",
                    required=True
                ),
                ParameterSchema(
                    name="demand_size_dist",
                    type="callable",
                    description="Function returning demand quantity",
                    required=True
                )
            ],
            inputs=[],
            outputs=[
                PortSchema(
                    name="inventory_level",
                    type="int",
                    description="Current inventory level"
                )
            ],
            capabilities=["inventory", "InventorySystem", "Store"]
        ))
        
        # AssemblyStation
        self.register(Template(
            name="AssemblyStation",
            template_type=TemplateType.COMPOSITE,
            class_type=AssemblyStation,
            description="Assembly station with multiple inputs and resource constraints",
            parameters=[
                ParameterSchema(
                    name="num_inputs",
                    type="int",
                    description="Number of component types",
                    required=True,
                    constraints={"min": 1}
                ),
                ParameterSchema(
                    name="components_per_assembly",
                    type="list",
                    description="Quantity of each component needed",
                    required=True
                ),
                ParameterSchema(
                    name="assembly_time_dist",
                    type="callable",
                    description="Function returning assembly time",
                    required=True
                ),
                ParameterSchema(
                    name="resource_capacity",
                    type="int",
                    description="Number of simultaneous assemblies",
                    required=False,
                    default=1,
                    constraints={"min": 1}
                )
            ],
            inputs=[
                PortSchema(
                    name="component_in",
                    type="Entity",
                    description="Component arrivals (specify input index)",
                    required=True
                )
            ],
            outputs=[
                PortSchema(
                    name="assembly_out",
                    type="Entity",
                    description="Completed assemblies"
                )
            ],
            capabilities=["assembly", "AssemblyStation", "Store", "ResourcePool"]
        ))
        
        # ForkJoin
        self.register(Template(
            name="ForkJoin",
            template_type=TemplateType.COMPOSITE,
            class_type=ForkJoin,
            description="Fork-Join parallel processing with synchronization",
            parameters=[
                ParameterSchema(
                    name="num_branches",
                    type="int",
                    description="Number of parallel branches",
                    required=True,
                    constraints={"min": 1}
                ),
                ParameterSchema(
                    name="service_time_dists",
                    type="list",
                    description="Service time distributions for each branch",
                    required=True
                ),
                ParameterSchema(
                    name="branch_capacities",
                    type="list",
                    description="Capacities for each branch",
                    required=False,
                    default=None
                )
            ],
            inputs=[
                PortSchema(
                    name="entity_in",
                    type="Entity",
                    description="Entities to fork"
                )
            ],
            outputs=[
                PortSchema(
                    name="entity_out",
                    type="Entity",
                    description="Joined entities"
                )
            ],
            capabilities=["parallel", "ForkJoin", "ResourcePool", "synchronization"]
        ))
        
        # BatchProcess
        self.register(Template(
            name="BatchProcess",
            template_type=TemplateType.COMPOSITE,
            class_type=BatchProcess,
            description="Batch processing with timeout",
            parameters=[
                ParameterSchema(
                    name="batch_size",
                    type="int",
                    description="Entities per batch",
                    required=True,
                    constraints={"min": 1}
                ),
                ParameterSchema(
                    name="max_wait_time",
                    type="float",
                    description="Maximum time to wait for batch fill",
                    required=True,
                    constraints={"min": 0}
                ),
                ParameterSchema(
                    name="batch_service_time_dist",
                    type="callable",
                    description="Service time for entire batch",
                    required=True
                ),
                ParameterSchema(
                    name="capacity",
                    type="int",
                    description="Simultaneous batch capacity",
                    required=False,
                    default=1,
                    constraints={"min": 1}
                )
            ],
            inputs=[
                PortSchema(
                    name="entity_in",
                    type="Entity",
                    description="Entities to batch"
                )
            ],
            outputs=[
                PortSchema(
                    name="entity_out",
                    type="Entity",
                    description="Processed entities"
                )
            ],
            capabilities=["batching", "BatchProcess", "ResourcePool"]
        ))
        
        # JobRouter
        self.register(Template(
            name="JobRouter",
            template_type=TemplateType.COMPOSITE,
            class_type=JobRouter,
            description="Route jobs based on entity attributes",
            parameters=[
                ParameterSchema(
                    name="routing_attribute",
                    type="str",
                    description="Entity attribute to route on",
                    required=True
                ),
                ParameterSchema(
                    name="routing_rules",
                    type="dict",
                    description="Mapping of attribute values to output indices",
                    required=True
                )
            ],
            inputs=[
                PortSchema(
                    name="entity_in",
                    type="Entity",
                    description="Entities to route"
                )
            ],
            outputs=[
                PortSchema(
                    name="entity_out",
                    type="Entity",
                    description="Routed entities"
                )
            ],
            capabilities=["routing", "JobRouter"]
        ))
        
        # Sequencer
        self.register(Template(
            name="Sequencer",
            template_type=TemplateType.COMPOSITE,
            class_type=Sequencer,
            description="Order entities by priority or sequence number",
            parameters=[
                ParameterSchema(
                    name="sequence_attribute",
                    type="str",
                    description="Entity attribute for sequencing",
                    required=True
                ),
                ParameterSchema(
                    name="ascending",
                    type="bool",
                    description="Sort ascending (True) or descending (False)",
                    required=False,
                    default=True
                )
            ],
            inputs=[
                PortSchema(
                    name="entity_in",
                    type="Entity",
                    description="Entities to sequence"
                )
            ],
            outputs=[
                PortSchema(
                    name="entity_out",
                    type="Entity",
                    description="Sequenced entities"
                )
            ],
            capabilities=["ordering", "Sequencer"]
        ))
        
        # LoadBalancer
        self.register(Template(
            name="LoadBalancer",
            template_type=TemplateType.COMPOSITE,
            class_type=LoadBalancer,
            description="Distribute load across multiple targets using various strategies",
            parameters=[
                ParameterSchema(
                    name="num_targets",
                    type="int",
                    description="Number of target servers/resources",
                    required=True,
                    constraints={"min": 1}
                ),
                ParameterSchema(
                    name="strategy",
                    type="str",
                    description="Load balancing strategy: round_robin, least_loaded, random",
                    required=False,
                    default="round_robin"
                )
            ],
            inputs=[
                PortSchema(
                    name="entity_in",
                    type="Entity",
                    description="Entities to distribute"
                )
            ],
            outputs=[
                PortSchema(
                    name="entity_out",
                    type="Entity",
                    description="Distributed entities"
                )
            ],
            capabilities=["distribution", "LoadBalancer"]
        ))


# Global registry instance
_registry: Optional[TemplateRegistry] = None


def get_registry() -> TemplateRegistry:
    """Get the global template registry."""
    global _registry
    if _registry is None:
        _registry = TemplateRegistry()
    return _registry


def reset_registry():
    """Reset the global registry (useful for testing)."""
    global _registry
    _registry = TemplateRegistry()
