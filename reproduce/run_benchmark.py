#!/usr/bin/env python3
"""
Reproduce the natural-language understanding benchmark from the WSC 2026 paper.

This runs the 14-case benchmark (model-type detection + parameter extraction)
defined in ``mcp_des.benchmark`` against a live LLM and reports accuracy.

LLM REQUIRED. This is the *non-deterministic* tier of the reproduction: it calls
a hosted LLM, so exact numbers can vary slightly with the model and its version.
The paper used **Kimi K2.5** (Moonshot AI). Set one of the API keys below and the
provider is auto-detected (priority: Anthropic > OpenAI > Gemini > Moonshot):

    export ANTHROPIC_API_KEY=...     # claude-sonnet-4-6 (default)
    export OPENAI_API_KEY=...        # gpt-4o
    export GEMINI_API_KEY=...        # gemini-1.5-flash
    export MOONSHOT_API_KEY=...      # kimi-k2.5  (paper default)

You may pin a provider/model explicitly:

    export MCPDES_LLM_PROVIDER=moonshot
    export MCPDES_LLM_MODEL=kimi-k2.5

Usage:
    python reproduce/run_benchmark.py

Exit codes: 0 if the benchmark ran (or was cleanly skipped for lack of a key);
non-zero only on an unexpected error.
"""

import json
import os
import sys

KEY_TO_PROVIDER = [
    ("ANTHROPIC_API_KEY", "anthropic"),
    ("OPENAI_API_KEY", "openai"),
    ("GEMINI_API_KEY", "gemini"),
    ("MOONSHOT_API_KEY", "moonshot"),
]

HERE = os.path.dirname(os.path.abspath(__file__))
EXPECTED = os.path.join(HERE, "expected", "benchmark_results.json")


def detect_provider():
    """Return (provider, key_env) for the first available key, or (None, None)."""
    forced = os.environ.get("MCPDES_LLM_PROVIDER")
    if forced:
        env = {p: k for k, p in KEY_TO_PROVIDER}.get(forced)
        if env and os.environ.get(env):
            return forced, env
    for key_env, provider in KEY_TO_PROVIDER:
        if os.environ.get(key_env):
            return provider, key_env
    return None, None


def main():
    provider, key_env = detect_provider()
    if not provider:
        print("=" * 72)
        print("SKIPPED: no LLM API key found in the environment.")
        print("This benchmark needs a live LLM (the paper used Kimi K2.5).")
        print("Set one of: " + ", ".join(k for k, _ in KEY_TO_PROVIDER))
        print("e.g.  export MOONSHOT_API_KEY=...   # kimi-k2.5 (paper default)")
        print("=" * 72)
        return 0

    model = os.environ.get("MCPDES_LLM_MODEL")  # None -> provider default
    print(f"Provider: {provider} (from {key_env})"
          + (f", model: {model}" if model else " (provider default model)"))

    from mcp_des.dynamic_generator import configure_generator
    from mcp_des.mcp_tools import get_mcp_tools
    from mcp_des.benchmark import MCPBenchmark

    # Wire the generator to use the live LLM for parsing.
    configure_generator(use_llm_parsing=True, llm_provider=provider, llm_model=model)

    tools = get_mcp_tools()
    benchmark = MCPBenchmark()
    out_file = os.path.join(HERE, "benchmark_results.latest.json")
    results = benchmark.run_benchmark(tools, output_file=out_file)

    passed = sum(1 for r in results if r.success)
    model_ok = sum(1 for r in results if r.model_correct)
    total = len(results)
    print()
    print("=" * 72)
    print(f"RESULT: {passed}/{total} cases passed; "
          f"{model_ok}/{total} model-type detections correct "
          f"({100.0 * passed / total:.0f}% pass)")
    print(f"Detailed results written to: {out_file}")

    # Compare against the reference run shipped with the paper, if present.
    if os.path.exists(EXPECTED):
        with open(EXPECTED) as fh:
            ref = json.load(fh)
        ref_pass = ref.get("summary", {}).get("passed")
        ref_total = ref.get("summary", {}).get("total")
        if ref_pass is not None:
            print(f"Paper reference (Kimi K2.5): {ref_pass}/{ref_total} passed.")
            print("Note: small differences are expected with a different "
                  "provider/model or model version.")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
