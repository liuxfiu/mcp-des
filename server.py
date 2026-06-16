#!/usr/bin/env python3
"""
Simulus MCP Server - Model Context Protocol server for discrete-event simulation
"""

import json
import sys
import uuid
import traceback
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime

# MCP SDK imports
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource,
    LoggingLevel
)

# Simulus imports
import simulus
from simulus import simulator

# Import model library
from models.llm_inference_cluster import LLMInferenceCluster
from models.agent_pipeline import AgentPipeline
from models.supply_chain import SupplyChainResilience
from models.call_center import CallCenterQueue


@dataclass
class SimulationTrace:
    """Stores trace data from a simulation run for RAG queries"""
    simulation_id: str
    model_type: str
    parameters: Dict[str, Any]
    events: List[Dict[str, Any]] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


class TraceCollector:
    """Collects and manages simulation traces for RAG functionality"""
    
    def __init__(self):
        self.traces: Dict[str, SimulationTrace] = {}
        
    def create_trace(self, simulation_id: str, model_type: str, parameters: Dict[str, Any]) -> SimulationTrace:
        trace = SimulationTrace(
            simulation_id=simulation_id,
            model_type=model_type,
            parameters=parameters
        )
        self.traces[simulation_id] = trace
        return trace
    
    def log_event(self, simulation_id: str, event_type: str, time: float, data: Dict[str, Any]):
        if simulation_id in self.traces:
            self.traces[simulation_id].events.append({
                "type": event_type,
                "time": time,
                "data": data
            })
    
    def set_metrics(self, simulation_id: str, metrics: Dict[str, Any]):
        if simulation_id in self.traces:
            self.traces[simulation_id].metrics = metrics
    
    def query(self, simulation_id: str, query: str) -> Dict[str, Any]:
        """Simple RAG query over simulation traces"""
        if simulation_id not in self.traces:
            return {"error": f"Simulation {simulation_id} not found"}
        
        trace = self.traces[simulation_id]
        query_lower = query.lower()
        
        # Simple keyword-based search
        results = []
        
        # Search in events
        for event in trace.events:
            event_text = json.dumps(event).lower()
            if any(kw in event_text for kw in query_lower.split()):
                results.append({"source": "event", "data": event})
        
        # Search in metrics
        metrics_text = json.dumps(trace.metrics).lower()
        if any(kw in metrics_text for kw in query_lower.split()):
            results.append({"source": "metrics", "data": trace.metrics})
        
        # Search in parameters
        params_text = json.dumps(trace.parameters).lower()
        if any(kw in params_text for kw in query_lower.split()):
            results.append({"source": "parameters", "data": trace.parameters})
        
        return {
            "simulation_id": simulation_id,
            "model_type": trace.model_type,
            "query": query,
            "results_count": len(results),
            "results": results[:20]  # Limit results
        }


# Global trace collector
trace_collector = TraceCollector()


class SimulationRunner:
    """Runs simulations and collects results"""
    
    MODEL_REGISTRY = {
        "llm_inference_cluster": LLMInferenceCluster,
        "agent_pipeline": AgentPipeline,
        "supply_chain": SupplyChainResilience,
        "call_center": CallCenterQueue
    }
    
    @classmethod
    def run_simulation(cls, model_type: str, parameters: Dict[str, Any], 
                       explore: bool = False) -> Dict[str, Any]:
        """Run a simulation and return metrics"""
        
        simulation_id = str(uuid.uuid4())[:8]
        
        if model_type not in cls.MODEL_REGISTRY:
            return {
                "error": f"Unknown model type: {model_type}",
                "available_types": list(cls.MODEL_REGISTRY.keys())
            }
        
        # Create trace
        trace = trace_collector.create_trace(simulation_id, model_type, parameters)
        
        try:
            # Get model class and instantiate
            model_class = cls.MODEL_REGISTRY[model_type]
            model = model_class(parameters, trace_collector, simulation_id)
            
            # Run simulation
            results = model.run()
            
            # Store metrics in trace
            trace_collector.set_metrics(simulation_id, results.get("metrics", {}))
            
            return {
                "simulation_id": simulation_id,
                "model_type": model_type,
                "success": True,
                "results": results
            }
            
        except Exception as e:
            traceback.print_exc()
            return {
                "simulation_id": simulation_id,
                "model_type": model_type,
                "success": False,
                "error": str(e),
                "traceback": traceback.format_exc()
            }
    
    @classmethod
    def get_model_templates(cls) -> Dict[str, Any]:
        """Get available model templates with descriptions"""
        templates = {}
        for name, model_class in cls.MODEL_REGISTRY.items():
            templates[name] = {
                "name": name,
                "description": model_class.DESCRIPTION,
                "parameters": model_class.PARAMETERS,
                "example": model_class.EXAMPLE
            }
        return templates
    
    @classmethod
    def compare_scenarios(cls, scenarios: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Run multiple scenarios and compare results"""
        results = []
        
        for i, scenario in enumerate(scenarios):
            model_type = scenario.get("model_type")
            parameters = scenario.get("parameters", {})
            scenario_name = scenario.get("name", f"scenario_{i}")
            
            result = cls.run_simulation(model_type, parameters)
            result["scenario_name"] = scenario_name
            results.append(result)
        
        # Compute comparison metrics
        comparison = {
            "scenarios_run": len(results),
            "successful": sum(1 for r in results if r.get("success")),
            "results": results
        }
        
        # Extract key metrics for comparison if all successful
        if comparison["successful"] == len(results):
            comparison["metrics_comparison"] = cls._extract_comparison_metrics(results)
        
        return comparison
    
    @classmethod
    def _extract_comparison_metrics(cls, results: List[Dict[str, Any]]) -> Dict[str, List]:
        """Extract comparable metrics from scenario results"""
        comparison = {}
        
        for result in results:
            scenario_name = result.get("scenario_name", "unknown")
            metrics = result.get("results", {}).get("metrics", {})
            
            for metric_name, value in metrics.items():
                if isinstance(value, (int, float)):
                    if metric_name not in comparison:
                        comparison[metric_name] = []
                    comparison[metric_name].append({
                        "scenario": scenario_name,
                        "value": value
                    })
        
        return comparison


# Create MCP server
app = Server("simulus-mcp-server")


@app.list_tools()
async def list_tools() -> List[Tool]:
    """List available tools"""
    return [
        Tool(
            name="run_simulation",
            description="Run a discrete-event simulation and return performance metrics",
            inputSchema={
                "type": "object",
                "properties": {
                    "model_type": {
                        "type": "string",
                        "description": "Type of simulation model to run",
                        "enum": ["llm_inference_cluster", "agent_pipeline", "supply_chain", "call_center"]
                    },
                    "parameters": {
                        "type": "object",
                        "description": "Model-specific parameters"
                    },
                    "explore": {
                        "type": "boolean",
                        "description": "If true, perform parameter exploration sweep",
                        "default": False
                    }
                },
                "required": ["model_type", "parameters"]
            }
        ),
        Tool(
            name="query_trace",
            description="Query simulation trace data using RAG (Retrieval-Augmented Generation)",
            inputSchema={
                "type": "object",
                "properties": {
                    "simulation_id": {
                        "type": "string",
                        "description": "ID of the simulation to query"
                    },
                    "query": {
                        "type": "string",
                        "description": "Natural language query about the simulation"
                    }
                },
                "required": ["simulation_id", "query"]
            }
        ),
        Tool(
            name="get_model_templates",
            description="Get available simulation model templates with descriptions and parameters",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
        Tool(
            name="compare_scenarios",
            description="Run multiple simulation scenarios and compare their results",
            inputSchema={
                "type": "object",
                "properties": {
                    "scenarios": {
                        "type": "array",
                        "description": "List of scenarios to compare",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "model_type": {"type": "string"},
                                "parameters": {"type": "object"}
                            },
                            "required": ["model_type", "parameters"]
                        }
                    }
                },
                "required": ["scenarios"]
            }
        )
    ]


@app.call_tool()
async def call_tool(name: str, arguments: Any) -> List[TextContent]:
    """Handle tool calls"""
    
    if name == "run_simulation":
        model_type = arguments.get("model_type")
        parameters = arguments.get("parameters", {})
        explore = arguments.get("explore", False)
        
        result = SimulationRunner.run_simulation(model_type, parameters, explore)
        return [TextContent(type="text", text=json.dumps(result, indent=2))]
    
    elif name == "query_trace":
        simulation_id = arguments.get("simulation_id")
        query = arguments.get("query")
        
        result = trace_collector.query(simulation_id, query)
        return [TextContent(type="text", text=json.dumps(result, indent=2))]
    
    elif name == "get_model_templates":
        templates = SimulationRunner.get_model_templates()
        return [TextContent(type="text", text=json.dumps(templates, indent=2))]
    
    elif name == "compare_scenarios":
        scenarios = arguments.get("scenarios", [])
        result = SimulationRunner.compare_scenarios(scenarios)
        return [TextContent(type="text", text=json.dumps(result, indent=2))]
    
    else:
        return [TextContent(type="text", text=json.dumps({"error": f"Unknown tool: {name}"}))]


async def main():
    """Main entry point"""
    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            app.create_initialization_options()
        )


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
