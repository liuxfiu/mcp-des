#!/usr/bin/env python3
"""
MCP-DES HTTP Bridge with FlexibleTheatreSession Template
"""

import json
import os
import sys
import time
import argparse
from flask import Flask, request, jsonify

app = Flask(__name__)

SIMULUS_MCP_DIR = os.path.dirname(os.path.abspath(__file__))

# Global config and parser (initialized at startup)
_config = {
    "llm_provider": None,  # None = auto-detect
    "llm_model": None
}
_llm_parser = None  # Singleton parser instance

def check_provider_available(provider):
    """Check if a provider is available (API key set and client installed)."""
    if provider == "anthropic":
        try:
            import anthropic
            return os.getenv("ANTHROPIC_API_KEY") is not None
        except ImportError:
            return False
    elif provider == "openai":
        try:
            import openai
            return os.getenv("OPENAI_API_KEY") is not None
        except ImportError:
            return False
    elif provider == "gemini":
        try:
            import google.generativeai as genai
            return os.getenv("GEMINI_API_KEY") is not None
        except ImportError:
            return False
    elif provider == "moonshot":
        try:
            import openai
            return os.getenv("MOONSHOT_API_KEY") is not None
        except ImportError:
            return False
    return False

def get_available_providers():
    """Get list of available providers."""
    providers = []
    for p in ["anthropic", "openai", "gemini", "moonshot"]:
        if check_provider_available(p):
            providers.append(p)
    return providers

def init_llm_parser(provider=None, model=None):
    """Initialize the singleton LLM parser."""
    global _llm_parser
    from mcp_des.llm_parser import LLMParser, LLMProvider
    
    if provider:
        provider_map = {
            'anthropic': LLMProvider.ANTHROPIC,
            'openai': LLMProvider.OPENAI,
            'gemini': LLMProvider.GEMINI,
            'moonshot': LLMProvider.MOONSHOT
        }
        _llm_parser = LLMParser(
            provider=provider_map.get(provider),
            model=model
        )
        print(f"[{time.strftime('%H:%M:%S')}] LLM parser initialized with provider: {provider}" + (f" (model: {model})" if model else ""))
    else:
        _llm_parser = LLMParser()
        print(f"[{time.strftime('%H:%M:%S')}] LLM parser initialized with auto-detected provider")
    
    return _llm_parser

print("=" * 60)
print("MCP-DES HTTP Bridge (With HEP Templates)")
print("=" * 60)
print(f"Python: {sys.executable}")
print(f"ANTHROPIC_API_KEY set: {'ANTHROPIC_API_KEY' in os.environ}")
print(f"OPENAI_API_KEY set: {'OPENAI_API_KEY' in os.environ}")
print(f"GEMINI_API_KEY set: {'GEMINI_API_KEY' in os.environ}")
print(f"MOONSHOT_API_KEY set: {'MOONSHOT_API_KEY' in os.environ}")
print(f"Available providers: {get_available_providers()}")

# Inject FlexibleTheatreSession template at startup
sys.path.insert(0, SIMULUS_MCP_DIR)
print(f"[{time.strftime('%H:%M:%S')}] Injecting FlexibleTheatreSession template...")

try:
    from mcp_des.dynamic_generator import DynamicTemplateGenerator, _generator_instance
    
    # Read the template code
    template_path = os.path.join(SIMULUS_MCP_DIR, 'wsc26-paper', 'flexible_theatre_session_template.py')
    if os.path.exists(template_path):
        with open(template_path, 'r') as f:
            template_code = f.read()
        
        # Get or create generator
        if _generator_instance is None:
            _generator_instance = DynamicTemplateGenerator()
        
        # Add template to registry
        _generator_instance.registry["FlexibleTheatreSession"] = {
            "name": "FlexibleTheatreSession",
            "code_template": template_code,
            "parameters": {
                "num_theatres": {"type": "int", "default": 4, "min": 1, "max": 20},
                "daily_schedule": {"type": "list"},
                "primary_mix": {"type": "dict"},
                "revision_mix": {"type": "dict"},
                "surgery_durations": {"type": "dict"},
                "simulation_days": {"type": "int", "default": 70, "min": 1, "max": 365},
                "warmup_days": {"type": "int", "default": 35, "min": 0, "max": 100},
                "seed": {"type": "int", "default": 42, "min": 0, "max": 1000000}
            }
        }
        
        print(f"[{time.strftime('%H:%M:%S')}] Template injected successfully!")
        print(f"[{time.strftime('%H:%M:%S')}] Available templates: {list(_generator_instance.registry.keys())}")
    else:
        print(f"[{time.strftime('%H:%M:%S')}] Warning: Template file not found at {template_path}")
        
except Exception as e:
    print(f"[{time.strftime('%H:%M:%S')}] Error injecting template: {e}")
    import traceback
    print(traceback.format_exc())

print("=" * 60)

@app.route('/mcp', methods=['POST'])
def mcp_call():
    """Handle MCP tool calls via HTTP."""
    data = request.json
    tool_name = data.get('tool', 'unknown')
    params = data.get('params', {})
    
    print(f"\n[{time.strftime('%H:%M:%S')}] Request: {tool_name}")
    
    try:
        from mcp_des.mcp_tools import create_template, get_template_registry_tool, analyze_description_tool
        
        if tool_name == 'create_template':
            description = params.get('description', '')
            print(f"[{time.strftime('%H:%M:%S')}] Description: {description[:80]}...")
            print(f"[{time.strftime('%H:%M:%S')}] Using provider: {_config['llm_provider'] or 'auto-detect'}")
            print(f"[{time.strftime('%H:%M:%S')}] Calling create_template...")
            
            start = time.time()
            # Use the singleton parser initialized at startup
            result = create_template(description, parser=_llm_parser)
            elapsed = time.time() - start
            
            print(f"[{time.strftime('%H:%M:%S')}] Result received in {elapsed:.1f}s")
            return jsonify(json.loads(result))
        
        elif tool_name == 'analyze_description':
            description = params.get('description', '')
            print(f"[{time.strftime('%H:%M:%S')}] Analyzing description: {description[:80]}...")
            
            result = analyze_description_tool(description, parser=_llm_parser)
            return jsonify(json.loads(result))
            
        elif tool_name == 'list_examples':
            result = get_template_registry_tool()
            return jsonify(json.loads(result))
            
        else:
            return jsonify({
                "success": False,
                "error": f"Unknown tool: {tool_name}"
            })
            
    except Exception as e:
        import traceback
        print(f"[{time.strftime('%H:%M:%S')}] ERROR: {e}")
        print(traceback.format_exc())
        return jsonify({
            "success": False,
            "error": str(e)
        })

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        "status": "ok",
        "llm_provider": _config['llm_provider'] or "auto",
        "llm_model": _config['llm_model'] or "default",
        "available_providers": get_available_providers(),
        "anthropic_key_set": 'ANTHROPIC_API_KEY' in os.environ,
        "openai_key_set": 'OPENAI_API_KEY' in os.environ,
        "gemini_key_set": 'GEMINI_API_KEY' in os.environ,
        "moonshot_key_set": 'MOONSHOT_API_KEY' in os.environ
    })

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='MCP-DES HTTP Bridge')
    parser.add_argument('--port', type=int, default=int(os.environ.get('MCP_PORT', 8080)),
                        help='Port to run the server on (default: 8080 or MCP_PORT env)')
    parser.add_argument('--provider', type=str, default=os.environ.get('MCP_LLM_PROVIDER', None),
                        choices=['anthropic', 'openai', 'gemini', 'moonshot'],
                        help='LLM provider to use (default: auto-detect)')
    parser.add_argument('--model', type=str, default=os.environ.get('MCP_LLM_MODEL', None),
                        help='LLM model to use (default: provider default)')
    args = parser.parse_args()
    
    # Validate provider if specified
    if args.provider:
        if not check_provider_available(args.provider):
            available = get_available_providers()
            print(f"ERROR: Provider '{args.provider}' is not available.")
            print(f"Available providers: {available}")
            print(f"Make sure the API key is set and the client library is installed.")
            sys.exit(1)
        _config['llm_provider'] = args.provider
        _config['llm_model'] = args.model
        print(f"Using LLM provider: {args.provider}" + (f" (model: {args.model})" if args.model else ""))
    else:
        print("Using auto-detected LLM provider")
    
    # Initialize the LLM parser once at startup
    try:
        init_llm_parser(args.provider, args.model)
    except Exception as e:
        print(f"WARNING: Failed to initialize LLM parser: {e}")
        print("LLM-based template generation will not be available.")
    
    print(f"\nStarting on http://0.0.0.0:{args.port}")
    print("=" * 60)
    app.run(host='0.0.0.0', port=args.port, debug=False, threaded=True)
