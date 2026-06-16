"""
Integration test for MCP-DES dynamic generation and composition
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from mcp_des import (
    create_template,
    compose_models_tool,
    validate_composition_tool,
    get_template_registry_tool,
    get_template_tool
)
import json


def test_create_template():
    """Test creating a template from description"""
    print("\n=== Test: Create Template ===")
    
    result = create_template("Create a call center with 3 tiers of support")
    data = json.loads(result)
    
    print(f"Success: {data['success']}")
    print(f"Template Name: {data['proposal']['name']}")
    print(f"Primitives: {data['proposal']['primitives_used']}")
    print(f"Validation: {data['validation']['level']} - Passed: {data['validation']['passed']}")
    
    assert data['success'], "Template creation should succeed"
    assert 'GGcQueue' in data['proposal']['primitives_used'], "Should detect GGcQueue"


def test_get_registry():
    """Test getting template registry"""
    print("\n=== Test: Get Template Registry ===")
    
    result = get_template_registry_tool()
    data = json.loads(result)
    
    print(f"Success: {data['success']}")
    print(f"Template Count: {data['count']}")
    print(f"Templates: {list(data['templates'].keys())}")
    
    assert data['success'], "Should get registry"
    assert data['count'] > 0, "Should have templates"


def test_compose_coffee_shop():
    """Test composing coffee shop + kitchen"""
    print("\n=== Test: Compose Coffee Shop + Kitchen ===")
    
    # First create templates
    coffee_result = json.loads(create_template("Create a coffee shop with customer queue"))
    kitchen_result = json.loads(create_template("Create a kitchen inventory system"))
    
    if not coffee_result['success'] or not kitchen_result['success']:
        print("Skipping - template creation failed")
        return
    
    connections = [
        {
            "source": coffee_result['proposal']['name'],
            "source_output": "departures",
            "target": kitchen_result['proposal']['name'],
            "target_input": "orders"
        }
    ]
    
    shared_resources = [
        {
            "name": "staff",
            "type": "ResourcePool",
            "capacity": 3,
            "shared_by": [coffee_result['proposal']['name'], kitchen_result['proposal']['name']]
        }
    ]
    
    result = compose_models_tool(
        template_names=[coffee_result['proposal']['name'], kitchen_result['proposal']['name']],
        connections=connections,
        shared_resources=shared_resources,
        composition_name="coffee_shop_full"
    )
    
    data = json.loads(result)
    print(f"Success: {data.get('success')}")
    print(f"Composition Name: {data.get('composition_name')}")
    
    if data.get('warnings'):
        print(f"Warnings: {len(data['warnings'])}")


def test_validate_hospital():
    """Test validating hospital composition"""
    print("\n=== Test: Validate Hospital Composition ===")
    
    # Create templates
    templates = {}
    for desc, name in [
        ("Create an emergency department queue", "ed"),
        ("Create an operating room", "or"),
        ("Create a pharmacy inventory", "pharmacy")
    ]:
        result = json.loads(create_template(desc))
        if result['success']:
            templates[name] = result['proposal']['name']
    
    if len(templates) < 3:
        print(f"Skipping - only {len(templates)} templates created")
        return
    
    connections = [
        {"source": templates["ed"], "source_output": "departures", "target": templates["or"], "target_input": "patients"},
        {"source": templates["or"], "source_output": "completed_items", "target": templates["pharmacy"], "target_input": "orders"}
    ]
    
    shared_resources = [
        {"name": "nurses", "type": "ResourcePool", "capacity": 10, "shared_by": list(templates.values())}
    ]
    
    time_scales = [
        {"template": templates["ed"], "base_unit": "minute", "scale_factor": 1.0},
        {"template": templates["or"], "base_unit": "hour", "scale_factor": 60.0},
        {"template": templates["pharmacy"], "base_unit": "minute", "scale_factor": 1.0}
    ]
    
    result = validate_composition_tool(
        template_names=list(templates.values()),
        connections=connections,
        shared_resources=shared_resources,
        time_scales=time_scales
    )
    
    data = json.loads(result)
    print(f"Success: {data['success']}")
    print(f"Valid: {data['valid']}")
    print(f"Issues: {data['issue_count']}")
    
    for issue in data['issues']:
        print(f"  - [{issue['severity']}] {issue['category']}: {issue['message']}")


def test_deadlock_detection():
    """Test deadlock detection"""
    print("\n=== Test: Deadlock Detection ===")
    
    # Create simple templates
    templates = {}
    for name in ["a", "b", "c"]:
        result = json.loads(create_template(f"Create a queue system {name}"))
        if result['success']:
            templates[name] = result['proposal']['name']
    
    if len(templates) < 3:
        print("Skipping - not enough templates")
        return
    
    # Create circular connections
    connections = [
        {"source": templates["a"], "source_output": "out", "target": templates["b"], "target_input": "in"},
        {"source": templates["b"], "source_output": "out", "target": templates["c"], "target_input": "in"},
        {"source": templates["c"], "source_output": "out", "target": templates["a"], "target_input": "in"}
    ]
    
    result = validate_composition_tool(
        template_names=list(templates.values()),
        connections=connections
    )
    
    data = json.loads(result)
    print(f"Valid: {data['valid']}")
    print(f"Issues: {data['issue_count']}")
    
    deadlock_issues = [i for i in data['issues'] if i['category'] == 'deadlock']
    print(f"Deadlock Issues: {len(deadlock_issues)}")
    
    assert len(deadlock_issues) > 0, "Should detect deadlock"


if __name__ == "__main__":
    print("=" * 70)
    print("MCP-DES Integration Tests")
    print("=" * 70)
    
    try:
        test_create_template()
        test_get_registry()
        test_compose_coffee_shop()
        test_validate_hospital()
        test_deadlock_detection()
        
        print("\n" + "=" * 70)
        print("All integration tests completed!")
        print("=" * 70)
    except Exception as e:
        print(f"\nTest failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
