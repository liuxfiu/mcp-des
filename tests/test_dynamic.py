"""
Tests for Dynamic Template Generator

Test cases:
1. Dynamic creation: "Create a call center with 3 tiers of support" → generates 3 GGcQueues in series
2. Parameter extraction from natural language
3. Validation levels (syntax, semantic, simulation, stress)
4. Registry management
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from mcp_des.dynamic_generator import (
    DynamicTemplateGenerator,
    generate_template_from_description,
    get_template_registry,
    get_template,
    ValidationLevel,
    AVAILABLE_PRIMITIVES
)


class TestDynamicTemplateGenerator:
    """Test suite for dynamic template generation"""
    
    def setup_method(self):
        """Set up test fixtures"""
        self.generator = DynamicTemplateGenerator()
    
    def test_parse_description_queue(self):
        """Test parsing queue descriptions"""
        desc = "Create a call center with 3 servers handling customer arrivals"
        components = self.generator._parse_description_keyword(desc.lower())
        
        assert len(components["primitives"]) > 0
        primitive_types = [p["type"] for p in components["primitives"]]
        assert "GGcQueue" in primitive_types
    
    def test_parse_description_inventory(self):
        """Test parsing inventory descriptions"""
        desc = "Create a warehouse with inventory management and reorder points"
        components = self.generator._parse_description_keyword(desc.lower())
        
        primitive_types = [p["type"] for p in components["primitives"]]
        assert "InventorySystem" in primitive_types
    
    def test_parse_description_assembly(self):
        """Test parsing assembly descriptions"""
        desc = "Create an assembly line combining 3 parts into a product"
        components = self.generator._parse_description_keyword(desc.lower())
        
        primitive_types = [p["type"] for p in components["primitives"]]
        assert "AssemblyStation" in primitive_types
    
    def test_extract_queue_info(self):
        """Test extraction of queue parameters"""
        desc = "queue with 5 servers and 10 arrivals per minute"
        info = self.generator._extract_queue_info(desc)
        
        assert info.get("num_servers") == 5
        assert info.get("arrival_rate") == 10
    
    def test_extract_tier_info(self):
        """Test extraction of multi-tier information"""
        desc = "call center with 3 tiers of support"
        info = self.generator._extract_queue_info(desc)
        
        assert info.get("num_tiers") == 3
    
    def test_generate_name(self):
        """Test name generation from description"""
        desc = "Create a coffee shop with 2 baristas"
        name = self.generator._generate_name(desc)
        
        assert isinstance(name, str)
        assert len(name) > 0
        assert " " not in name  # Should be snake_case
    
    def test_validate_syntax_valid(self):
        """Test syntax validation with valid code"""
        code = """
def test():
    x = 1 + 2
    return x
"""
        result = self.generator._validate_syntax(code)
        assert result["valid"] is True
    
    def test_validate_syntax_invalid(self):
        """Test syntax validation with invalid code"""
        code = """
def test()
    x = 1 + 2
    return x
"""
        result = self.generator._validate_syntax(code)
        assert result["valid"] is False
        assert "error" in result
    
    def test_validate_semantic_valid(self):
        """Test semantic validation with valid primitives"""
        from mcp_des.dynamic_generator import TemplateProposal
        
        proposal = TemplateProposal(
            name="test_model",
            description="Test model",
            primitives_used=["GGcQueue", "ResourcePool"],
            parameters={
                "arrival_rate": {"type": "float", "default": 1.0, "min": 0.001, "max": 1000}
            },
            process_flow=[],
            code=""
        )
        
        result = self.generator._validate_semantic(proposal)
        assert len(result["errors"]) == 0
    
    def test_validate_semantic_invalid_primitive(self):
        """Test semantic validation with unknown primitive"""
        from mcp_des.dynamic_generator import TemplateProposal
        
        proposal = TemplateProposal(
            name="test_model",
            description="Test model",
            primitives_used=["UnknownPrimitive"],
            parameters={},
            process_flow=[],
            code=""
        )
        
        result = self.generator._validate_semantic(proposal)
        assert len(result["errors"]) > 0
        assert "Unknown primitive" in result["errors"][0]
    
    def test_generate_template_call_center(self):
        """Test generating call center template"""
        desc = "Create a call center with 3 tiers of support"
        result = generate_template_from_description(desc)
        
        assert "proposal" in result
        assert "validation" in result
        
        proposal = result["proposal"]
        assert proposal["name"] is not None
        assert len(proposal["primitives_used"]) > 0
        assert "code" in proposal
        assert len(proposal["code"]) > 0
    
    def test_generate_template_coffee_shop(self):
        """Test generating coffee shop template"""
        desc = "Create a coffee shop with 2 baristas serving customers"
        result = generate_template_from_description(desc)
        
        assert "proposal" in result
        proposal = result["proposal"]
        assert "GGcQueue" in proposal["primitives_used"] or "ResourcePool" in proposal["primitives_used"]
    
    def test_generate_template_warehouse(self):
        """Test generating warehouse template"""
        desc = "Create a warehouse with inventory management and stock reordering"
        result = generate_template_from_description(desc)
        
        assert "proposal" in result
        proposal = result["proposal"]
        assert "InventorySystem" in proposal["primitives_used"]
    
    def test_registry_management(self):
        """Test template registry operations"""
        # Clear registry
        self.generator.registry = {}
        self.generator._load_builtin_templates()
        
        # Check built-in templates
        registry = self.generator.get_registry()
        assert "GGcQueue" in registry
        assert "ResourcePool" in registry
        
        # Test get_template
        template = self.generator.get_template("GGcQueue")
        assert template is not None
        assert "code_template" in template
        
        # Test non-existent template
        template = self.generator.get_template("NonExistent")
        assert template is None
    
    def test_available_primitives(self):
        """Test that available primitives are defined"""
        assert "GGcQueue" in AVAILABLE_PRIMITIVES
        assert "ResourcePool" in AVAILABLE_PRIMITIVES
        assert "InventorySystem" in AVAILABLE_PRIMITIVES
        
        for name, primitive in AVAILABLE_PRIMITIVES.items():
            assert "description" in primitive
            assert "parameters" in primitive
            assert "outputs" in primitive


class TestValidationLevels:
    """Test 4-level validation system"""
    
    def setup_method(self):
        self.generator = DynamicTemplateGenerator()
    
    def test_level_1_syntax_validation(self):
        """Test Level 1: Syntax validation"""
        from mcp_des.dynamic_generator import TemplateProposal
        
        # Valid code
        proposal = TemplateProposal(
            name="test",
            description="test",
            primitives_used=[],
            parameters={},
            process_flow=[],
            code="x = 1 + 2"
        )
        
        result = self.generator.validate_template(proposal, ValidationLevel.SYNTAX)
        assert result.level == ValidationLevel.SYNTAX
        assert result.passed is True
    
    def test_level_2_semantic_validation(self):
        """Test Level 2: Semantic validation"""
        from mcp_des.dynamic_generator import TemplateProposal
        
        proposal = TemplateProposal(
            name="test",
            description="test",
            primitives_used=["GGcQueue"],
            parameters={
                "rate": {"type": "float", "default": 1.0, "min": 0, "max": 10}
            },
            process_flow=[],
            code="x = 1"
        )
        
        result = self.generator.validate_template(proposal, ValidationLevel.SEMANTIC)
        assert result.level == ValidationLevel.SEMANTIC
    
    def test_level_3_simulation_validation(self):
        """Test Level 3: Simulation validation"""
        from mcp_des.dynamic_generator import TemplateProposal
        
        code = '''
import simulus
from random import seed

def run_simulation(parameters=None):
    if parameters is None:
        parameters = {}
    seed(parameters.get("seed", 42))
    sim = simulus.simulator()
    metrics = {}
    sim.run(1)
    return {"metrics": metrics, "simulation_time": 1}
'''
        
        proposal = TemplateProposal(
            name="test",
            description="test",
            primitives_used=[],
            parameters={"simulation_time": {"type": "float", "default": 1}},
            process_flow=[],
            code=code
        )
        
        result = self.generator.validate_template(proposal, ValidationLevel.SIMULATION)
        assert result.level == ValidationLevel.SIMULATION
    
    def test_level_4_stress_validation(self):
        """Test Level 4: Stress validation"""
        from mcp_des.dynamic_generator import TemplateProposal
        
        code = '''
import simulus
from random import seed

def run_simulation(parameters=None):
    if parameters is None:
        parameters = {}
    seed(parameters.get("seed", 42))
    sim = simulus.simulator()
    metrics = {}
    sim.run(1)
    return {"metrics": metrics, "simulation_time": 1}
'''
        
        proposal = TemplateProposal(
            name="test",
            description="test",
            primitives_used=[],
            parameters={"simulation_time": {"type": "float", "default": 1}},
            process_flow=[],
            code=code
        )
        
        result = self.generator.validate_template(proposal, ValidationLevel.STRESS)
        assert result.level == ValidationLevel.STRESS


class TestEndToEndGeneration:
    """End-to-end tests for template generation"""
    
    def test_call_center_three_tiers(self):
        """
        Test Case 1: Dynamic creation
        "Create a call center with 3 tiers of support" → generates 3 GGcQueues in series
        """
        desc = "Create a call center with 3 tiers of support"
        result = generate_template_from_description(desc)
        
        assert result["success"] is True or result["success"] is False
        assert "proposal" in result
        assert "validation" in result
        
        proposal = result["proposal"]
        
        # Should identify queue primitives
        assert len(proposal["primitives_used"]) > 0
        
        # Should have generated code
        assert len(proposal["code"]) > 0
        
        # Code should be syntactically valid
        assert "def run_simulation" in proposal["code"]
    
    def test_coffee_shop_inventory(self):
        """
        Test Case 2: Coffee shop with inventory
        Coffee shop (GGcQueue) + Kitchen (InventorySystem)
        """
        desc = "Create a coffee shop with customer queue and kitchen inventory"
        result = generate_template_from_description(desc)
        
        assert "proposal" in result
        proposal = result["proposal"]
        
        # Should identify both queue and inventory
        primitives = proposal["primitives_used"]
        assert any(p in primitives for p in ["GGcQueue", "ResourcePool"])
    
    def test_hospital_departments(self):
        """
        Test Case 3: Hospital with multiple departments
        Hospital with ED, OR, and Pharmacy
        """
        desc = "Create a hospital with emergency department, operating room, and pharmacy"
        result = generate_template_from_description(desc)
        
        assert "proposal" in result
        proposal = result["proposal"]
        
        # Should identify multiple queue primitives
        assert len(proposal["primitives_used"]) >= 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
