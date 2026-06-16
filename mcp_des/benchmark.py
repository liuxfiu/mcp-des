"""
MCP-DES Evaluation Benchmark

Systematic testing of natural language to simulation generation.
"""

import json
import time
from dataclasses import dataclass, asdict
from typing import List, Dict, Any, Optional


@dataclass
class TestCase:
    """A single test case for evaluation."""
    id: str
    description: str
    expected_model: str
    expected_params: Dict[str, Any]
    category: str
    difficulty: str  # easy, medium, hard
    notes: str = ""


@dataclass
class TestResult:
    """Result of running a test case."""
    test_id: str
    success: bool
    detected_model: str
    detected_params: Dict[str, Any]
    model_correct: bool
    params_correct: Dict[str, bool]
    errors: List[str]
    latency_ms: float


class MCPBenchmark:
    """Benchmark suite for MCP-DES."""
    
    def __init__(self):
        self.test_cases = self._load_test_cases()
        self.results = []
    
    def _load_test_cases(self) -> List[TestCase]:
        """Load the benchmark test cases."""
        return [
            # === GGcQueue Tests (replaces MMcQueue) ===
            TestCase(
                id="ggc-001",
                description="A coffee shop with 2 baristas serving 10 customers per hour, taking 5 minutes each",
                expected_model="GGcQueue",
                expected_params={
                    "num_servers": 2,
                    "arrival_rate": 0.167,  # 10/60
                    "service_rate": 0.2     # 1/5
                },
                category="GGcQueue",
                difficulty="easy",
                notes="Basic queue with explicit rates (M/M/c)"
            ),
            TestCase(
                id="ggc-002",
                description="A call center with 5 agents handling 50 calls per hour, 6 minute average handle time",
                expected_model="GGcQueue",
                expected_params={
                    "num_servers": 5,
                    "arrival_rate": 0.833,  # 50/60
                    "service_rate": 0.167   # 1/6
                },
                category="GGcQueue",
                difficulty="easy",
                notes="Call center scenario (M/M/c)"
            ),
            TestCase(
                id="ggc-003",
                description="An airport security checkpoint with 4 lanes processing 120 passengers per hour, 2 minutes per passenger",
                expected_model="GGcQueue",
                expected_params={
                    "num_servers": 4,
                    "arrival_rate": 2.0,    # 120/60
                    "service_rate": 0.5     # 1/2
                },
                category="GGcQueue",
                difficulty="easy",
                notes="High throughput scenario (M/M/c)"
            ),
            TestCase(
                id="ggc-004",
                description="A factory with deterministic 5-minute processing time per part",
                expected_model="GGcQueue",
                expected_params={
                    "num_servers": 1,
                    "service_dist": {"type": "deterministic", "value": 5}
                },
                category="GGcQueue",
                difficulty="medium",
                notes="G/D/c with deterministic service"
            ),
            TestCase(
                id="ggc-005",
                description="A service desk with uniform service times between 3 and 7 minutes",
                expected_model="GGcQueue",
                expected_params={
                    "num_servers": 1,
                    "service_dist": {"type": "uniform", "low": 3, "high": 7}
                },
                category="GGcQueue",
                difficulty="medium",
                notes="G/U/c with uniform service distribution"
            ),
            
            # === InventorySystem Tests ===
            TestCase(
                id="inv-001",
                description="A warehouse with initial stock of 1000, reorder point at 200, order up to 1200, 5 day lead time",
                expected_model="InventorySystem",
                expected_params={
                    "initial_stock": 1000,
                    "reorder_point": 200,
                    "reorder_quantity": 1200,
                    "lead_time": 5
                },
                category="InventorySystem",
                difficulty="easy",
                notes="Basic inventory with all parameters"
            ),
            TestCase(
                id="inv-002",
                description="A pharmacy with 500 units initial inventory, reorder at 100, target 600, 3 day delivery",
                expected_model="InventorySystem",
                expected_params={
                    "initial_stock": 500,
                    "reorder_point": 100,
                    "reorder_quantity": 600,
                    "lead_time": 3
                },
                category="InventorySystem",
                difficulty="easy",
                notes="Pharmacy scenario with synonyms"
            ),
            
            # === AssemblyStation Tests ===
            TestCase(
                id="asm-001",
                description="A manufacturing line assembling 4 components into a product, taking 15 minutes per assembly",
                expected_model="AssemblyStation",
                expected_params={
                    "num_inputs": 4,
                    "processing_time": 15
                },
                category="AssemblyStation",
                difficulty="easy",
                notes="Basic assembly line"
            ),
            TestCase(
                id="asm-002",
                description="An electronics factory combining 6 parts into a circuit board, 10 minute assembly time",
                expected_model="AssemblyStation",
                expected_params={
                    "num_inputs": 6,
                    "processing_time": 10
                },
                category="AssemblyStation",
                difficulty="easy",
                notes="Electronics manufacturing"
            ),
            
            # === Multi-Stage Tests ===
            TestCase(
                id="multi-001",
                description="A hospital with triage (2 nurses, 5 min) then treatment (3 doctors, 20 min), 15 patients per hour",
                expected_model="GGcQueue",  # First stage model
                expected_params={
                    "triage_num_servers": 2,
                    "triage_service_rate": 0.2,
                    "treatment_num_servers": 3,
                    "treatment_service_rate": 0.05
                },
                category="MultiStage",
                difficulty="medium",
                notes="Two-stage healthcare pipeline"
            ),
            TestCase(
                id="multi-002",
                description="An airport with check-in (5 counters) then security (3 lanes) then boarding (2 gates), passengers arrive every 2 minutes",
                expected_model="GGcQueue",
                expected_params={
                    "check_in_num_servers": 5,
                    "security_num_servers": 3,
                    "boarding_num_servers": 2
                },
                category="MultiStage",
                difficulty="medium",
                notes="Three-stage airport pipeline"
            ),
            
            # === Edge Cases ===
            TestCase(
                id="edge-001",
                description="A coffee shop",
                expected_model="GGcQueue",
                expected_params={},
                category="EdgeCase",
                difficulty="hard",
                notes="Minimal description - should use defaults"
            ),
            TestCase(
                id="edge-002",
                description="A system with 10 per hour arrival rate and 5 minute service time",
                expected_model="GGcQueue",
                expected_params={
                    "arrival_rate": 0.167,
                    "service_rate": 0.2
                },
                category="EdgeCase",
                difficulty="medium",
                notes="No explicit server count - should default to 1"
            ),
            
            # === Complex Scenarios ===
            TestCase(
                id="complex-001",
                description="A restaurant with order taking, food preparation (2 chefs), and delivery to tables, 30 customers per hour",
                expected_model="GGcQueue",
                expected_params={
                    "order_taking_num_servers": 1,  # Implicit
                    "food_preparation_num_servers": 2,
                    "delivery_to_tables_num_servers": 1  # Implicit
                },
                category="Complex",
                difficulty="hard",
                notes="Three-stage with implicit stages"
            ),
        ]
    
    def run_benchmark(self, mcp_tools, output_file: str = "benchmark_results.json"):
        """
        Run the full benchmark suite.
        
        Args:
            mcp_tools: An instance of MCPTools or similar with create_template method
            output_file: Where to save results
        """
        print("=" * 80)
        print("MCP-DES BENCHMARK")
        print("=" * 80)
        print(f"Total test cases: {len(self.test_cases)}")
        print()
        
        results = []
        
        for test in self.test_cases:
            print(f"Running {test.id}: {test.description[:60]}...")
            
            start = time.time()
            result = self._run_single_test(test, mcp_tools)
            latency = (time.time() - start) * 1000
            
            result.latency_ms = latency
            results.append(result)
            
            status = "✓ PASS" if result.success else "✗ FAIL"
            print(f"  {status} (model: {result.model_correct}, params: {sum(result.params_correct.values())}/{len(result.params_correct)}, {latency:.0f}ms)")
        
        self.results = results
        self._print_summary()
        self._save_results(output_file)
        
        return results
    
    def _run_single_test(self, test: TestCase, mcp_tools) -> TestResult:
        """Run a single test case."""
        errors = []
        detected_params = {}
        
        try:
            # Call the MCP tool
            result_json = mcp_tools.create_template(test.description)
            result = json.loads(result_json)
            
            if not result.get("success"):
                errors.append(f"Template creation failed: {result.get('error', 'Unknown')}")
                return TestResult(
                    test_id=test.id,
                    success=False,
                    detected_model="",
                    detected_params={},
                    model_correct=False,
                    params_correct={},
                    errors=errors,
                    latency_ms=0
                )
            
            # Extract detected model
            proposal = result.get("proposal", {})
            primitives = proposal.get("primitives_used", [])
            detected_model = primitives[0] if primitives else ""
            
            # Check model correctness
            model_correct = detected_model == test.expected_model
            
            # Extract detected parameters
            params_schema = proposal.get("parameters", {})
            for param_name, param_def in params_schema.items():
                if "default" in param_def:
                    detected_params[param_name] = param_def["default"]
            
            # Check parameter correctness
            params_correct = {}
            for expected_name, expected_value in test.expected_params.items():
                # Find matching parameter
                found = False
                for detected_name, detected_value in detected_params.items():
                    if expected_name in detected_name:
                        # Allow small floating point differences
                        if isinstance(expected_value, float):
                            is_correct = abs(detected_value - expected_value) < 0.01
                        else:
                            is_correct = detected_value == expected_value
                        params_correct[expected_name] = is_correct
                        found = True
                        break
                
                if not found:
                    params_correct[expected_name] = False
                    errors.append(f"Missing parameter: {expected_name}")
            
            # Overall success
            success = model_correct and all(params_correct.values())
            
            return TestResult(
                test_id=test.id,
                success=success,
                detected_model=detected_model,
                detected_params=detected_params,
                model_correct=model_correct,
                params_correct=params_correct,
                errors=errors,
                latency_ms=0
            )
            
        except Exception as e:
            errors.append(f"Exception: {str(e)}")
            return TestResult(
                test_id=test.id,
                success=False,
                detected_model="",
                detected_params={},
                model_correct=False,
                params_correct={},
                errors=errors,
                latency_ms=0
            )
    
    def _print_summary(self):
        """Print benchmark summary."""
        print()
        print("=" * 80)
        print("BENCHMARK SUMMARY")
        print("=" * 80)
        
        total = len(self.results)
        passed = sum(1 for r in self.results if r.success)
        model_correct = sum(1 for r in self.results if r.model_correct)
        
        print(f"Total tests: {total}")
        print(f"Passed: {passed} ({passed/total*100:.1f}%)")
        print(f"Model correct: {model_correct} ({model_correct/total*100:.1f}%)")
        
        # By category
        print("\nBy Category:")
        categories = {}
        for test, result in zip(self.test_cases, self.results):
            cat = test.category
            if cat not in categories:
                categories[cat] = {"total": 0, "passed": 0}
            categories[cat]["total"] += 1
            if result.success:
                categories[cat]["passed"] += 1
        
        for cat, stats in sorted(categories.items()):
            print(f"  {cat}: {stats['passed']}/{stats['total']} ({stats['passed']/stats['total']*100:.1f}%)")
        
        # By difficulty
        print("\nBy Difficulty:")
        difficulties = {}
        for test, result in zip(self.test_cases, self.results):
            diff = test.difficulty
            if diff not in difficulties:
                difficulties[diff] = {"total": 0, "passed": 0}
            difficulties[diff]["total"] += 1
            if result.success:
                difficulties[diff]["passed"] += 1
        
        for diff, stats in sorted(difficulties.items()):
            print(f"  {diff}: {stats['passed']}/{stats['total']} ({stats['passed']/stats['total']*100:.1f}%)")
        
        # Average latency
        avg_latency = sum(r.latency_ms for r in self.results) / len(self.results)
        print(f"\nAverage latency: {avg_latency:.0f}ms")
    
    def _save_results(self, output_file: str):
        """Save results to JSON file."""
        data = {
            "summary": {
                "total": len(self.results),
                "passed": sum(1 for r in self.results if r.success),
                "model_correct": sum(1 for r in self.results if r.model_correct),
            },
            "results": [
                {
                    "test_id": r.test_id,
                    "success": r.success,
                    "model_correct": r.model_correct,
                    "params_correct": r.params_correct,
                    "errors": r.errors,
                    "latency_ms": r.latency_ms
                }
                for r in self.results
            ]
        }
        
        with open(output_file, 'w') as f:
            json.dump(data, f, indent=2)
        
        print(f"\nResults saved to: {output_file}")


# Simple command-line runner
if __name__ == "__main__":
    from mcp_des.mcp_tools import get_mcp_tools
    
    tools = get_mcp_tools()
    benchmark = MCPBenchmark()
    benchmark.run_benchmark(tools)
