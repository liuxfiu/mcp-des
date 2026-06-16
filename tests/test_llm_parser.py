"""
Tests for LLM Parser Module

Tests LLM-based natural language parsing for MCP-DES.
Includes comparison tests between LLM and keyword-based parsing.
"""

import os
import sys
import time
import pytest
from typing import Dict, Any

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from mcp_des.llm_parser import LLMParser, LLMProvider, IntentResult, ParameterResult, AnalysisResult
    LLM_AVAILABLE = True
except ImportError:
    LLM_AVAILABLE = False

try:
    from mcp_des.dynamic_generator import (
        DynamicTemplateGenerator, 
        generate_template_from_description,
        configure_generator,
        get_parsing_statistics,
        clear_parsing_statistics,
        LLM_PARSER_AVAILABLE
    )
    GENERATOR_AVAILABLE = True
except ImportError:
    GENERATOR_AVAILABLE = False


# Test descriptions
TEST_CASES = {
    "coffee_shop": {
        "description": "A coffee shop with 2 baristas, customers arrive every 2-3 minutes, service takes 3-5 minutes, we want to simulate morning rush for 4 hours",
        "expected": {
            "model_type": "MMcQueue",
            "parameters": {
                "c": 2,  # 2 baristas
                "num_servers": 2
            },
            "distributions": {
                "inter_arrival": {"type": "uniform", "params": [2, 3]},
                "service_time": {"type": "uniform", "params": [3, 5]}
            },
            "time_units": {
                "inter_arrival": "minutes",
                "service_time": "minutes",
                "simulation_time": "minutes"  # 4 hours = 240 minutes
            }
        }
    },
    "emergency_department": {
        "description": "An emergency department where patients arrive by ambulance and walk-in, triage takes 5 minutes, high acuity goes straight to treatment, low acuity waits",
        "expected": {
            "model_type": "MMcQueue",  # or ForkJoin for parallel streams
            "should_identify": ["priority", "parallel", "triage"]
        }
    },
    "warehouse": {
        "description": "A warehouse with 3 receiving docks, items are stored in bins, orders are picked and shipped",
        "expected": {
            "model_type": "InventorySystem",
            "parameters": {
                "receiving_docks": 3
            },
            "should_identify": ["multiple stages", "receiving", "storage", "picking", "shipping"]
        }
    },
    "call_center": {
        "description": "A call center with 10 agents handling customer support calls, average call duration is 8 minutes, calls arrive at 5 per minute",
        "expected": {
            "model_type": "MMcQueue",
            "parameters": {
                "c": 10,
                "arrival_rate": 5,
                "service_rate": 0.125  # 1/8 per minute
            }
        }
    },
    "manufacturing_line": {
        "description": "A manufacturing line with 3 stations in series, each station takes 2 minutes to process, parts arrive every 1.5 minutes",
        "expected": {
            "model_type": "AssemblyStation",  # or multiple MMcQueues
            "parameters": {
                "num_stations": 3,
                "processing_time": 2,
                "inter_arrival": 1.5
            }
        }
    }
}


@pytest.mark.skipif(not LLM_AVAILABLE, reason="LLM parser not available")
class TestLLMParser:
    """Test LLM parser functionality."""
    
    @pytest.fixture
    def parser(self):
        """Create LLM parser instance."""
        # Skip if no API keys available
        if not any([
            os.getenv("ANTHROPIC_API_KEY"),
            os.getenv("OPENAI_API_KEY"),
            os.getenv("GEMINI_API_KEY")
        ]):
            pytest.skip("No LLM API keys available")
        
        return LLMParser(temperature=0.1, cache_size=50)
    
    def test_parse_intent_coffee_shop(self, parser):
        """Test intent parsing for coffee shop description."""
        desc = TEST_CASES["coffee_shop"]["description"]
        result = parser.parse_intent(desc)
        
        assert isinstance(result, IntentResult)
        assert result.model_type in ["MMcQueue", "ResourcePool"]
        assert 0.0 <= result.confidence <= 1.0
        assert len(result.reasoning) > 0
        
        print(f"\nIntent Result for coffee shop:")
        print(f"  Model: {result.model_type}")
        print(f"  Confidence: {result.confidence}")
        print(f"  Reasoning: {result.reasoning[:100]}...")
    
    def test_parse_intent_warehouse(self, parser):
        """Test intent parsing for warehouse description."""
        desc = TEST_CASES["warehouse"]["description"]
        result = parser.parse_intent(desc)
        
        assert isinstance(result, IntentResult)
        # Should identify as InventorySystem or AssemblyStation
        assert result.model_type in ["InventorySystem", "AssemblyStation", "Store", "MMcQueue"]
        
        print(f"\nIntent Result for warehouse:")
        print(f"  Model: {result.model_type}")
        print(f"  Confidence: {result.confidence}")
    
    def test_extract_parameters_coffee_shop(self, parser):
        """Test parameter extraction for coffee shop."""
        desc = TEST_CASES["coffee_shop"]["description"]
        result = parser.extract_parameters(desc, "MMcQueue")
        
        assert isinstance(result, ParameterResult)
        
        # Check for expected parameters
        if "c" in result.parameters or "num_servers" in result.parameters:
            servers = result.parameters.get("c") or result.parameters.get("num_servers")
            assert servers == 2
        
        # Check for distribution extraction
        if result.distributions:
            print(f"\nExtracted distributions:")
            for name, dist in result.distributions.items():
                print(f"  {name}: {dist}")
        
        print(f"\nExtracted parameters:")
        for name, value in result.parameters.items():
            print(f"  {name}: {value}")
    
    def test_analyze_description_full(self, parser):
        """Test full analysis of description."""
        desc = TEST_CASES["emergency_department"]["description"]
        result = parser.analyze_description(desc)
        
        assert isinstance(result, AnalysisResult)
        assert isinstance(result.intent, IntentResult)
        assert isinstance(result.parameters, ParameterResult)
        
        print(f"\nFull Analysis for emergency department:")
        print(f"  Model: {result.intent.model_type}")
        print(f"  Confidence: {result.intent.confidence}")
        print(f"  Missing info: {result.missing_info}")
        print(f"  Questions: {result.clarifying_questions}")
        print(f"  Suggested composition: {result.suggested_composition}")
    
    def test_caching(self, parser):
        """Test that caching works correctly."""
        desc = "A simple queue with 2 servers"
        
        # First call
        start = time.time()
        result1 = parser.parse_intent(desc)
        time1 = time.time() - start
        
        # Second call (should be cached)
        start = time.time()
        result2 = parser.parse_intent(desc)
        time2 = time.time() - start
        
        # Results should be identical
        assert result1.model_type == result2.model_type
        assert result1.confidence == result2.confidence
        
        # Second call should be faster (cached)
        # Note: This may not always pass due to network variability
        print(f"\nCache performance:")
        print(f"  First call: {time1:.3f}s")
        print(f"  Second call: {time2:.3f}s")
        
        cache_stats = parser.get_cache_stats()
        assert cache_stats["cache_size"] > 0
    
    def test_fallback_parsing(self, parser):
        """Test fallback to keyword parsing when LLM fails."""
        # Temporarily break the parser to force fallback
        original_client = parser.client
        parser.client = None
        
        try:
            desc = TEST_CASES["coffee_shop"]["description"]
            result = parser.parse_intent(desc)
            
            # Should still return a result via fallback
            assert isinstance(result, IntentResult)
            assert len(result.model_type) > 0
        finally:
            parser.client = original_client


@pytest.mark.skipif(not GENERATOR_AVAILABLE, reason="Dynamic generator not available")
class TestLLMIntegration:
    """Test LLM integration with dynamic generator."""
    
    @pytest.fixture
    def generator_with_llm(self):
        """Create generator with LLM enabled."""
        if not any([
            os.getenv("ANTHROPIC_API_KEY"),
            os.getenv("OPENAI_API_KEY"),
            os.getenv("GEMINI_API_KEY")
        ]):
            pytest.skip("No LLM API keys available")
        
        gen = DynamicTemplateGenerator(use_llm_parsing=True)
        return gen
    
    @pytest.fixture
    def generator_keyword_only(self):
        """Create generator with keyword parsing only."""
        gen = DynamicTemplateGenerator(use_llm_parsing=False)
        return gen
    
    def test_llm_vs_keyword_accuracy(self, generator_with_llm, generator_keyword_only):
        """Compare LLM vs keyword parsing accuracy."""
        desc = TEST_CASES["coffee_shop"]["description"]
        
        # LLM parsing
        llm_result = generator_with_llm.generate_template_from_description(desc)
        
        # Keyword parsing
        keyword_result = generator_keyword_only.generate_template_from_description(desc)
        
        print("\n--- LLM vs Keyword Comparison ---")
        print(f"LLM primitives: {llm_result.primitives_used}")
        print(f"Keyword primitives: {keyword_result.primitives_used}")
        
        # Both should produce valid templates
        assert len(llm_result.primitives_used) > 0
        assert len(keyword_result.primitives_used) > 0
    
    def test_parsing_statistics(self, generator_with_llm):
        """Test that parsing statistics are tracked."""
        # Clear stats on the specific generator instance
        generator_with_llm.clear_parsing_stats()
        
        desc = TEST_CASES["call_center"]["description"]
        generator_with_llm.generate_template_from_description(desc)
        
        stats = generator_with_llm.get_parsing_stats()
        print(f"\nParsing statistics: {stats}")
        
        assert stats["total_calls"] > 0
        assert "llm_calls" in stats
        assert "keyword_calls" in stats
        assert "avg_parsing_time_ms" in stats


@pytest.mark.skipif(not GENERATOR_AVAILABLE, reason="Dynamic generator not available")
class TestEndToEnd:
    """End-to-end tests with the convenience functions."""
    
    def test_coffee_shop_e2e(self):
        """End-to-end test for coffee shop scenario."""
        desc = TEST_CASES["coffee_shop"]["description"]
        
        # Test with LLM if available
        result = generate_template_from_description(desc, use_llm=True)
        
        print("\n=== Coffee Shop E2E Result ===")
        print(f"Success: {result['success']}")
        print(f"Primitives: {result['proposal']['primitives_used']}")
        print(f"Parameters: {list(result['proposal']['parameters'].keys())}")
        
        assert "proposal" in result
        assert "validation" in result
        assert "parsing_stats" in result
    
    def test_warehouse_e2e(self):
        """End-to-end test for warehouse scenario."""
        desc = TEST_CASES["warehouse"]["description"]
        
        result = generate_template_from_description(desc, use_llm=True)
        
        print("\n=== Warehouse E2E Result ===")
        print(f"Success: {result['success']}")
        print(f"Primitives: {result['proposal']['primitives_used']}")
        print(f"Model name: {result['proposal']['name']}")
        
        assert "proposal" in result
    
    def test_emergency_department_e2e(self):
        """End-to-end test for emergency department scenario."""
        desc = TEST_CASES["emergency_department"]["description"]
        
        result = generate_template_from_description(desc, use_llm=True)
        
        print("\n=== Emergency Department E2E Result ===")
        print(f"Success: {result['success']}")
        print(f"Primitives: {result['proposal']['primitives_used']}")
        
        assert "proposal" in result


class TestLatencyBenchmarks:
    """Benchmark tests for parsing latency."""
    
    @pytest.mark.skipif(not LLM_AVAILABLE, reason="LLM parser not available")
    def test_llm_latency(self):
        """Measure LLM parsing latency."""
        if not any([
            os.getenv("ANTHROPIC_API_KEY"),
            os.getenv("OPENAI_API_KEY"),
            os.getenv("GEMINI_API_KEY")
        ]):
            pytest.skip("No LLM API keys available")
        
        parser = LLMParser()
        desc = TEST_CASES["coffee_shop"]["description"]
        
        latencies = []
        for _ in range(3):  # Small sample due to API costs
            start = time.time()
            result = parser.parse_intent(desc)
            elapsed = (time.time() - start) * 1000  # Convert to ms
            latencies.append(elapsed)
        
        avg_latency = sum(latencies) / len(latencies)
        print(f"\n=== LLM Latency Benchmark ===")
        print(f"Average latency: {avg_latency:.0f}ms")
        print(f"Min: {min(latencies):.0f}ms, Max: {max(latencies):.0f}ms")
        
        # LLM calls should typically be under 5 seconds
        assert avg_latency < 5000, f"LLM latency too high: {avg_latency:.0f}ms"
    
    @pytest.mark.skipif(not GENERATOR_AVAILABLE, reason="Dynamic generator not available")
    def test_keyword_latency(self):
        """Measure keyword parsing latency (should be much faster)."""
        gen = DynamicTemplateGenerator(use_llm_parsing=False)
        desc = TEST_CASES["coffee_shop"]["description"]
        
        latencies = []
        for _ in range(100):  # Can run many more iterations
            start = time.time()
            result = gen.generate_template_from_description(desc)
            elapsed = (time.time() - start) * 1000
            latencies.append(elapsed)
        
        avg_latency = sum(latencies) / len(latencies)
        print(f"\n=== Keyword Latency Benchmark ===")
        print(f"Average latency: {avg_latency:.2f}ms")
        print(f"Min: {min(latencies):.2f}ms, Max: {max(latencies):.2f}ms")
        
        # Keyword parsing should be under 10ms
        assert avg_latency < 10, f"Keyword latency too high: {avg_latency:.2f}ms"


if __name__ == "__main__":
    # Run tests directly
    print("Running LLM Parser Tests...")
    
    # Check environment
    has_api_key = any([
        os.getenv("ANTHROPIC_API_KEY"),
        os.getenv("OPENAI_API_KEY"),
        os.getenv("GEMINI_API_KEY")
    ])
    
    if not has_api_key:
        print("WARNING: No LLM API keys found. LLM tests will be skipped.")
        print("Set ANTHROPIC_API_KEY, OPENAI_API_KEY, or GEMINI_API_KEY to run LLM tests.")
    
    # Run pytest
    pytest.main([__file__, "-v", "--tb=short"])