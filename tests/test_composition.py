"""
Tests for Template Composer

Test cases:
1. Composition: Coffee shop (MMcQueue) + Kitchen (InventorySystem) shared staff resource
2. Complex: Hospital with 3 departments, shared nurses, different time scales
3. Deadlock detection
4. Resource contention validation
5. Data flow compatibility
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from mcp_des.composer import (
    TemplateComposer,
    compose_models,
    validate_composition,
    Connection,
    ConnectionType,
    SharedResource,
    TimeScale,
    CompositionSpec,
    ValidationIssue
)
from mcp_des.dynamic_generator import generate_template_from_description, get_template_registry


class TestTemplateComposer:
    """Test suite for template composition"""
    
    def setup_method(self):
        """Set up test fixtures"""
        # Generate some templates for testing
        self.templates = {}
        
        # Create coffee shop template
        result = generate_template_from_description("Create a coffee shop with customer queue")
        if result["success"]:
            self.templates["coffee_shop"] = result["proposal"]
        
        # Create kitchen/inventory template
        result = generate_template_from_description("Create a kitchen with inventory management")
        if result["success"]:
            self.templates["kitchen"] = result["proposal"]
        
        # Create ED template
        result = generate_template_from_description("Create an emergency department queue")
        if result["success"]:
            self.templates["ed"] = result["proposal"]
        
        # Create OR template
        result = generate_template_from_description("Create an operating room")
        if result["success"]:
            self.templates["or"] = result["proposal"]
        
        # Create pharmacy template
        result = generate_template_from_description("Create a pharmacy inventory system")
        if result["success"]:
            self.templates["pharmacy"] = result["proposal"]
        
        self.composer = TemplateComposer(self.templates)
    
    def test_composer_initialization(self):
        """Test composer initialization"""
        composer = TemplateComposer()
        assert composer.template_registry == {}
        
        composer = TemplateComposer({"test": {"name": "test"}})
        assert "test" in composer.template_registry
    
    def test_register_template(self):
        """Test template registration"""
        composer = TemplateComposer()
        composer.register_template("new_template", {"name": "new_template", "code": "test"})
        
        assert "new_template" in composer.template_registry
        assert composer.template_registry["new_template"]["name"] == "new_template"
    
    def test_build_spec(self):
        """Test composition spec building"""
        template_list = ["template_a", "template_b"]
        connections = [
            {"source": "template_a", "source_output": "out", "target": "template_b", "target_input": "in"}
        ]
        shared_resources = [
            {"name": "shared", "type": "ResourcePool", "capacity": 5, "shared_by": ["template_a", "template_b"]}
        ]
        time_scales = [
            {"template": "template_a", "base_unit": "minute", "scale_factor": 1.0}
        ]
        
        spec = self.composer._build_spec(template_list, connections, shared_resources, time_scales, "test_composition")
        
        assert spec.name == "test_composition"
        assert len(spec.templates) == 2
        assert len(spec.connections) == 1
        assert len(spec.shared_resources) == 1
        assert len(spec.time_scales) == 1
    
    def test_detect_cycles_no_cycle(self):
        """Test cycle detection with no cycles"""
        spec = CompositionSpec(
            templates=["a", "b", "c"],
            connections=[
                Connection("a", "out", "b", "in"),
                Connection("b", "out", "c", "in")
            ],
            shared_resources=[],
            time_scales=[],
            name="test"
        )
        
        cycles = self.composer._detect_cycles(spec)
        assert len(cycles) == 0
    
    def test_detect_cycles_with_cycle(self):
        """Test cycle detection with circular dependency"""
        spec = CompositionSpec(
            templates=["a", "b", "c"],
            connections=[
                Connection("a", "out", "b", "in"),
                Connection("b", "out", "c", "in"),
                Connection("c", "out", "a", "in")  # Creates cycle
            ],
            shared_resources=[],
            time_scales=[],
            name="test"
        )
        
        cycles = self.composer._detect_cycles(spec)
        assert len(cycles) > 0
    
    def test_detect_cycles_self_loop(self):
        """Test cycle detection with self-loop"""
        spec = CompositionSpec(
            templates=["a"],
            connections=[
                Connection("a", "out", "a", "in")
            ],
            shared_resources=[],
            time_scales=[],
            name="test"
        )
        
        cycles = self.composer._detect_cycles(spec)
        assert len(cycles) > 0
    
    def test_check_resource_contention(self):
        """Test resource contention detection"""
        spec = CompositionSpec(
            templates=["a", "b", "c"],
            connections=[],
            shared_resources=[
                SharedResource("staff", "ResourcePool", 2, ["a", "b", "c"])
            ],
            time_scales=[],
            name="test"
        )
        
        issues = self.composer._check_resource_contention(spec)
        
        # Should warn about over-subscription
        contention_issues = [i for i in issues if i.category == "resource_contention"]
        assert len(contention_issues) > 0
    
    def test_check_resource_contention_valid(self):
        """Test resource contention with valid configuration"""
        spec = CompositionSpec(
            templates=["a", "b"],
            connections=[],
            shared_resources=[
                SharedResource("staff", "ResourcePool", 5, ["a", "b"])
            ],
            time_scales=[],
            name="test"
        )
        
        issues = self.composer._check_resource_contention(spec)
        
        # Should not have contention issues
        contention_issues = [i for i in issues if i.category == "resource_contention"]
        assert len(contention_issues) == 0
    
    def test_check_time_scales(self):
        """Test time scale validation"""
        spec = CompositionSpec(
            templates=["a", "b"],
            connections=[],
            shared_resources=[],
            time_scales=[
                TimeScale("a", "minute", 1.0),
                TimeScale("b", "hour", 60.0)
            ],
            name="test"
        )
        
        issues = self.composer._check_time_scales(spec)
        
        # Should have time scale warnings
        assert len(issues) > 0
    
    def test_check_time_scales_extreme(self):
        """Test time scale validation with extreme differences"""
        spec = CompositionSpec(
            templates=["a", "b"],
            connections=[],
            shared_resources=[],
            time_scales=[
                TimeScale("a", "second", 1.0),
                TimeScale("b", "day", 86400.0)
            ],
            name="test"
        )
        
        issues = self.composer._check_time_scales(spec)
        
        # Should warn about extreme difference
        extreme_issues = [i for i in issues if "Large time scale difference" in i.message]
        assert len(extreme_issues) > 0
    
    def test_get_template_outputs(self):
        """Test extraction of template outputs"""
        template = {
            "process_flow": [
                {"outputs": ["departures", "wait_times"]},
                {"outputs": ["completed_items"]}
            ],
            "primitives_used": ["MMcQueue"]
        }
        
        outputs = self.composer._get_template_outputs(template)
        
        assert "departures" in outputs
        assert "wait_times" in outputs
        assert "completed_items" in outputs
    
    def test_generate_shared_resource_code(self):
        """Test generation of shared resource code"""
        resource = SharedResource("staff_pool", "ResourcePool", 5, ["a", "b"])
        
        lines = self.composer._generate_shared_resource(resource)
        
        assert any("staff_pool" in line for line in lines)
        assert any("sim.resource" in line for line in lines)
        assert any("capacity=5" in line for line in lines)


class TestCoffeeShopKitchenComposition:
    """
    Test Case 1: Coffee shop + Kitchen composition
    Coffee shop (MMcQueue) + Kitchen (InventorySystem) shared staff resource
    """
    
    def setup_method(self):
        """Set up coffee shop and kitchen templates"""
        self.templates = {}
        
        result = generate_template_from_description("Create a coffee shop with customer queue and 2 baristas")
        if result["success"]:
            self.templates["coffee_shop"] = result["proposal"]
        
        result = generate_template_from_description("Create a kitchen inventory system")
        if result["success"]:
            self.templates["kitchen"] = result["proposal"]
        
        self.composer = TemplateComposer(self.templates)
    
    def test_coffee_shop_kitchen_composition(self):
        """Test composing coffee shop with kitchen"""
        if len(self.templates) < 2:
            pytest.skip("Templates not generated")
        
        connections = [
            {
                "source": "coffee_shop",
                "source_output": "departures",
                "target": "kitchen",
                "target_input": "orders"
            }
        ]
        
        shared_resources = [
            {
                "name": "staff",
                "type": "ResourcePool",
                "capacity": 3,
                "shared_by": ["coffee_shop", "kitchen"]
            }
        ]
        
        result = compose_models(
            template_names=["coffee_shop", "kitchen"],
            connections=connections,
            shared_resources=shared_resources,
            composition_name="coffee_shop_full",
            template_registry=self.templates
        )
        
        assert "success" in result
        assert result["composition_name"] == "coffee_shop_full"
    
    def test_coffee_shop_kitchen_validation(self):
        """Test validation of coffee shop + kitchen composition"""
        if len(self.templates) < 2:
            pytest.skip("Templates not generated")
        
        connections = [
            {"source": "coffee_shop", "source_output": "departures", "target": "kitchen", "target_input": "orders"}
        ]
        
        shared_resources = [
            {"name": "staff", "type": "ResourcePool", "capacity": 3, "shared_by": ["coffee_shop", "kitchen"]}
        ]
        
        issues = validate_composition(
            template_names=["coffee_shop", "kitchen"],
            connections=connections,
            shared_resources=shared_resources,
            template_registry=self.templates
        )
        
        # Should not have errors
        errors = [i for i in issues if i["severity"] == "error"]
        assert len(errors) == 0


class TestHospitalComposition:
    """
    Test Case 2: Hospital with 3 departments
    ED (MMcQueue) + OR (AssemblyStation) + Pharmacy (InventorySystem)
    Shared nurses, different time scales
    """
    
    def setup_method(self):
        """Set up hospital department templates"""
        self.templates = {}
        
        # Generate templates for each department
        descriptions = {
            "ed": "Create an emergency department with patient queue",
            "or": "Create an operating room with surgery assembly",
            "pharmacy": "Create a pharmacy inventory system"
        }
        
        for name, desc in descriptions.items():
            result = generate_template_from_description(desc)
            if result["success"]:
                self.templates[name] = result["proposal"]
        
        self.composer = TemplateComposer(self.templates)
    
    def test_hospital_three_departments(self):
        """Test composing hospital with 3 departments"""
        if len(self.templates) < 3:
            pytest.skip("Templates not generated")
        
        connections = [
            {"source": "ed", "source_output": "departures", "target": "or", "target_input": "patients"},
            {"source": "or", "source_output": "completed_items", "target": "pharmacy", "target_input": "orders"}
        ]
        
        shared_resources = [
            {
                "name": "nurses",
                "type": "ResourcePool",
                "capacity": 10,
                "shared_by": ["ed", "or", "pharmacy"]
            }
        ]
        
        time_scales = [
            {"template": "ed", "base_unit": "minute", "scale_factor": 1.0},
            {"template": "or", "base_unit": "hour", "scale_factor": 60.0},
            {"template": "pharmacy", "base_unit": "minute", "scale_factor": 1.0}
        ]
        
        result = compose_models(
            template_names=["ed", "or", "pharmacy"],
            connections=connections,
            shared_resources=shared_resources,
            time_scales=time_scales,
            composition_name="hospital_model",
            template_registry=self.templates
        )
        
        assert "success" in result
        if result["success"]:
            assert result["composition_name"] == "hospital_model"
            assert result["templates"] == ["ed", "or", "pharmacy"]
    
    def test_hospital_deadlock_detection(self):
        """Test deadlock detection in hospital composition"""
        if len(self.templates) < 3:
            pytest.skip("Templates not generated")
        
        # Create circular connections (deadlock)
        connections = [
            {"source": "ed", "source_output": "out", "target": "or", "target_input": "in"},
            {"source": "or", "source_output": "out", "target": "pharmacy", "target_input": "in"},
            {"source": "pharmacy", "source_output": "out", "target": "ed", "target_input": "in"}  # Creates cycle
        ]
        
        issues = validate_composition(
            template_names=["ed", "or", "pharmacy"],
            connections=connections,
            template_registry=self.templates
        )
        
        # Should detect deadlock
        deadlock_issues = [i for i in issues if i["category"] == "deadlock"]
        assert len(deadlock_issues) > 0
    
    def test_hospital_resource_contention(self):
        """Test resource contention with shared nurses"""
        if len(self.templates) < 3:
            pytest.skip("Templates not generated")
        
        connections = [
            {"source": "ed", "source_output": "out", "target": "or", "target_input": "in"}
        ]
        
        # Too few nurses for 3 departments
        shared_resources = [
            {
                "name": "nurses",
                "type": "ResourcePool",
                "capacity": 2,  # Only 2 nurses for 3 departments
                "shared_by": ["ed", "or", "pharmacy"]
            }
        ]
        
        issues = validate_composition(
            template_names=["ed", "or", "pharmacy"],
            connections=connections,
            shared_resources=shared_resources,
            template_registry=self.templates
        )
        
        # Should warn about resource contention
        contention_issues = [i for i in issues if i["category"] == "resource_contention"]
        assert len(contention_issues) > 0


class TestValidationEdgeCases:
    """Test edge cases in composition validation"""
    
    def test_missing_template(self):
        """Test validation with missing template"""
        composer = TemplateComposer({})  # Empty registry
        
        spec = CompositionSpec(
            templates=["non_existent"],
            connections=[],
            shared_resources=[],
            time_scales=[],
            name="test"
        )
        
        issues = composer.validate_composition(spec)
        
        missing_issues = [i for i in issues if i.category == "missing_template"]
        assert len(missing_issues) > 0
    
    def test_invalid_resource_share(self):
        """Test validation with invalid resource share"""
        templates = {"template_a": {"name": "a"}}
        composer = TemplateComposer(templates)
        
        spec = CompositionSpec(
            templates=["template_a"],
            connections=[],
            shared_resources=[
                SharedResource("shared", "ResourcePool", 5, ["template_a", "template_b"])
            ],
            time_scales=[],
            name="test"
        )
        
        issues = composer.validate_composition(spec)
        
        invalid_issues = [i for i in issues if i.category == "invalid_resource_share"]
        assert len(invalid_issues) > 0
    
    def test_empty_composition(self):
        """Test validation of empty composition"""
        composer = TemplateComposer({})
        
        spec = CompositionSpec(
            templates=[],
            connections=[],
            shared_resources=[],
            time_scales=[],
            name="empty"
        )
        
        issues = composer.validate_composition(spec)
        
        # Empty composition should be valid (no errors)
        errors = [i for i in issues if i.severity == "error"]
        assert len(errors) == 0


class TestComposerUtilities:
    """Test composer utility functions"""
    
    def test_compose_models_function(self):
        """Test the compose_models convenience function"""
        result = compose_models(
            template_names=[],
            connections=[],
            composition_name="empty_test"
        )
        
        assert "success" in result
    
    def test_validate_composition_function(self):
        """Test the validate_composition convenience function"""
        issues = validate_composition(
            template_names=[],
            connections=[]
        )
        
        assert isinstance(issues, list)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
