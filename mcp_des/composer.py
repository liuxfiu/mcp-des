"""
Template Composer for MCP-DES

Provides multi-template composition capabilities:
- Connect templates via input/output mappings
- Share resources across templates
- Handle different time scales
- Validate compositions for deadlocks and contention
"""

import json
import re
from typing import Dict, Any, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict

import simulus

from .time_parser import TimeParser
from .llm_parser import AnalysisResult as TimeScaleResult


class ConnectionType(Enum):
    """Types of connections between templates"""
    DATA_FLOW = "data_flow"  # Output of A -> Input of B
    RESOURCE_SHARE = "resource_share"  # Shared resource pool
    TIME_SYNC = "time_sync"  # Time scale synchronization


@dataclass
class Connection:
    """Connection between two templates"""
    source_template: str
    source_output: str
    target_template: str
    target_input: str
    connection_type: ConnectionType = ConnectionType.DATA_FLOW
    transform: Optional[str] = None  # Optional data transformation


@dataclass
class SharedResource:
    """Shared resource configuration"""
    name: str
    resource_type: str  # e.g., "ResourcePool", "Store"
    capacity: int
    shared_by: List[str]  # Template names that share this resource
    time_scale: float = 1.0  # Time scale factor


@dataclass
class TimeScale:
    """Time scale configuration for a template"""
    template_name: str
    base_unit: str  # "second", "minute", "hour", "day"
    scale_factor: float  # Relative to base simulation time


@dataclass
class CompositionSpec:
    """Specification for template composition"""
    templates: List[str]  # Template names to compose
    connections: List[Connection]
    shared_resources: List[SharedResource]
    time_scales: List[TimeScale]
    name: str = "composed_model"
    auto_time_scale: bool = False  # Enable automatic time scale detection


@dataclass
class ValidationIssue:
    """A validation issue found in composition"""
    severity: str  # "error", "warning"
    category: str  # "deadlock", "contention", "type_mismatch", "time_scale"
    message: str
    involved_templates: List[str]


class TemplateComposer:
    """
    Composes multiple templates into a unified simulation model.
    Handles connections, shared resources, and time scale conversions.
    """
    
    def __init__(self, template_registry: Dict[str, Any] = None):
        self.template_registry = template_registry or {}
        self.compositions = {}
    
    def register_template(self, name: str, template: Dict[str, Any]):
        """Register a template for composition"""
        self.template_registry[name] = template
    
    def compose_templates(
        self,
        template_list: List[str],
        connections: List[Dict[str, Any]],
        shared_resources: List[Dict[str, Any]] = None,
        time_scales: List[Dict[str, Any]] = None,
        composition_name: str = "composed_model",
        auto_time_scale: bool = False,
        description: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Compose multiple templates into a unified model.
        
        Args:
            template_list: List of template names to compose
            connections: List of connection specifications
                Each connection: {
                    "source": "template_name",
                    "source_output": "output_name",
                    "target": "template_name",
                    "target_input": "input_name"
                }
            shared_resources: List of shared resource specifications
                Each resource: {
                    "name": "resource_name",
                    "type": "ResourcePool",
                    "capacity": 5,
                    "shared_by": ["template1", "template2"]
                }
            time_scales: List of time scale specifications
                Each scale: {
                    "template": "template_name",
                    "base_unit": "minute",
                    "scale_factor": 1.0
                }
            composition_name: Name for the composed model
            
        Returns:
            Dictionary with composed model code and metadata
        """
        # Auto-detect time scales if enabled and description provided
        auto_scale_result = None
        if auto_time_scale and description:
            auto_scale_result = detect_time_scales(description, template_list)
            
            # Merge auto-detected scales with provided scales
            if auto_scale_result.scale_factors:
                if time_scales is None:
                    time_scales = []
                
                # Add auto-detected scales for templates not already specified
                existing_templates = {s.get("template", s.get("template_name", "")) for s in time_scales}
                for template_name, scale_factor in auto_scale_result.scale_factors.items():
                    if template_name not in existing_templates:
                        time_scales.append({
                            "template": template_name,
                            "base_unit": auto_scale_result.base_unit,
                            "scale_factor": scale_factor
                        })
        
        # Build composition specification
        spec = self._build_spec(template_list, connections, shared_resources, time_scales, composition_name, auto_time_scale)
        
        # Validate composition
        validation_issues = self.validate_composition(spec)
        
        # Add warnings from auto time scale detection
        if auto_scale_result and auto_scale_result.warnings:
            for warning in auto_scale_result.warnings:
                validation_issues.append(ValidationIssue(
                    severity="warning",
                    category="time_scale",
                    message=warning,
                    involved_templates=template_list
                ))
        
        errors = [i for i in validation_issues if i.severity == "error"]
        
        if errors:
            return {
                "success": False,
                "errors": [{"category": i.category, "message": i.message} for i in errors],
                "warnings": [{"category": i.category, "message": i.message} for i in validation_issues if i.severity == "warning"]
            }
        
        # Generate composed code with data flow bridges
        composed_code = self._generate_composed_code_with_bridges(spec)
        
        # Store composition
        self.compositions[composition_name] = {
            "spec": spec,
            "code": composed_code,
            "issues": validation_issues,
            "auto_time_scale": auto_scale_result
        }
        
        result = {
            "success": True,
            "composition_name": composition_name,
            "templates": template_list,
            "connections": len(connections),
            "shared_resources": len(shared_resources) if shared_resources else 0,
            "code": composed_code,
            "warnings": [{"category": i.category, "message": i.message} for i in validation_issues if i.severity == "warning"]
        }
        
        # Add auto time scale info to result
        if auto_scale_result:
            result["auto_time_scale"] = {
                "detected_domain": auto_scale_result.detected_domain,
                "base_unit": auto_scale_result.base_unit,
                "scale_factor": auto_scale_result.scale_factor,
                "recommendations": auto_scale_result.recommendations
            }
        
        return result
    
    def _build_spec(
        self,
        template_list: List[str],
        connections: List[Dict[str, Any]],
        shared_resources: List[Dict[str, Any]],
        time_scales: List[Dict[str, Any]],
        name: str,
        auto_time_scale: bool = False
    ) -> CompositionSpec:
        """Build composition specification from inputs"""
        
        # Parse connections
        conn_objects = []
        for conn in connections:
            conn_objects.append(Connection(
                source_template=conn.get("source", conn.get("from", "")),
                source_output=conn.get("source_output", conn.get("output", "")),
                target_template=conn.get("target", conn.get("to", "")),
                target_input=conn.get("target_input", conn.get("input", "")),
                connection_type=ConnectionType(conn.get("type", "data_flow"))
            ))
        
        # Parse shared resources
        resource_objects = []
        if shared_resources:
            for res in shared_resources:
                resource_objects.append(SharedResource(
                    name=res.get("name", "shared_resource"),
                    resource_type=res.get("type", "ResourcePool"),
                    capacity=res.get("capacity", 1),
                    shared_by=res.get("shared_by", []),
                    time_scale=res.get("time_scale", 1.0)
                ))
        
        # Parse time scales
        scale_objects = []
        if time_scales:
            for scale in time_scales:
                scale_objects.append(TimeScale(
                    template_name=scale.get("template", scale.get("template_name", "")),
                    base_unit=scale.get("base_unit", "minute"),
                    scale_factor=scale.get("scale_factor", 1.0)
                ))
        
        return CompositionSpec(
            templates=template_list,
            connections=conn_objects,
            shared_resources=resource_objects,
            time_scales=scale_objects,
            name=name,
            auto_time_scale=auto_time_scale
        )
    
    def validate_composition(self, spec: CompositionSpec) -> List[ValidationIssue]:
        """
        Validate composition for:
        - Deadlocks (circular dependencies)
        - Resource contention
        - Data flow compatibility
        - Time scale consistency
        """
        issues = []
        
        # Check all templates exist
        for template_name in spec.templates:
            if template_name not in self.template_registry:
                issues.append(ValidationIssue(
                    severity="error",
                    category="missing_template",
                    message=f"Template '{template_name}' not found in registry",
                    involved_templates=[template_name]
                ))
        
        if issues:
            return issues
        
        # Check for circular dependencies (deadlocks)
        cycles = self._detect_cycles(spec)
        for cycle in cycles:
            issues.append(ValidationIssue(
                severity="error",
                category="deadlock",
                message=f"Circular dependency detected: {' -> '.join(cycle)}",
                involved_templates=cycle
            ))
        
        # Check resource contention
        contention_issues = self._check_resource_contention(spec)
        issues.extend(contention_issues)
        
        # Check data flow compatibility
        compatibility_issues = self._check_data_compatibility(spec)
        issues.extend(compatibility_issues)
        
        # Check time scales
        time_issues = self._check_time_scales(spec)
        issues.extend(time_issues)
        
        return issues
    
    def _detect_cycles(self, spec: CompositionSpec) -> List[List[str]]:
        """Detect circular dependencies using DFS"""
        # Build adjacency list from connections
        graph = defaultdict(list)
        for conn in spec.connections:
            if conn.connection_type == ConnectionType.DATA_FLOW:
                graph[conn.source_template].append(conn.target_template)
        
        cycles = []
        visited = set()
        rec_stack = set()
        path = []
        
        def dfs(node):
            visited.add(node)
            rec_stack.add(node)
            path.append(node)
            
            for neighbor in graph[node]:
                if neighbor not in visited:
                    if dfs(neighbor):
                        return True
                elif neighbor in rec_stack:
                    # Found cycle
                    cycle_start = path.index(neighbor)
                    cycle = path[cycle_start:] + [neighbor]
                    cycles.append(cycle)
            
            path.pop()
            rec_stack.remove(node)
            return False
        
        for template in spec.templates:
            if template not in visited:
                dfs(template)
        
        return cycles
    
    def _check_resource_contention(self, spec: CompositionSpec) -> List[ValidationIssue]:
        """Check for potential resource contention issues"""
        issues = []
        
        for resource in spec.shared_resources:
            if len(resource.shared_by) > resource.capacity:
                issues.append(ValidationIssue(
                    severity="warning",
                    category="resource_contention",
                    message=f"Resource '{resource.name}' shared by {len(resource.shared_by)} templates but capacity is {resource.capacity}",
                    involved_templates=resource.shared_by
                ))
            
            # Check all templates exist
            for template_name in resource.shared_by:
                if template_name not in spec.templates:
                    issues.append(ValidationIssue(
                        severity="error",
                        category="invalid_resource_share",
                        message=f"Template '{template_name}' in shared resource '{resource.name}' not in composition",
                        involved_templates=[template_name]
                    ))
        
        return issues
    
    def _check_data_compatibility(self, spec: CompositionSpec) -> List[ValidationIssue]:
        """Check data flow compatibility between templates"""
        issues = []
        
        for conn in spec.connections:
            if conn.connection_type != ConnectionType.DATA_FLOW:
                continue
            
            # Get source and target templates
            source_template = self.template_registry.get(conn.source_template)
            target_template = self.template_registry.get(conn.target_template)
            
            if not source_template or not target_template:
                continue
            
            # Check if output exists in source
            source_outputs = self._get_template_outputs(source_template)
            if conn.source_output not in source_outputs:
                issues.append(ValidationIssue(
                    severity="warning",
                    category="unknown_output",
                    message=f"Output '{conn.source_output}' not found in template '{conn.source_template}'",
                    involved_templates=[conn.source_template, conn.target_template]
                ))
            
            # Check if input exists in target
            target_inputs = self._get_template_inputs(target_template)
            if conn.target_input not in target_inputs:
                issues.append(ValidationIssue(
                    severity="warning",
                    category="unknown_input",
                    message=f"Input '{conn.target_input}' not found in template '{conn.target_template}'",
                    involved_templates=[conn.source_template, conn.target_template]
                ))
        
        return issues
    
    def _get_template_outputs(self, template: Dict[str, Any]) -> List[str]:
        """Get list of outputs from a template"""
        outputs = []
        
        # Check process flow for outputs
        process_flow = template.get("process_flow", [])
        for step in process_flow:
            outputs.extend(step.get("outputs", []))
        
        # Check primitives for outputs
        primitives = template.get("primitives_used", [])
        from mcp_des.dynamic_generator import AVAILABLE_PRIMITIVES
        for primitive in primitives:
            if primitive in AVAILABLE_PRIMITIVES:
                outputs.extend(AVAILABLE_PRIMITIVES[primitive].get("outputs", []))
        
        return outputs
    
    def _get_template_inputs(self, template: Dict[str, Any]) -> List[str]:
        """Get list of inputs from a template"""
        inputs = []
        
        # Check process flow for inputs
        process_flow = template.get("process_flow", [])
        for step in process_flow:
            inputs.extend(step.get("inputs", []))
        
        return inputs
    
    def _check_time_scales(self, spec: CompositionSpec) -> List[ValidationIssue]:
        """Check time scale consistency"""
        issues = []
        
        # Check for templates without time scales
        templates_with_scales = {s.template_name for s in spec.time_scales}
        
        for template_name in spec.templates:
            if template_name not in templates_with_scales:
                issues.append(ValidationIssue(
                    severity="warning",
                    category="time_scale",
                    message=f"Template '{template_name}' has no time scale specified, using default",
                    involved_templates=[template_name]
                ))
        
        # Check for extreme time scale differences
        scale_factors = [s.scale_factor for s in spec.time_scales]
        if scale_factors:
            max_scale = max(scale_factors)
            min_scale = min(scale_factors)
            
            if max_scale / min_scale > 1000:
                issues.append(ValidationIssue(
                    severity="warning",
                    category="time_scale",
                    message=f"Large time scale difference detected (ratio {max_scale/min_scale:.0f}), may cause simulation issues",
                    involved_templates=[s.template_name for s in spec.time_scales]
                ))

        # Warn on mixed (heterogeneous) base units. Composing templates that
        # measure time in different units (e.g. minutes vs. hours) requires
        # explicit conversion, so surface it even when the scale ratio is small.
        base_units = {s.base_unit for s in spec.time_scales}
        if len(base_units) > 1:
            issues.append(ValidationIssue(
                severity="warning",
                category="time_scale",
                message=f"Mixed time scales detected ({', '.join(sorted(base_units))}); "
                        f"ensure inter-template time conversions are correct",
                involved_templates=[s.template_name for s in spec.time_scales]
            ))

        return issues
    
    def _generate_composed_code(self, spec: CompositionSpec) -> str:
        """Generate Simulus code for composed model (legacy method)"""
        return self._generate_composed_code_with_bridges(spec)
    
    def _generate_composed_code_with_bridges(self, spec: CompositionSpec) -> str:
        """Generate Simulus code for composed model with proper data flow bridges"""
        
        code_parts = [
            f'"""',
            f'{spec.name.replace("_", " ").title()}',
            f'Composed model from templates: {", ".join(spec.templates)}',
            f'"""',
            '',
            'import simulus',
            'from random import expovariate, gauss, seed, random',
            'import json',
            'from typing import Dict, Any, Optional, Callable',
            'from dataclasses import dataclass, field',
            '',
            '# Entity class for data flow',
            'class Entity:',
            '    def __init__(self, entity_id: int, creation_time: float):',
            '        self.id = entity_id',
            '        self.creation_time = creation_time',
            '        self.attributes: Dict[str, Any] = {}',
            '        self.history: list = []',
            '',
            '    def record_event(self, event_type: str, time: float, details: Dict = None):',
            '        self.history.append((event_type, time, details or {}))',
            '',
            '# Entity counter for unique IDs',
            '_entity_counter = 0',
            '',
            'def create_entity(creation_time: float, attributes: Dict = None) -> Entity:',
            '    global _entity_counter',
            '    _entity_counter += 1',
            '    entity = Entity(_entity_counter, creation_time)',
            '    if attributes:',
            '        entity.attributes.update(attributes)',
            '    entity.record_event("created", creation_time)',
            '    return entity',
            '',
            'def run_simulation(parameters=None):',
            '    if parameters is None:',
            '        parameters = {}',
            '',
            '    seed(parameters.get("seed", 42))',
            '    sim = simulus.simulator()',
            '    metrics = {}',
            '    global _entity_counter',
            '    _entity_counter = 0',
            ''
        ]
        
        # Generate shared resources
        for resource in spec.shared_resources:
            code_parts.extend(self._generate_shared_resource(resource))
        
        # Generate bridges for data flow connections
        code_parts.extend(self._generate_bridge_code(spec))
        
        # Generate code for each template
        for template_name in spec.templates:
            template = self.template_registry.get(template_name)
            if template:
                code_parts.extend(self._generate_template_code_with_bridges(template, template_name, spec))
        
        # Generate connection setup code
        code_parts.extend(self._generate_connection_setup_code(spec))
        
        # Add simulation run
        code_parts.extend([
            '',
            '    # Run simulation',
            '    sim_time = parameters.get("simulation_time", 1000)',
            '    sim.run(sim_time)',
            '',
            '    # Collect results',
            '    results = {}',
            '    for name, data in metrics.items():',
            '        if isinstance(data, dict):',
            '            results[name] = {}',
            '            for key, value in data.items():',
            '                if isinstance(value, list) and value:',
            '                    if key in ["wait_times", "cycle_times", "service_times"]:',
            '                        results[name][key] = {',
            '                            "avg": round(sum(value) / len(value), 4),',
            '                            "min": round(min(value), 4),',
            '                            "max": round(max(value), 4)',
            '                        }',
            '                    else:',
            '                        results[name][key] = len(value)',
            '                else:',
            '                    results[name][key] = value',
            '',
            '    return {',
            '        "metrics": results,',
            '        "composition_name": "' + spec.name + '",',
            '        "templates": ' + str(spec.templates) + ',',
            '        "simulation_time": sim_time',
            '    }',
            '',
            'if __name__ == "__main__":',
            '    results = run_simulation()',
            '    print(json.dumps(results, indent=2))'
        ])
        
        return '\n'.join(code_parts)
    
    def _generate_shared_resource(self, resource: SharedResource) -> List[str]:
        """Generate code for a shared resource"""
        lines = [
            f'    # Shared Resource: {resource.name}',
            f'    {resource.name} = sim.resource(capacity={resource.capacity})',
            f'    metrics["{resource.name}"] = {{"acquisitions": 0, "releases": 0}}',
            ''
        ]
        return lines
    
    def _generate_template_code(self, template: Dict[str, Any], template_name: str, spec: CompositionSpec) -> List[str]:
        """Generate code for a template instance (legacy)"""
        return self._generate_template_code_with_bridges(template, template_name, spec)
    
    def _generate_template_code_with_bridges(self, template: Dict[str, Any], template_name: str, spec: CompositionSpec) -> List[str]:
        """Generate code for a template instance with bridge connections"""
        lines = [f'    # Template: {template_name}']
        
        # Get time scale for this template
        time_scale = 1.0
        for scale in spec.time_scales:
            if scale.template_name == template_name:
                time_scale = scale.scale_factor
                break
        
        # Check if template uses shared resources
        shared_for_template = []
        for resource in spec.shared_resources:
            if template_name in resource.shared_by:
                shared_for_template.append(resource)
        
        # Determine if this template has input/output connections
        has_input_connection = any(
            conn.target_template == template_name and conn.connection_type == ConnectionType.DATA_FLOW
            for conn in spec.connections
        )
        has_output_connection = any(
            conn.source_template == template_name and conn.connection_type == ConnectionType.DATA_FLOW
            for conn in spec.connections
        )
        
        # Get connected bridge names
        input_bridge = None
        output_bridge = None
        
        for conn in spec.connections:
            if conn.connection_type == ConnectionType.DATA_FLOW:
                if conn.target_template == template_name:
                    input_bridge = f"bridge_{conn.source_template}_{conn.target_template}_store"
                if conn.source_template == template_name:
                    output_bridge = f"bridge_{conn.source_template}_{conn.target_template}_store"
        
        # Generate template code based on template type
        template_type = template.get("template_type", "generic")
        
        if template_type in ["GGcQueue", "MMcQueue"] or any(t in template.get("primitives_used", []) for t in ["GGcQueue", "MMcQueue"]):
            lines.extend(self._generate_ggc_queue_code(template_name, template, has_input_connection, has_output_connection, input_bridge, output_bridge, time_scale))
        elif template_type == "AssemblyStation":
            lines.extend(self._generate_assembly_station_code(template_name, template, has_input_connection, has_output_connection, input_bridge, output_bridge, time_scale))
        elif template_type == "InventorySystem":
            lines.extend(self._generate_inventory_system_code(template_name, template, has_input_connection, has_output_connection, input_bridge, output_bridge, time_scale))
        else:
            # Generic template code generation
            lines.extend(self._generate_generic_template_code(template_name, template, has_input_connection, has_output_connection, input_bridge, output_bridge, time_scale))
        
        lines.append('')
        return lines
    
    def _generate_ggc_queue_code(self, template_name: str, template: Dict, has_input: bool, has_output: bool, input_bridge: str, output_bridge: str, time_scale: float) -> List[str]:
        """Generate G/G/c queue code with bridge connections"""
        lines = []
        params = template.get("parameters", {})
        
        arrival_rate = params.get("arrival_rate", 1.0)
        service_rate = params.get("service_rate", 2.0)
        c = params.get("c", 1)
        
        lines.append(f'    # G/G/c Queue: {template_name}')
        lines.append(f'    {template_name}_server = sim.resource(capacity={c})')
        lines.append(f'    {template_name}_queue = []')
        lines.append(f'    {template_name}_completed = []')
        lines.append(f'    metrics["{template_name}"] = {{"served": 0, "wait_times": []}}')
        lines.append('')
        
        # If no input connection, generate entities
        if not has_input:
            lines.append(f'    # Entity generation for {template_name}')
            lines.append(f'    def {template_name}_generator():')
            lines.append(f'        while True:')
            lines.append(f'            inter_arrival = random() * {1.0/arrival_rate if arrival_rate > 0 else 1.0}')
            if time_scale != 1.0:
                lines.append(f'            sim.sleep(inter_arrival * {time_scale})')
            else:
                lines.append(f'            sim.sleep(inter_arrival)')
            lines.append(f'            entity = create_entity(sim.now, {{"source": "{template_name}"}})')
            lines.append(f'            {template_name}_queue.append((entity, sim.now))')
            lines.append(f'            sim.process({template_name}_server_process, entity)')
            lines.append(f'    sim.process({template_name}_generator)')
            lines.append('')
        else:
            # Read from input bridge
            lines.append(f'    # Input reader for {template_name} from bridge')
            lines.append(f'    def {template_name}_input_reader():')
            lines.append(f'        while True:')
            lines.append(f'            entity = {input_bridge}.get()')
            lines.append(f'            entity.record_event("arrive_{template_name}", sim.now)')
            lines.append(f'            {template_name}_queue.append((entity, sim.now))')
            lines.append(f'            sim.process({template_name}_server_process, entity)')
            lines.append(f'    sim.process({template_name}_input_reader)')
            lines.append('')
        
        # Server process
        lines.append(f'    # Server process for {template_name}')
        lines.append(f'    def {template_name}_server_process(entity):')
        lines.append(f'        arrival_time = sim.now')
        lines.append(f'        with {template_name}_server:')
        lines.append(f'            wait_time = sim.now - arrival_time')
        lines.append(f'            metrics["{template_name}"]["wait_times"].append(wait_time)')
        lines.append(f'            service_time = random() * {1.0/service_rate if service_rate > 0 else 1.0}')
        if time_scale != 1.0:
            lines.append(f'            sim.sleep(service_time * {time_scale})')
        else:
            lines.append(f'            sim.sleep(service_time)')
        lines.append(f'        entity.record_event("complete_{template_name}", sim.now)')
        lines.append(f'        metrics["{template_name}"]["served"] += 1')
        
        # Output handling
        if has_output and output_bridge:
            lines.append(f'        {output_bridge}.put(entity)')
        else:
            lines.append(f'        {template_name}_completed.append(entity)')
        lines.append('')
        
        return lines
    
    def _generate_assembly_station_code(self, template_name: str, template: Dict, has_input: bool, has_output: bool, input_bridge: str, output_bridge: str, time_scale: float) -> List[str]:
        """Generate Assembly Station code with bridge connections"""
        lines = []
        params = template.get("parameters", {})
        
        capacity = params.get("resource_capacity", 1)
        
        lines.append(f'    # Assembly Station: {template_name}')
        lines.append(f'    {template_name}_resource = sim.resource(capacity={capacity})')
        lines.append(f'    {template_name}_completed = []')
        lines.append(f'    metrics["{template_name}"] = {{"assemblies": 0}}')
        lines.append('')
        
        if has_input and input_bridge:
            # Read from input bridge
            lines.append(f'    # Input reader for {template_name}')
            lines.append(f'    def {template_name}_input_reader():')
            lines.append(f'        while True:')
            lines.append(f'            entity = {input_bridge}.get()')
            lines.append(f'            entity.record_event("arrive_{template_name}", sim.now)')
            lines.append(f'            sim.process({template_name}_assembly_process, entity)')
            lines.append(f'    sim.process({template_name}_input_reader)')
            lines.append('')
        
        # Assembly process
        lines.append(f'    # Assembly process for {template_name}')
        lines.append(f'    def {template_name}_assembly_process(entity):')
        lines.append(f'        with {template_name}_resource:')
        lines.append(f'            assembly_time = random() * 2')  # Simplified
        if time_scale != 1.0:
            lines.append(f'            sim.sleep(assembly_time * {time_scale})')
        else:
            lines.append(f'            sim.sleep(assembly_time)')
        lines.append(f'        entity.record_event("assembly_complete_{template_name}", sim.now)')
        lines.append(f'        entity.attributes["assembled"] = True')
        lines.append(f'        metrics["{template_name}"]["assemblies"] += 1')
        
        # Output handling
        if has_output and output_bridge:
            lines.append(f'        {output_bridge}.put(entity)')
        else:
            lines.append(f'        {template_name}_completed.append(entity)')
        lines.append('')
        
        return lines
    
    def _generate_inventory_system_code(self, template_name: str, template: Dict, has_input: bool, has_output: bool, input_bridge: str, output_bridge: str, time_scale: float) -> List[str]:
        """Generate Inventory System code with bridge connections"""
        lines = []
        params = template.get("parameters", {})
        
        initial_level = params.get("initial_level", 100)
        
        lines.append(f'    # Inventory System: {template_name}')
        lines.append(f'    {template_name}_inventory = {initial_level}')
        lines.append(f'    {template_name}_fulfilled = []')
        lines.append(f'    metrics["{template_name}"] = {{"fulfilled": 0, "stockouts": 0}}')
        lines.append('')
        
        if has_input and input_bridge:
            # Read from input bridge
            lines.append(f'    # Input reader for {template_name}')
            lines.append(f'    def {template_name}_input_reader():')
            lines.append(f'        while True:')
            lines.append(f'            entity = {input_bridge}.get()')
            lines.append(f'            entity.record_event("arrive_{template_name}", sim.now)')
            lines.append(f'            demand = entity.attributes.get("demand_size", 1)')
            lines.append(f'            if {template_name}_inventory >= demand:')
            lines.append(f'                {template_name}_inventory -= demand')
            lines.append(f'                entity.record_event("fulfilled", sim.now)')
            lines.append(f'                metrics["{template_name}"]["fulfilled"] += 1')
            if has_output and output_bridge:
                lines.append(f'                {output_bridge}.put(entity)')
            else:
                lines.append(f'                {template_name}_fulfilled.append(entity)')
            lines.append(f'            else:')
            lines.append(f'                entity.record_event("stockout", sim.now)')
            lines.append(f'                metrics["{template_name}"]["stockouts"] += 1')
            lines.append(f'    sim.process({template_name}_input_reader)')
            lines.append('')
        
        return lines
    
    def _generate_generic_template_code(self, template_name: str, template: Dict, has_input: bool, has_output: bool, input_bridge: str, output_bridge: str, time_scale: float) -> List[str]:
        """Generate generic template code with bridge connections"""
        lines = []
        lines.append(f'    # Generic template: {template_name}')
        lines.append(f'    {template_name}_processed = []')
        lines.append(f'    metrics["{template_name}"] = {{"count": 0}}')
        lines.append('')
        
        if has_input and input_bridge:
            lines.append(f'    # Input reader for {template_name}')
            lines.append(f'    def {template_name}_input_reader():')
            lines.append(f'        while True:')
            lines.append(f'            entity = {input_bridge}.get()')
            lines.append(f'            entity.record_event("arrive_{template_name}", sim.now)')
            lines.append(f'            sim.process({template_name}_process, entity)')
            lines.append(f'    sim.process({template_name}_input_reader)')
            lines.append('')
        
        lines.append(f'    def {template_name}_process(entity):')
        lines.append(f'        # Generic processing')
        lines.append(f'        sim.sleep(random())')
        lines.append(f'        entity.record_event("complete_{template_name}", sim.now)')
        lines.append(f'        metrics["{template_name}"]["count"] += 1')
        
        if has_output and output_bridge:
            lines.append(f'        {output_bridge}.put(entity)')
        else:
            lines.append(f'        {template_name}_processed.append(entity)')
        lines.append('')
        
        return lines
    
    def _modify_template_code(self, code: str, template_name: str, shared_resources: List[SharedResource], time_scale: float) -> str:
        """Modify template code to use shared resources and time scales"""
        lines = code.split('\n')
        modified = []
        
        in_function = False
        indent_level = 0
        
        for line in lines:
            stripped = line.strip()
            
            # Skip import lines and module-level code
            if stripped.startswith(('import ', 'from ', 'def ', 'if __name__')):
                continue
            
            # Skip function definition and initialization
            if 'def run_simulation' in stripped or 'if parameters is None' in stripped:
                in_function = True
                continue
            
            # Adjust indentation (remove 4 spaces from template code)
            if line.startswith('    '):
                modified_line = '    ' + line[4:]  # Add composition indent, keep template indent
            elif line.startswith('\t'):
                modified_line = '    ' + line[1:]  # Convert tab to spaces
            else:
                modified_line = '    ' + line if stripped else line
            
            # Replace resource creation with shared resource usage
            for resource in shared_resources:
                if 'sim.resource' in modified_line and resource.resource_type == "ResourcePool":
                    # Comment out resource creation, use shared
                    modified_line = f'    # Using shared resource: {resource.name}'
                    break
            
            # Apply time scale to sleep calls
            if 'sim.sleep(' in modified_line and time_scale != 1.0:
                # Add time scale factor
                modified_line = re.sub(
                    r'sim\.sleep\(([^)]+)\)',
                    rf'sim.sleep(\1 * {time_scale})',
                    modified_line
                )
            
            modified.append(modified_line)
        
        return '\n'.join(modified)
    
    def _generate_connection_code(self, spec: CompositionSpec) -> List[str]:
        """Generate code for connections between templates using Store-based bridges (legacy)"""
        return self._generate_bridge_code(spec)
    
    def _generate_bridge_code(self, spec: CompositionSpec) -> List[str]:
        """Generate code for Store-based bridges between templates"""
        lines = ['    # Data flow bridges between templates', '']
        
        # Generate bridges for data flow connections
        for conn in spec.connections:
            if conn.connection_type == ConnectionType.DATA_FLOW:
                bridge_name = f"bridge_{conn.source_template}_{conn.target_template}"
                lines.append(f'    # Bridge: {conn.source_template}.{conn.source_output} -> {conn.target_template}.{conn.target_input}')
                # Create Simulus Store for the bridge - this provides blocking get/put
                lines.append(f'    {bridge_name}_store = sim.store()')
                lines.append(f'    metrics["{bridge_name}"] = {{"entities_passed": 0}}')
                lines.append('')
        
        return lines
    
    def _generate_connection_setup_code(self, spec: CompositionSpec) -> List[str]:
        """Generate code to set up connections between templates"""
        lines = ['    # Bridge connection setup', '']
        
        # Track which templates have inputs/outputs connected
        templates_with_inputs = set()
        templates_with_outputs = set()
        
        for conn in spec.connections:
            if conn.connection_type == ConnectionType.DATA_FLOW:
                templates_with_inputs.add(conn.target_template)
                templates_with_outputs.add(conn.source_template)
                
                bridge_name = f"bridge_{conn.source_template}_{conn.target_template}"
                lines.append(f'    # Connect {conn.source_template} output to {conn.target_template} input')
                lines.append(f'    {conn.source_template}_output_store = {bridge_name}_store')
                lines.append(f'    {conn.target_template}_input_store = {bridge_name}_store')
                lines.append('')
        
        lines.append('    # Template instantiation with bridge connections')
        lines.append('')
        
        return lines
    
    def get_composition(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a composition by name"""
        return self.compositions.get(name)
    
    def list_compositions(self) -> List[str]:
        """List all compositions"""
        return list(self.compositions.keys())


# Singleton instance
_composer = None

def get_composer(template_registry: Dict[str, Any] = None) -> TemplateComposer:
    """Get or create the singleton composer instance.

    When a ``template_registry`` is supplied, it always replaces the cached
    composer's registry. Without this, the singleton would keep the registry it
    was first created with and silently ignore the ``template_registry``
    argument on later calls, causing ``compose_models``/``validate_composition``
    to report valid templates as missing (an order-dependent bug).
    """
    global _composer
    if _composer is None:
        _composer = TemplateComposer(template_registry)
    elif template_registry is not None:
        _composer.template_registry = template_registry
    return _composer


def compose_models(
    template_names: List[str],
    connections: List[Dict[str, Any]],
    shared_resources: List[Dict[str, Any]] = None,
    time_scales: List[Dict[str, Any]] = None,
    composition_name: str = "composed_model",
    template_registry: Dict[str, Any] = None,
    auto_time_scale: bool = False,
    description: Optional[str] = None
) -> Dict[str, Any]:
    """
    Compose multiple templates into a unified model.
    
    Args:
        template_names: List of template names to compose
        connections: Connection specifications between templates
        shared_resources: Shared resource specifications
        time_scales: Time scale specifications for each template
        composition_name: Name for the composed model
        template_registry: Registry of available templates
        auto_time_scale: Enable automatic time scale detection
        description: Natural language description for auto time scale detection
        
    Returns:
        Dictionary with composition results
    """
    composer = get_composer(template_registry)
    return composer.compose_templates(
        template_names, connections, shared_resources, time_scales, composition_name,
        auto_time_scale=auto_time_scale, description=description
    )


def validate_composition(
    template_names: List[str],
    connections: List[Dict[str, Any]],
    shared_resources: List[Dict[str, Any]] = None,
    time_scales: List[Dict[str, Any]] = None,
    template_registry: Dict[str, Any] = None
) -> List[Dict[str, Any]]:
    """
    Validate a composition without generating code.
    
    Returns:
        List of validation issues
    """
    composer = get_composer(template_registry)
    
    spec = composer._build_spec(
        template_names, connections, shared_resources, time_scales, "validation"
    )
    
    issues = composer.validate_composition(spec)
    
    return [
        {
            "severity": i.severity,
            "category": i.category,
            "message": i.message,
            "involved_templates": i.involved_templates
        }
        for i in issues
    ]
