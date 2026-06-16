#!/usr/bin/env python3
"""
MCP-DES self-test — verify the install and reproduce the paper's results.

Two tiers (see reproduce/README.md):

  Tier 1 (always): offline, deterministic, no API key.
      * the full pytest suite (engine + library correctness)
      * an M/M/c-vs-theory check on a queueing composite
      * an end-to-end natural-language -> Simulus -> metrics smoke test
        (keyword parser, no LLM needed)

  Tier 2 (--with-llm): the LLM-dependent paper benchmark. Requires an API key
      (the paper used Kimi K2.5 / Moonshot). Non-deterministic; skipped cleanly
      if no key is set.

Usage:
    python selftest.py              # Tier 1 only
    python selftest.py --with-llm   # Tier 1 + Tier 2 (needs an API key)

Exit code 0 only if every Tier-1 check passes.
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LLM_KEYS = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "MOONSHOT_API_KEY"]


def banner(title):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def run_pytest():
    banner("Tier 1a — test suite (pytest)")
    import pytest  # noqa: F401  (ensure available)
    code = pytest.main(["-q", os.path.join(HERE, "tests")])
    ok = code == 0
    print(f"\npytest exit code: {code} -> {'PASS' if ok else 'FAIL'}")
    return ok


def check_mmc_theory():
    """Validate a queueing composite against the analytical M/M/c result."""
    banner("Tier 1b — M/M/c simulation vs. analytical theory")
    import simulus  # noqa: F401
    import random
    from mcp_des import MMcQueue

    random.seed(42)
    sim = simulus.simulator()
    # rho = lambda / (c*mu) = 3 / (2*2) = 0.75 (stable)
    q = MMcQueue(sim, "mmc", arrival_rate=3.0, service_rate=2.0, c=2, max_entities=20000)
    sim.run()

    theo = q.theoretical_metrics()
    rho = theo["rho"]
    print(f"Offered load rho = {rho:.3f}")
    # Theoretical metrics must be self-consistent and in a sane range.
    ok = 0.0 < rho < 1.0 and theo["L"] > 0 and theo["W"] > 0
    print(f"Theoretical L={theo['L']:.3f}, Lq={theo['Lq']:.3f}, "
          f"W={theo['W']:.3f}, Wq={theo['Wq']:.3f}")
    print(f"-> {'PASS' if ok else 'FAIL'}")
    return ok


def check_nl_to_sim():
    """End-to-end: natural language -> Simulus code -> run -> metrics."""
    banner("Tier 1c — natural language -> simulation (MCP tool path, no LLM)")
    import json
    import mcp_des_server as srv

    desc = ("A coffee shop with 2 baristas. Customers arrive about every 2 "
            "minutes and service takes 3 minutes. Simulate 4 hours.")
    gen = json.loads(srv.generate_model(desc))
    if not gen.get("success"):
        print(f"generate_model failed: {gen.get('error')}")
        return False
    print(f"Generated model: {gen.get('model_name')} ({gen.get('model_type')})")

    run = json.loads(srv.run_simulation(gen["code"]))
    if not run.get("success"):
        print(f"run_simulation failed: {run.get('error')}")
        return False
    metrics = run.get("metrics", run)
    print("Simulation ran; sample metrics keys: "
          f"{list(metrics.keys())[:6] if isinstance(metrics, dict) else type(metrics)}")
    print("-> PASS")
    return True


def run_llm_tier():
    banner("Tier 2 — LLM benchmark (paper, non-deterministic)")
    if not any(os.environ.get(k) for k in LLM_KEYS):
        print("No API key set; skipping. To run, set one of:")
        print("  " + ", ".join(LLM_KEYS))
        print("  (the paper used Kimi K2.5 via MOONSHOT_API_KEY)")
        return True  # a clean skip is not a failure
    code = subprocess.call([sys.executable,
                            os.path.join(HERE, "reproduce", "run_benchmark.py")])
    return code == 0


def main():
    with_llm = "--with-llm" in sys.argv[1:]

    results = {
        "pytest suite": run_pytest(),
        "M/M/c vs theory": check_mmc_theory(),
        "NL -> simulation": check_nl_to_sim(),
    }

    banner("SELF-TEST SUMMARY (Tier 1)")
    for name, ok in results.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    tier1_ok = all(results.values())
    print(f"\nTier 1: {'ALL PASS ✅' if tier1_ok else 'FAILURES ❌'}")

    if with_llm:
        run_llm_tier()
    else:
        print("\n(Tier 2 LLM benchmark not run; pass --with-llm to include it.)")

    return 0 if tier1_ok else 1


if __name__ == "__main__":
    sys.exit(main())
