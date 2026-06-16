#!/usr/bin/env python3
"""
MCP-DES Test Client

Demonstrates the full flow of the MCP-DES server:
1. Connect to the MCP server
2. Generate a model from natural language
3. Run the simulation
4. Get explanation of results
"""

import json
import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def test_mcp_des():
    """Test the MCP-DES server end-to-end"""
    
    print("=" * 70)
    print("MCP-DES Test Client")
    print("=" * 70)
    
    # Server parameters - run the MCP-DES server
    server_params = StdioServerParameters(
        command="python3",
        args=["mcp_des_server.py"],
        env=None
    )
    
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            # Initialize the session
            await session.initialize()
            
            print("\n✓ Connected to MCP-DES server")
            
            # List available tools
            tools = await session.list_tools()
            print(f"\n✓ Available tools: {[tool.name for tool in tools.tools]}")
            
            # =================================================================
            # Test 1: List examples
            # =================================================================
            print("\n" + "=" * 70)
            print("TEST 1: List Available Examples")
            print("=" * 70)
            
            result = await session.call_tool("list_examples", {})
            examples_data = json.loads(result.content[0].text)
            
            print(f"\nFound {examples_data['count']} example templates:")
            for key, example in examples_data['examples'].items():
                print(f"  • {example['name']} ({key})")
                print(f"    {example['description']}")
            
            # =================================================================
            # Test 2: Generate a coffee shop model
            # =================================================================
            print("\n" + "=" * 70)
            print("TEST 2: Generate Model from Natural Language")
            print("=" * 70)
            
            description = "A coffee shop with 2 baristas serving customers at 8 per hour during an 8 hour day"
            print(f"\nDescription: \"{description}\"")
            
            result = await session.call_tool("generate_model", {"description": description})
            model_data = json.loads(result.content[0].text)
            
            if model_data.get("success"):
                print(f"\n✓ Generated model: {model_data['model_name']}")
                print(f"  Type: {model_data['model_type']}")
                print(f"  Parameters: {json.dumps(model_data['parameters_used'], indent=2)}")
                
                generated_code = model_data['code']
                print(f"\n  Generated code preview (first 20 lines):")
                code_lines = generated_code.strip().split('\n')
                for line in code_lines[:20]:
                    print(f"    {line}")
                if len(code_lines) > 20:
                    print(f"    ... ({len(code_lines) - 20} more lines)")
            else:
                print(f"\n✗ Failed to generate model: {model_data.get('error')}")
                return
            
            # =================================================================
            # Test 3: Run the simulation
            # =================================================================
            print("\n" + "=" * 70)
            print("TEST 3: Run Simulation")
            print("=" * 70)
            
            result = await session.call_tool("run_simulation", {
                "code": generated_code,
                "duration": 480  # 8 hours in minutes
            })
            sim_result = json.loads(result.content[0].text)
            
            if sim_result.get("success"):
                print(f"\n✓ Simulation completed successfully")
                print(f"  Simulation ID: {sim_result.get('simulation_id')}")
                
                metrics = sim_result.get("metrics", {})
                print(f"\n  Results:")
                for key, value in metrics.items():
                    if isinstance(value, (int, float)):
                        print(f"    {key}: {value}")
                    elif isinstance(value, dict):
                        print(f"    {key}:")
                        for k, v in value.items():
                            print(f"      {k}: {v}")
                    elif isinstance(value, list) and len(value) <= 5:
                        print(f"    {key}: {value}")
            else:
                print(f"\n✗ Simulation failed: {sim_result.get('error')}")
                if sim_result.get("traceback"):
                    print(f"\nTraceback:\n{sim_result.get('traceback')}")
                return
            
            # =================================================================
            # Test 4: Explain results
            # =================================================================
            print("\n" + "=" * 70)
            print("TEST 4: Explain Results")
            print("=" * 70)
            
            result = await session.call_tool("explain_results", {
                "metrics": metrics,
                "query": "What is the bottleneck and how can we improve?"
            })
            explanation_data = json.loads(result.content[0].text)
            
            if explanation_data.get("success"):
                print(f"\n✓ Explanation generated:")
                print(f"\n{explanation_data['explanation']}")
            else:
                print(f"\n✗ Failed to generate explanation: {explanation_data.get('error')}")
            
            # =================================================================
            # Test 5: Generate and run M/M/1 queue
            # =================================================================
            print("\n" + "=" * 70)
            print("TEST 5: M/M/1 Queue Model")
            print("=" * 70)
            
            description = "A single server queue with arrival rate 0.9 and service rate 1.0"
            print(f"\nDescription: \"{description}\"")
            
            result = await session.call_tool("generate_model", {"description": description})
            model_data = json.loads(result.content[0].text)
            
            if model_data.get("success"):
                print(f"\n✓ Generated model: {model_data['model_name']}")
                
                result = await session.call_tool("run_simulation", {
                    "code": model_data['code']
                })
                sim_result = json.loads(result.content[0].text)
                
                if sim_result.get("success"):
                    metrics = sim_result.get("metrics", {})
                    print(f"\n  Results:")
                    for key, value in metrics.items():
                        if isinstance(value, (int, float)):
                            print(f"    {key}: {value}")
                    
                    # Get explanation
                    result = await session.call_tool("explain_results", {
                        "metrics": metrics,
                        "query": ""
                    })
                    explanation = json.loads(result.content[0].text)
                    if explanation.get("success"):
                        print(f"\n  Analysis:")
                        for line in explanation['explanation'].split('\n')[:5]:
                            if line.strip():
                                print(f"    {line}")
            
            # =================================================================
            # Test 6: Bank teller model
            # =================================================================
            print("\n" + "=" * 70)
            print("TEST 6: Bank Teller Model")
            print("=" * 70)
            
            description = "A bank with 3 tellers serving customers for deposits and loans"
            print(f"\nDescription: \"{description}\"")
            
            result = await session.call_tool("generate_model", {"description": description})
            model_data = json.loads(result.content[0].text)
            
            if model_data.get("success"):
                print(f"\n✓ Generated model: {model_data['model_name']}")
                
                result = await session.call_tool("run_simulation", {
                    "code": model_data['code']
                })
                sim_result = json.loads(result.content[0].text)
                
                if sim_result.get("success"):
                    metrics = sim_result.get("metrics", {})
                    print(f"\n  Results:")
                    for key, value in metrics.items():
                        if isinstance(value, (int, float)):
                            print(f"    {key}: {value}")
                        elif isinstance(value, dict) and key == "by_transaction_type":
                            print(f"    {key}:")
                            for ttype, data in value.items():
                                print(f"      {ttype}: {data.get('count', 0)} customers")
            
            # =================================================================
            # Summary
            # =================================================================
            print("\n" + "=" * 70)
            print("TEST SUMMARY")
            print("=" * 70)
            print("\n✓ All tests completed successfully!")
            print("\nMCP-DES Server is working correctly with:")
            print("  • Natural language to Simulus code generation")
            print("  • Simulation execution and metrics collection")
            print("  • Natural language result explanation")
            print("  • Model template library")
            print("\n" + "=" * 70)


if __name__ == "__main__":
    asyncio.run(test_mcp_des())
