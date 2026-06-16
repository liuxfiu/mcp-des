"""
Example: Hospital Emergency Department with Automatic Time Scale Detection

This example demonstrates the automatic time scale detection feature of MCP-DES.
The system automatically detects the domain (hospital) and sets appropriate
time scales for different components.
"""

import simulus
from mcp_des.llm_parser import detect_time_scales
from mcp_des.composer import compose_models


def main():
    # Natural language description of the hospital system
    description = """
    Hospital emergency department with patient triage and treatment.
    Patients arrive every 10 minutes on average.
    Triage assessment takes 5 minutes.
    Treatment takes 30-60 minutes depending on severity.
    Critical patients are seen immediately.
    """
    
    print("=" * 60)
    print("MCP-DES Automatic Time Scale Detection Example")
    print("=" * 60)
    print(f"\nDescription:\n{description}\n")
    
    # Detect time scales automatically
    print("Detecting time scales...")
    templates = ["patient_arrivals", "triage_queue", "treatment_stations"]
    result = detect_time_scales(description, templates)
    
    print(f"\nDetected Domain: {result.detected_domain}")
    print(f"Base Unit: {result.base_unit}")
    print(f"Domain Scale Factor: {result.scale_factor}")
    
    print("\nTime Units Found in Description:")
    for text, parsed in result.time_units_found.items():
        print(f"  - '{text}' -> {parsed}")
    
    print("\nRecommended Scale Factors for Templates:")
    for template, scale in result.scale_factors.items():
        print(f"  - {template}: {scale}")
    
    print("\nRecommendations:")
    for rec in result.recommendations:
        print(f"  - {rec}")
    
    if result.warnings:
        print("\nWarnings:")
        for warning in result.warnings:
            print(f"  - {warning}")
    
    # Example of composing with automatic time scales
    print("\n" + "=" * 60)
    print("Composing Model with Auto Time Scale Detection")
    print("=" * 60)
    
    # Define template registry (simplified for example)
    template_registry = {
        "patient_arrivals": {
            "template_type": "MMcQueue",
            "parameters": {"arrival_rate": 6, "service_rate": 0},  # 6 per hour = every 10 min
            "primitives_used": ["EntityGenerator"]
        },
        "triage_queue": {
            "template_type": "MMcQueue", 
            "parameters": {"arrival_rate": 0, "service_rate": 12},  # 12 per hour = 5 min
            "primitives_used": ["ResourcePool"]
        },
        "treatment_stations": {
            "template_type": "MMcQueue",
            "parameters": {"arrival_rate": 0, "service_rate": 1.5, "c": 3},  # avg 40 min
            "primitives_used": ["ResourcePool"]
        }
    }
    
    # Compose with automatic time scale detection
    composition = compose_models(
        template_names=templates,
        connections=[
            {"source": "patient_arrivals", "target": "triage_queue"},
            {"source": "triage_queue", "target": "treatment_stations"}
        ],
        composition_name="hospital_ed",
        template_registry=template_registry,
        auto_time_scale=True,
        description=description
    )
    
    if composition["success"]:
        print(f"\nComposition successful: {composition['composition_name']}")
        print(f"Templates: {composition['templates']}")
        print(f"Connections: {composition['connections']}")
        
        if "auto_time_scale" in composition:
            auto = composition["auto_time_scale"]
            print(f"\nAuto-detected domain: {auto['detected_domain']}")
            print(f"Base unit: {auto['base_unit']}")
            print(f"Scale factor: {auto['scale_factor']}")
    else:
        print(f"\nComposition failed:")
        for error in composition.get("errors", []):
            print(f"  - {error['message']}")
    
    print("\n" + "=" * 60)
    print("Supply Chain Example (Different Domain)")
    print("=" * 60)
    
    # Different domain example
    supply_description = """
    Warehouse inventory system with weekly orders and daily stock checks.
    Orders arrive every 3-5 days.
    Lead time for restocking is 7-14 days.
    """
    
    supply_templates = ["order_arrivals", "inventory_system"]
    supply_result = detect_time_scales(supply_description, supply_templates)
    
    print(f"\nDescription:\n{supply_description}\n")
    print(f"Detected Domain: {supply_result.detected_domain}")
    print(f"Base Unit: {supply_result.base_unit}")
    print(f"Domain Scale Factor: {supply_result.scale_factor}")
    
    print("\nRecommendations:")
    for rec in supply_result.recommendations:
        print(f"  - {rec}")
    
    print("\n" + "=" * 60)
    print("Example Complete!")
    print("=" * 60)


if __name__ == "__main__":
    main()
