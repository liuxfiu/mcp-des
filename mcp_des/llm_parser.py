"""
LLM Parser Module for MCP-DES

Provides natural language parsing using LLM for intent recognition and parameter extraction.
Replaces/enhances keyword-based parsing for better handling of complex, nuanced descriptions.
"""

import os
import json
import re
import time
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache

# Import time parser for time unit parsing
from .time_parser import (
    TimeParser, parse_time, parse_time_to_seconds
)

# Import delimited parser for structured output
from .delimited_parser import (
    DelimitedParser, build_delimited_prompt, build_multi_stage_prompt
)

# Try to import LLM clients
try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    # New unified Google Gen AI SDK (replaces the deprecated google-generativeai).
    from google import genai
    from google.genai import types as genai_types
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False


class LLMProvider(Enum):
    """Supported LLM providers."""
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    GEMINI = "gemini"
    MOONSHOT = "moonshot"  # kimi-k2.5 via OpenAI-compatible API


@dataclass
class IntentResult:
    """Result of intent parsing."""
    model_type: str
    confidence: float
    alternative_suggestions: List[Dict[str, Any]] = field(default_factory=list)
    reasoning: str = ""


@dataclass
class ParameterResult:
    """Result of parameter extraction."""
    parameters: Dict[str, Any] = field(default_factory=dict)
    distributions: Dict[str, Any] = field(default_factory=dict)
    time_units: Dict[str, str] = field(default_factory=dict)
    missing_required: List[str] = field(default_factory=list)
    extraction_notes: List[str] = field(default_factory=list)


@dataclass
class AnalysisResult:
    """Full analysis result."""
    intent: IntentResult
    parameters: ParameterResult
    missing_info: List[str] = field(default_factory=list)
    clarifying_questions: List[str] = field(default_factory=list)
    suggested_composition: List[str] = field(default_factory=list)


class LLMParser:
    """
    LLM-based natural language parser for MCP-DES.
    
    Uses LLM to parse natural language descriptions into structured
    simulation model specifications with intent recognition and
    parameter extraction.
    """
    
    def __init__(
        self,
        provider: Optional[LLMProvider] = None,
        model: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 2000,
        cache_size: int = 100,
        use_cache: bool = True
    ):
        """
        Initialize the LLM parser.
        
        Args:
            provider: LLM provider to use (auto-detected if None)
            model: Model name to use (provider-specific default if None)
            temperature: Sampling temperature (lower = more deterministic)
            max_tokens: Maximum tokens in response
            cache_size: Size of LRU cache for responses
            use_cache: Whether to cache LLM responses
        """
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.use_cache = use_cache
        self._cache_size = cache_size
        self._response_cache: Dict[str, Any] = {}
        
        # Auto-detect provider if not specified
        self.provider, self.model = self._setup_provider(provider, model)
        self.client = self._initialize_client()
        
        # Load template registry info for prompts
        self._template_schemas = self._get_template_schemas()
        
        # Load comprehensive simulation context
        self._simulation_context = self._load_simulation_context()
        
        # Load few-shot examples
        self._few_shot_examples = self._load_few_shot_examples()
        
        # Load structured schema
        self._structured_schema = self._load_structured_schema()
    
    def _setup_provider(
        self, 
        provider: Optional[LLMProvider], 
        model: Optional[str]
    ) -> Tuple[LLMProvider, str]:
        """Setup provider and model with auto-detection."""
        if provider is not None:
            selected_provider = provider
        else:
            # Auto-detect based on available API keys
            # Priority: Anthropic > OpenAI > Gemini > Moonshot (stable order)
            if os.getenv("ANTHROPIC_API_KEY") and ANTHROPIC_AVAILABLE:
                selected_provider = LLMProvider.ANTHROPIC
            elif os.getenv("OPENAI_API_KEY") and OPENAI_AVAILABLE:
                selected_provider = LLMProvider.OPENAI
            elif os.getenv("GEMINI_API_KEY") and GEMINI_AVAILABLE:
                selected_provider = LLMProvider.GEMINI
            elif os.getenv("MOONSHOT_API_KEY") and OPENAI_AVAILABLE:
                selected_provider = LLMProvider.MOONSHOT
            else:
                raise ValueError(
                    "No LLM provider available. Please install anthropic, openai, or google-genai "
                    "and set the corresponding API key."
                )
        
        # Set default model for provider
        if model is None:
            model_defaults = {
                LLMProvider.ANTHROPIC: "claude-sonnet-4-6",  # Updated model name
                LLMProvider.MOONSHOT: "kimi-k2.5",
                LLMProvider.OPENAI: "gpt-4o",
                LLMProvider.GEMINI: "gemini-1.5-flash"
            }
            selected_model = model_defaults[selected_provider]
        else:
            selected_model = model
        
        return selected_provider, selected_model
    
    def _initialize_client(self):
        """Initialize the LLM client."""
        if self.provider == LLMProvider.ANTHROPIC:
            api_key = os.getenv("ANTHROPIC_API_KEY")
            if not api_key:
                raise ValueError("ANTHROPIC_API_KEY not set")
            return anthropic.Anthropic(api_key=api_key)
        
        elif self.provider == LLMProvider.MOONSHOT:
            api_key = os.getenv("MOONSHOT_API_KEY")
            if not api_key:
                raise ValueError("MOONSHOT_API_KEY not set")
            return openai.OpenAI(
                api_key=api_key,
                base_url="https://api.moonshot.cn/v1"
            )
        
        elif self.provider == LLMProvider.OPENAI:
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY not set")
            return openai.OpenAI(api_key=api_key)
        
        elif self.provider == LLMProvider.GEMINI:
            api_key = os.getenv("GEMINI_API_KEY")
            if not api_key:
                raise ValueError("GEMINI_API_KEY not set")
            return genai.Client(api_key=api_key)
        
        return None
    
    def _get_template_schemas(self) -> Dict[str, Any]:
        """Get template schemas for prompt context."""
        # Import here to avoid circular dependency
        try:
            from .registry import get_registry
            registry = get_registry()
            return registry.get_all_schemas()
        except Exception:
            # Fallback if registry not available
            return self._get_fallback_schemas()
    
    def _get_fallback_schemas(self) -> Dict[str, Any]:
        """Fallback schemas if registry not available."""
        return {
            "GGcQueue": {
                "name": "GGcQueue",
                "type": "composite",
                "description": "G/G/c queueing system with configurable arrival and service distributions",
                "parameters": [
                    {"name": "arrival_rate", "type": "float", "description": "Arrival rate (lambda)", "required": False},
                    {"name": "service_rate", "type": "float", "description": "Service rate per server (mu)", "required": False},
                    {"name": "c", "type": "int", "description": "Number of servers", "required": False, "default": 1},
                    {"name": "max_entities", "type": "int", "description": "Maximum entities to process", "required": False}
                ],
                "capabilities": ["queueing", "GGcQueue", "ResourcePool", "EntityGenerator"]
            },
            "InventorySystem": {
                "name": "InventorySystem",
                "type": "composite", 
                "description": "(s,S) inventory system with reorder point policy",
                "parameters": [
                    {"name": "initial_level", "type": "int", "description": "Starting inventory level", "required": True},
                    {"name": "reorder_point", "type": "int", "description": "s - reorder when inventory <= this", "required": True},
                    {"name": "order_up_to", "type": "int", "description": "S - order up to this level", "required": True},
                    {"name": "lead_time_dist", "type": "callable", "description": "Function returning order lead time", "required": True},
                    {"name": "demand_inter_arrival", "type": "callable", "description": "Function returning demand inter-arrival time", "required": True},
                    {"name": "demand_size_dist", "type": "callable", "description": "Function returning demand quantity", "required": True}
                ],
                "capabilities": ["inventory", "InventorySystem", "Store"]
            },
            "AssemblyStation": {
                "name": "AssemblyStation",
                "type": "composite",
                "description": "Assembly station with multiple inputs and resource constraints",
                "parameters": [
                    {"name": "num_inputs", "type": "int", "description": "Number of component types", "required": True},
                    {"name": "components_per_assembly", "type": "list", "description": "Quantity of each component needed", "required": True},
                    {"name": "assembly_time_dist", "type": "callable", "description": "Function returning assembly time", "required": True},
                    {"name": "resource_capacity", "type": "int", "description": "Number of simultaneous assemblies", "required": False, "default": 1}
                ],
                "capabilities": ["assembly", "AssemblyStation", "Store", "ResourcePool"]
            },
            "ForkJoin": {
                "name": "ForkJoin",
                "type": "composite",
                "description": "Fork-Join parallel processing with synchronization",
                "parameters": [
                    {"name": "num_branches", "type": "int", "description": "Number of parallel branches", "required": True},
                    {"name": "service_time_dists", "type": "list", "description": "Service time distributions for each branch", "required": True},
                    {"name": "branch_capacities", "type": "list", "description": "Capacities for each branch", "required": False}
                ],
                "capabilities": ["parallel", "ForkJoin", "ResourcePool", "synchronization"]
            },
            "BatchProcess": {
                "name": "BatchProcess",
                "type": "composite",
                "description": "Batch processing with timeout",
                "parameters": [
                    {"name": "batch_size", "type": "int", "description": "Entities per batch", "required": True},
                    {"name": "max_wait_time", "type": "float", "description": "Maximum time to wait for batch fill", "required": True},
                    {"name": "batch_service_time_dist", "type": "callable", "description": "Service time for entire batch", "required": True},
                    {"name": "capacity", "type": "int", "description": "Simultaneous batch capacity", "required": False, "default": 1}
                ],
                "capabilities": ["batching", "BatchProcess", "ResourcePool"]
            },
            "EntityGenerator": {
                "name": "EntityGenerator",
                "type": "primitive",
                "description": "Generates entities according to an inter-arrival time distribution",
                "parameters": [
                    {"name": "inter_arrival_dist", "type": "callable", "description": "Function that returns next inter-arrival time", "required": True},
                    {"name": "entity_factory", "type": "callable", "description": "Optional function to create custom entities", "required": False},
                    {"name": "max_entities", "type": "int", "description": "Maximum number of entities to generate", "required": False}
                ],
                "capabilities": ["generation", "source", "EntityGenerator"]
            },
            "ResourcePool": {
                "name": "ResourcePool",
                "type": "primitive",
                "description": "Server resource with queue management and configurable discipline",
                "parameters": [
                    {"name": "capacity", "type": "int", "description": "Number of simultaneous servers", "required": False, "default": 1},
                    {"name": "service_time_dist", "type": "callable", "description": "Function returning service time", "required": False},
                    {"name": "queue_discipline", "type": "str", "description": "Queue discipline: FIFO, LIFO, or PRIORITY", "required": False, "default": "FIFO"}
                ],
                "capabilities": ["processing", "queueing", "ResourcePool", "server"]
            },
            "Store": {
                "name": "Store",
                "type": "primitive",
                "description": "Countable inventory store with put/get operations",
                "parameters": [
                    {"name": "initial_level", "type": "int", "description": "Starting inventory level", "required": False, "default": 0},
                    {"name": "capacity", "type": "int", "description": "Maximum inventory (null for unlimited)", "required": False}
                ],
                "capabilities": ["storage", "inventory", "Store"]
            }
        }
    
    def _load_simulation_context(self) -> str:
        """Load comprehensive simulation context from file."""
        context_path = os.path.join(os.path.dirname(__file__), 'simulation_context.md')
        if os.path.exists(context_path):
            with open(context_path, 'r') as f:
                return f.read()
        return ""
    
    def _load_few_shot_examples(self) -> str:
        """Load few-shot examples from file."""
        examples_path = os.path.join(os.path.dirname(__file__), 'few_shot_examples.md')
        if os.path.exists(examples_path):
            with open(examples_path, 'r') as f:
                return f.read()
        return ""
    
    def _load_structured_schema(self) -> str:
        """Load structured schema from file."""
        schema_path = os.path.join(os.path.dirname(__file__), 'structured_schema.md')
        if os.path.exists(schema_path):
            with open(schema_path, 'r') as f:
                return f.read()
        return ""
    
    def _build_intent_prompt(self, description: str) -> str:
        """Build prompt for intent recognition."""
        schemas_json = json.dumps(self._template_schemas, indent=2)
        
        prompt = f"""You are an expert in discrete-event simulation modeling using the Simulus framework. 

{self._simulation_context}

Available Model Types:
{schemas_json}

Natural Language Description:
"{description}"

Analyze this description and identify:
1. The primary model type that best matches the description
2. Your confidence level (0.0 to 1.0)
3. Alternative model types that could also fit (with confidence scores)
4. Brief reasoning for your choice

Respond in JSON format:
{{
    "model_type": "name_of_primary_model",
    "confidence": 0.95,
    "alternatives": [
        {{"model_type": "alternative1", "confidence": 0.7}},
        {{"model_type": "alternative2", "confidence": 0.5}}
    ],
    "reasoning": "Brief explanation of why this model type fits"
}}

Rules:
- model_type MUST be one of the available model names
- confidence should reflect how well the description matches the model
- alternatives should include other plausible models with lower confidence
- reasoning should reference specific elements from the description"""
        
        return prompt
    
    def _build_parameter_prompt(self, description: str, model_type: str) -> str:
        """Build prompt for parameter extraction."""
        schema = self._template_schemas.get(model_type, {})
        schema_json = json.dumps(schema, indent=2)
        
        prompt = f"""You are an expert in discrete-event simulation modeling using the Simulus framework.

{self._simulation_context}

Model Type: {model_type}

Model Schema:
{schema_json}

Natural Language Description:
"{description}"

Extract all parameters mentioned or implied in the description. For distributions, use standard distribution names (poisson, exponential, uniform, normal, etc.) with parameters.

Respond in JSON format:
{{
    "parameters": {{
        "param_name": value,
        "another_param": value
    }},
    "distributions": {{
        "param_name": {{
            "type": "distribution_name",
            "params": [param1, param2],
            "description": "human readable interpretation"
        }}
    }},
    "time_units": {{
        "param_name": "unit (minutes/hours/days)"
    }},
    "missing_required": ["list of required parameters not found"],
    "extraction_notes": ["notes about assumptions made"]
}}

CRITICAL - Rate Parameter Extraction:
For GGcQueue, you MUST extract:
- num_servers (c): Number of parallel servers (e.g., "2 baristas" → num_servers=2)
- arrival_rate: Rate = 1/mean_interarrival_time. "10 customers per hour" → arrival_rate=10/60=0.167 per minute
- service_rate: Rate = 1/mean_service_time. "5 minutes each" → service_rate=1/5=0.2 per minute

Distribution Examples:
- "every 2-3 minutes" -> {{"type": "uniform", "params": [2, 3], "unit": "minutes"}}
- "Poisson arrivals at rate 5/hour" -> {{"type": "poisson", "params": [5], "unit": "hours"}}
- "exponential service with mean 10" -> {{"type": "exponential", "params": [0.1], "unit": "minutes"}}
- "normally distributed around 5 with std 1" -> {{"type": "normal", "params": [5, 1]}}

Rules:
- Extract explicit values mentioned in the description
- ALWAYS convert "X per hour" to arrival_rate = X/60 per minute
- ALWAYS convert "Y minutes each" to service_rate = 1/Y per minute
- Infer reasonable defaults for obvious parameters
- Note any missing required parameters
- Include extraction notes explaining assumptions"""
        
        return prompt
    
    def _build_analysis_prompt(self, description: str) -> str:
        """Build prompt for structured analysis using schema."""
        
        prompt = f"""You are an expert discrete-event simulation modeler. You MUST extract structured information from descriptions following the exact schema below.

{self._structured_schema}

## INPUT DESCRIPTION

"{description}"

## YOUR TASK

1. Read the description carefully
2. Identify ALL numeric values and their meanings
3. Apply rate conversions (time → rates)
4. Detect sequential stages (multi-primitive)
5. Output valid JSON matching the schema exactly

## MANDATORY RATE CONVERSIONS

Convert these patterns immediately:
- "10 per hour" → "arrival_rate": 0.167 (10/60)
- "5 minutes" → "service_rate": 0.2 (1/5)
- "100ms" → "service_rate": 600 (60/0.1)
- "2 baristas" → "num_servers": 2

## OUTPUT FORMAT

Respond with ONLY valid JSON. No markdown, no explanations outside JSON.

{{
  "intent": {{
    "model_type": "GGcQueue",
    "confidence": 0.95,
    "reasoning": "brief explanation"
  }},
  "parameters": {{
    "values": {{
      "num_servers": 2,
      "arrival_rate": 0.167,
      "service_rate": 0.2
    }},
    "missing_required": []
  }},
  "composition": {{
    "is_multi_primitive": false,
    "stages": [
      {{
        "name": "stage_name",
        "model_type": "GGcQueue",
        "parameters": {{
          "num_servers": 2,
          "arrival_rate": 0.167,
          "service_rate": 0.2
        }}
      }}
    ]
  }}
}}

IMPORTANT: 
- Always convert times to rates
- Set is_multi_primitive: true for sequential stages
- Include ALL extracted numeric values in parameters.values"""
        
        return prompt
    
    def _call_llm(self, prompt: str) -> Dict[str, Any]:
        """Call LLM with prompt and return parsed JSON response."""
        # Check cache first
        if self.use_cache:
            cache_key = hash(prompt)
            if cache_key in self._response_cache:
                return self._response_cache[cache_key]
        
        start_time = time.time()
        
        try:
            if self.provider == LLMProvider.ANTHROPIC:
                response = self.client.messages.create(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    temperature=self.temperature,
                    messages=[{"role": "user", "content": prompt}]
                )
                content = response.content[0].text
            
            elif self.provider in (LLMProvider.OPENAI, LLMProvider.MOONSHOT):
                response = self.client.chat.completions.create(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    temperature=self.temperature,
                    messages=[{"role": "user", "content": prompt}]
                )
                content = response.choices[0].message.content
            
            elif self.provider == LLMProvider.GEMINI:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        temperature=self.temperature,
                        max_output_tokens=self.max_tokens
                    )
                )
                content = response.text
            
            else:
                raise ValueError(f"Unsupported provider: {self.provider}")
            
            # Parse JSON from response
            content = content.strip()
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()
            
            result = json.loads(content)
            
            # Cache the result
            if self.use_cache:
                if len(self._response_cache) >= self._cache_size:
                    # Simple LRU: clear half the cache when full
                    self._response_cache.clear()
                self._response_cache[cache_key] = result
            
            return result
            
        except Exception as e:
            return {
                "error": str(e),
                "latency_ms": (time.time() - start_time) * 1000
            }
    
    def parse_intent(self, description: str) -> IntentResult:
        """
        Parse intent from natural language description.
        
        Args:
            description: Natural language description of the simulation model
            
        Returns:
            IntentResult with model type, confidence, and alternatives
        """
        prompt = self._build_intent_prompt(description)
        response = self._call_llm(prompt)
        
        if "error" in response:
            # Fallback to keyword-based parsing
            return self._fallback_intent_parsing(description)
        
        return IntentResult(
            model_type=response.get("model_type", "GGcQueue"),
            confidence=response.get("confidence", 0.5),
            alternative_suggestions=response.get("alternatives", []),
            reasoning=response.get("reasoning", "")
        )
    
    def extract_parameters(self, description: str, model_type: str) -> ParameterResult:
        """
        Extract parameters from natural language description.
        
        Args:
            description: Natural language description
            model_type: The identified model type
            
        Returns:
            ParameterResult with extracted parameters and metadata
        """
        prompt = self._build_parameter_prompt(description, model_type)
        response = self._call_llm(prompt)
        
        if "error" in response:
            # Fallback to keyword-based extraction
            return self._fallback_parameter_extraction(description, model_type)
        
        return ParameterResult(
            parameters=response.get("parameters", {}),
            distributions=response.get("distributions", {}),
            time_units=response.get("time_units", {}),
            missing_required=response.get("missing_required", []),
            extraction_notes=response.get("extraction_notes", [])
        )
    
    def analyze_description(self, description: str) -> AnalysisResult:
        """
        Perform full analysis of natural language description.
        
        Args:
            description: Natural language description
            
        Returns:
            AnalysisResult with intent, parameters, missing info, and questions
        """
        prompt = self._build_analysis_prompt(description)
        response = self._call_llm(prompt)
        
        if "error" in response:
            # Fallback: combine individual methods
            intent = self.parse_intent(description)
            params = self.extract_parameters(description, intent.model_type)
            return AnalysisResult(
                intent=intent,
                parameters=params,
                missing_info=[],
                clarifying_questions=["Could you provide more details?"],
                suggested_composition=[intent.model_type]
            )
        
        intent_data = response.get("intent", {})
        params_data = response.get("parameters", {})
        composition_data = response.get("composition", {})
        
        # Extract values from new structured format
        values = params_data.get("values", params_data.get("parameters", {}))
        
        # Build suggested composition from stages
        stages = composition_data.get("stages", [])
        suggested_composition = []
        for stage in stages:
            stage_name = stage.get("name", "stage")
            stage_model = stage.get("model_type", "GGcQueue")
            suggested_composition.append(f"{stage_model}({stage_name})")
        
        # If no stages, use single model
        if not suggested_composition and intent_data.get("model_type"):
            suggested_composition = [intent_data.get("model_type")]
        
        return AnalysisResult(
            intent=IntentResult(
                model_type=intent_data.get("model_type", "GGcQueue"),
                confidence=intent_data.get("confidence", 0.5),
                alternative_suggestions=intent_data.get("alternatives", []),
                reasoning=intent_data.get("reasoning", "")
            ),
            parameters=ParameterResult(
                parameters=values,
                distributions=params_data.get("distributions", {}),
                time_units=params_data.get("time_units", {}),
                missing_required=params_data.get("missing_required", []),
                extraction_notes=["Extracted via structured schema"]
            ),
            missing_info=response.get("missing_info", []),
            clarifying_questions=response.get("clarifying_questions", []),
            suggested_composition=suggested_composition
        )
    
    def analyze_description_delimited(self, description: str) -> AnalysisResult:
        """
        Perform analysis using delimited output format.
        This format is easier for LLMs to generate correctly than JSON.
        """
        # Build delimited prompt
        prompt = build_delimited_prompt(description, self._simulation_context)
        
        # DEBUG: Show prompt
        import sys
        sys.stderr.write(f"[DEBUG] Delimited prompt length: {len(prompt)}\n")
        sys.stderr.write(f"[DEBUG] Prompt (first 500 chars):\n{prompt[:500]}...\n")
        sys.stderr.flush()
        
        # Call LLM
        response = self._call_llm(prompt)
        
        if "error" in response:
            # Fallback to standard analysis
            return self.analyze_description(description)
        
        # Extract text from response
        if isinstance(response, dict):
            if "content" in response:
                text = response["content"][0]["text"] if isinstance(response["content"], list) else str(response)
            else:
                text = json.dumps(response)
        else:
            text = str(response)
        
        # Parse delimited response
        parsed = DelimitedParser.parse_analysis(text)
        
        # Debug: print what we got
        import sys
        sys.stderr.write(f"[DEBUG] Raw LLM response:\n{text}\n")
        sys.stderr.write(f"[DEBUG] Delimited parse result: model={parsed.get('model_type')}, params={parsed.get('parameters')}\n")
        sys.stderr.flush()
        
        if not parsed['success']:
            # Fallback if parsing failed
            sys.stderr.write(f"[DEBUG] Delimited parsing failed, falling back to standard analysis\n")
            sys.stderr.flush()
            return self.analyze_description(description)
        
        # Build suggested composition
        suggested_composition = []
        if parsed['model_type']:
            suggested_composition.append(parsed['model_type'])
        
        return AnalysisResult(
            intent=IntentResult(
                model_type=parsed['model_type'] or "GGcQueue",
                confidence=parsed['confidence'],
                alternative_suggestions=[],
                reasoning=parsed['reasoning']
            ),
            parameters=ParameterResult(
                parameters=parsed['parameters'],
                distributions={},
                time_units={},
                missing_required=[],
                extraction_notes=["Extracted via delimited format"]
            ),
            missing_info=[],
            clarifying_questions=[],
            suggested_composition=suggested_composition
        )
    
    def analyze_multi_stage_delimited(self, description: str) -> AnalysisResult:
        """
        Analyze for multi-stage scenarios using delimited format.
        """
        prompt = build_multi_stage_prompt(description)
        response = self._call_llm(prompt)
        
        if "error" in response:
            return self.analyze_description_delimited(description)
        
        # Extract text
        if isinstance(response, dict):
            text = response.get("content", [{}])[0].get("text", str(response)) if isinstance(response.get("content"), list) else str(response)
        else:
            text = str(response)
        
        # Parse multi-stage response
        parsed = DelimitedParser.parse_multi_stage(text)
        
        if not parsed['success'] or not parsed['is_multi_stage']:
            # Fall back to single-stage analysis
            return self.analyze_description_delimited(description)
        
        # Build composition from stages
        suggested_composition = []
        for stage in parsed['stages']:
            suggested_composition.append(f"{stage['model_type']}({stage['name']})")
        
        # Merge all stage parameters
        all_params = {}
        for i, stage in enumerate(parsed['stages']):
            prefix = f"{stage['name']}_" if len(parsed['stages']) > 1 else ""
            for key, value in stage['parameters'].items():
                all_params[f"{prefix}{key}"] = value
        
        return AnalysisResult(
            intent=IntentResult(
                model_type=parsed['stages'][0]['model_type'] if parsed['stages'] else "GGcQueue",
                confidence=0.9,
                alternative_suggestions=[],
                reasoning=f"Multi-stage: {len(parsed['stages'])} stages detected"
            ),
            parameters=ParameterResult(
                parameters=all_params,
                distributions={},
                time_units={},
                missing_required=[],
                extraction_notes=["Multi-stage extraction via delimited format"]
            ),
            missing_info=[],
            clarifying_questions=[],
            suggested_composition=suggested_composition
        )
    
    def _fallback_intent_parsing(self, description: str) -> IntentResult:
        """Fallback keyword-based intent parsing."""
        desc_lower = description.lower()
        
        # Keyword matching for model types
        keywords = {
            "GGcQueue": ["queue", "server", "arrival", "service", "customer", "wait", "line", "barista", "teller"],
            "InventorySystem": ["inventory", "stock", "reorder", "warehouse", "storage", "supply"],
            "AssemblyStation": ["assembly", "assemble", "combine", "merge", "build", "production"],
            "ForkJoin": ["parallel", "fork", "join", "synchronize", "concurrent", "branch"],
            "BatchProcess": ["batch", "group", "bulk", "together"],
            "Store": ["store", "buffer", "hold", "temporary"],
            "ResourcePool": ["resource", "pool", "shared", "staff", "worker"]
        }
        
        scores = {}
        for model_type, words in keywords.items():
            score = sum(1 for word in words if word in desc_lower)
            if score > 0:
                scores[model_type] = score
        
        if scores:
            best_model = max(scores, key=scores.get)
            total_score = sum(scores.values())
            confidence = min(0.9, scores[best_model] / max(total_score * 0.5, 1))
            
            alternatives = [
                {"model_type": m, "confidence": round(s / max(total_score * 0.5, 1) * 0.8, 2)}
                for m, s in scores.items() if m != best_model
            ]
            alternatives.sort(key=lambda x: x["confidence"], reverse=True)
            
            return IntentResult(
                model_type=best_model,
                confidence=round(confidence, 2),
                alternative_suggestions=alternatives[:3],
                reasoning="Keyword-based fallback parsing"
            )
        
        return IntentResult(
            model_type="GGcQueue",
            confidence=0.3,
            alternative_suggestions=[],
            reasoning="No keywords matched, defaulting to GGcQueue"
        )
    
    def _fallback_parameter_extraction(self, description: str, model_type: str) -> ParameterResult:
        """Fallback keyword-based parameter extraction."""
        params = {}
        distributions = {}
        time_units = {}
        notes = []
        
        desc_lower = description.lower()
        
        # Extract numeric values with context
        # Number of servers/workers
        server_match = re.search(r'(\d+)\s*(?:server|worker|staff|barista|agent)', desc_lower)
        if server_match:
            params["c"] = int(server_match.group(1))
            params["num_servers"] = int(server_match.group(1))
        
        # Arrival patterns
        arrival_range = re.search(r'arrive every\s+(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*(minute|hour|second)', desc_lower)
        if arrival_range:
            min_val = float(arrival_range.group(1))
            max_val = float(arrival_range.group(2))
            unit = arrival_range.group(3)
            distributions["inter_arrival"] = {
                "type": "uniform",
                "params": [min_val, max_val],
                "description": f"Uniform between {min_val}-{max_val} {unit}s"
            }
            time_units["inter_arrival"] = unit
        
        # Service patterns
        service_range = re.search(r'service takes?\s+(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*(minute|hour|second)', desc_lower)
        if service_range:
            min_val = float(service_range.group(1))
            max_val = float(service_range.group(2))
            unit = service_range.group(3)
            distributions["service_time"] = {
                "type": "uniform",
                "params": [min_val, max_val],
                "description": f"Uniform between {min_val}-{max_val} {unit}s"
            }
            time_units["service_time"] = unit
        
        # Duration
        duration_match = re.search(r'for\s+(\d+)\s*(minute|hour|day|second)', desc_lower)
        if duration_match:
            value = int(duration_match.group(1))
            unit = duration_match.group(2)
            if unit == "hour":
                params["simulation_time"] = value * 60
                time_units["simulation_time"] = "minutes"
            else:
                params["simulation_time"] = value
                time_units["simulation_time"] = unit + "s"
        
        # Inventory specific
        stock_match = re.search(r'(\d+)\s*(?:initial|starting)\s*(?:stock|inventory)', desc_lower)
        if stock_match:
            params["initial_level"] = int(stock_match.group(1))
            params["initial_stock"] = int(stock_match.group(1))
        
        if params or distributions:
            notes.append("Extracted via keyword fallback method")
        
        return ParameterResult(
            parameters=params,
            distributions=distributions,
            time_units=time_units,
            missing_required=[],
            extraction_notes=notes
        )
    
    def clear_cache(self):
        """Clear the response cache."""
        self._response_cache.clear()
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            "cache_size": len(self._response_cache),
            "max_cache_size": self._cache_size,
            "use_cache": self.use_cache
        }


# Singleton instance for convenience
_default_parser: Optional[LLMParser] = None


def get_parser(
    provider: Optional[LLMProvider] = None,
    model: Optional[str] = None,
    **kwargs
) -> LLMParser:
    """Get or create default LLM parser instance."""
    global _default_parser
    if _default_parser is None:
        _default_parser = LLMParser(provider=provider, model=model, **kwargs)
    return _default_parser


def parse_intent(description: str, **kwargs) -> IntentResult:
    """Convenience function for intent parsing."""
    parser = get_parser(**kwargs)
    return parser.parse_intent(description)


def extract_parameters(description: str, model_type: str, **kwargs) -> ParameterResult:
    """Convenience function for parameter extraction."""
    parser = get_parser(**kwargs)
    return parser.extract_parameters(description, model_type)


def analyze_description(description: str, **kwargs) -> AnalysisResult:
    """Convenience function for full analysis."""
    parser = get_parser(**kwargs)
    return parser.analyze_description(description)