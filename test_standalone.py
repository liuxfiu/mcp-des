#!/usr/bin/env python3
"""
Standalone test for MCP-DES server tools
Tests the core functionality without MCP protocol overhead
"""

import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcp_des_server import generate_model, run_simulation, explain_results, list_examples


def test_list_examples():
    """Test listing example templates"""
    print("\n" + "=" * 60)
    print("TEST: list_examples()")
    print("=" * 60)
    
    result = json.loads(list_examples())
    assert result["success"], f"Failed: {result.get('error')}"
    assert result["count"] == 4, f"Expected 4 examples, got {result['count']}"
    
    print(f"✓ Found {result['count']} examples:")
    for key, ex in result["examples"].items():
        print(f"  - {ex['name']}")
    

def test_generate_coffee_shop():
    """Test generating a coffee shop model"""
    print("\n" + "=" * 60)
    print("TEST: generate_model() - Coffee Shop")
    print("=" * 60)
    
    description = "A coffee shop with 3 baristas"
    result = json.loads(generate_model(description))
    
    assert result["success"], f"Failed: {result.get('error')}"
    assert result["model_type"] == "coffee_shop"
    assert "num_baristas" in result["parameters_used"]
    assert result["parameters_used"]["num_baristas"] == 3
    
    print(f"✓ Generated {result['model_name']}")
    print(f"  Parameters: {result['parameters_used']}")
    print(f"  Code length: {len(result['code'])} characters")
    
    return result["code"]


def test_generate_mm1():
    """Test generating an M/M/1 queue model"""
    print("\n" + "=" * 60)
    print("TEST: generate_model() - M/M/1 Queue")
    print("=" * 60)
    
    description = "A queue with arrival rate 0.8 and service rate 1.2"
    result = json.loads(generate_model(description))
    
    assert result["success"], f"Failed: {result.get('error')}"
    assert result["model_type"] == "mm1_queue"
    
    print(f"✓ Generated {result['model_name']}")
    print(f"  Parameters: {result['parameters_used']}")
    
    return result["code"]


def test_run_simulation(code):
    """Test running a simulation"""
    print("\n" + "=" * 60)
    print("TEST: run_simulation()")
    print("=" * 60)
    
    result = json.loads(run_simulation(code))
    
    assert result["success"], f"Failed: {result.get('error')}"
    assert "metrics" in result
    assert "simulation_id" in result
    
    metrics = result["metrics"]
    print(f"✓ Simulation completed (ID: {result['simulation_id']})")
    print(f"  Metrics: {json.dumps(metrics, indent=2)}")
    
    return metrics


def test_explain_results(metrics):
    """Test explaining results"""
    print("\n" + "=" * 60)
    print("TEST: explain_results()")
    print("=" * 60)
    
    result = json.loads(explain_results(metrics, "What are the key insights?"))
    
    assert result["success"], f"Failed: {result.get('error')}"
    assert "explanation" in result
    
    print(f"✓ Explanation generated:")
    print(f"{result['explanation']}")


def test_bank_teller():
    """Test bank teller model generation and execution"""
    print("\n" + "=" * 60)
    print("TEST: Bank Teller Model (Full Flow)")
    print("=" * 60)
    
    description = "A bank with 4 tellers serving 20 customers per hour"
    result = json.loads(generate_model(description))
    
    assert result["success"]
    assert result["model_type"] == "bank_teller"
    
    print(f"✓ Generated {result['model_name']}")
    
    # Run simulation
    sim_result = json.loads(run_simulation(result["code"]))
    assert sim_result["success"]
    
    metrics = sim_result["metrics"]
    print(f"✓ Simulation completed")
    print(f"  Customers served: {metrics.get('customers_served', 'N/A')}")
    print(f"  Avg wait time: {metrics.get('avg_wait_time', 'N/A'):.2f}")
    print(f"  Teller utilization: {metrics.get('teller_utilization', 'N/A'):.2%}")
    
    # Check transaction breakdown
    if "by_transaction_type" in metrics:
        print(f"  Transaction breakdown:")
        for ttype, data in metrics["by_transaction_type"].items():
            print(f"    {ttype}: {data.get('count', 0)}")


def main():
    """Run all tests"""
    print("=" * 60)
    print("MCP-DES Server Standalone Tests")
    print("=" * 60)
    
    try:
        # Test 1: List examples
        test_list_examples()
        
        # Test 2: Generate coffee shop model
        coffee_code = test_generate_coffee_shop()
        
        # Test 3: Run coffee shop simulation
        coffee_metrics = test_run_simulation(coffee_code)
        
        # Test 4: Explain coffee shop results
        test_explain_results(coffee_metrics)
        
        # Test 5: Generate and run M/M/1 queue
        mm1_code = test_generate_mm1()
        mm1_metrics = test_run_simulation(mm1_code)
        test_explain_results(mm1_metrics)
        
        # Test 6: Bank teller full flow
        test_bank_teller()
        
        print("\n" + "=" * 60)
        print("ALL TESTS PASSED ✓")
        print("=" * 60)
        
    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        return 1
    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
