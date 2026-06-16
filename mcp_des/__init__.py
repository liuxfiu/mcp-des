"""
MCP-DES: Model Context Protocol for Discrete-Event Simulation

This module provides:
- Dynamic template generation from natural language
- LLM-based natural language parsing for intent recognition and parameter extraction
- Multi-template composition
- Integration with Simulus DES framework
"""

from .dynamic_generator import (
    DynamicTemplateGenerator,
    generate_template_from_description,
    get_template_registry,
    get_template,
    configure_generator,
    get_parsing_statistics,
    clear_parsing_statistics,
    clear_llm_cache,
    ValidationLevel,
    AVAILABLE_PRIMITIVES,
    TemplateProposal,
    ValidationResult,
    LLM_PARSER_AVAILABLE
)

# Optional LLM parser imports
try:
    from .llm_parser import (
        LLMParser,
        LLMProvider,
        IntentResult,
        ParameterResult,
        AnalysisResult,
        parse_intent,
        extract_parameters,
        analyze_description
    )
    __all_llm = [
        "LLMParser",
        "LLMProvider",
        "IntentResult",
        "ParameterResult",
        "AnalysisResult",
        "parse_intent",
        "extract_parameters",
        "analyze_description",
    ]
except ImportError:
    __all_llm = []

from .primitives import (
    Entity,
    EntityPort,
    Bridge,
    EntityFlowManager,
    QueueDiscipline,
    EntityGenerator,
    ResourcePool,
    Store,
    EventScheduler
)

from .composites import (
    Composite,
    GGcQueue,
    MMcQueue,
    InventorySystem,
    AssemblyStation,
    ForkJoin,
    BatchProcess,
    JobRouter,
    Sequencer,
    LoadBalancer
)

from .composer import (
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

from .mcp_tools import (
    MCPDesTools,
    create_template,
    compose_models_tool,
    validate_composition_tool,
    get_template_registry_tool,
    get_template_tool,
    get_mcp_tools
)

__version__ = "1.0.0"
__all__ = [
    # Primitives
    "Entity",
    "EntityPort",
    "Bridge",
    "EntityFlowManager",
    "QueueDiscipline",
    "EntityGenerator",
    "ResourcePool",
    "Store",
    "EventScheduler",
    
    # Composites
    "Composite",
    "GGcQueue",
    "MMcQueue",
    "InventorySystem",
    "AssemblyStation",
    "ForkJoin",
    "BatchProcess",
    "JobRouter",
    "Sequencer",
    "LoadBalancer",
    
    # Dynamic Generator
    "DynamicTemplateGenerator",
    "generate_template_from_description",
    "get_template_registry",
    "get_template",
    "configure_generator",
    "get_parsing_statistics",
    "clear_parsing_statistics",
    "clear_llm_cache",
    "ValidationLevel",
    "AVAILABLE_PRIMITIVES",
    "TemplateProposal",
    "ValidationResult",
    "LLM_PARSER_AVAILABLE",
    
    # LLM Parser (if available)
    *__all_llm,
    
    # Composer
    "TemplateComposer",
    "compose_models",
    "validate_composition",
    "Connection",
    "ConnectionType",
    "SharedResource",
    "TimeScale",
    "CompositionSpec",
    "ValidationIssue",
    
    # MCP Tools
    "MCPDesTools",
    "create_template",
    "compose_models_tool",
    "validate_composition_tool",
    "get_template_registry_tool",
    "get_template_tool",
    "get_mcp_tools",
]
