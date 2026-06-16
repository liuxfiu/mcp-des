# Reproducing the WSC 2026 results

The paper's claims come in two flavors. Knowing which is which is the whole point
of this folder:

| Tier | What | LLM key? | Deterministic? | How to run |
|------|------|:--------:|:--------------:|------------|
| **1 — offline** | Engine + library correctness: 161-test suite, M/M/c-vs-theory validation, composition/data-flow/deadlock checks | No | **Yes** (fixed-seed Simulus) | `python ../selftest.py` or `pytest ../tests` |
| **2 — LLM** | Natural-language understanding: 14-case NL benchmark and the HEP hospital case study | **Yes** | No (hosted LLM) | scripts in this folder |

Tier 1 is what makes the system *reproducible by anyone, anytime*. Tier 2
depends on a hosted LLM and will vary slightly by provider, model, and model
version — the paper used **Kimi K2.5 (Moonshot AI)**.

## Tier 2a — Natural-language benchmark

14 natural-language descriptions across 6 categories (queueing, inventory,
assembly, multi-stage, edge cases, complex). Measures model-type detection and
parameter-extraction accuracy.

```bash
export MOONSHOT_API_KEY=...     # kimi-k2.5 (paper default); or ANTHROPIC/OPENAI/GEMINI
python reproduce/run_benchmark.py
```

The runner auto-detects the provider from whichever key is set (priority
Anthropic > OpenAI > Gemini > Moonshot) and prints a pass-rate summary, comparing
against the paper's reference run in [`expected/benchmark_results.json`](expected/benchmark_results.json).
Without a key it prints a clear "skipped" notice and exits 0.

Pin a specific provider/model:

```bash
export MCPDES_LLM_PROVIDER=moonshot
export MCPDES_LLM_MODEL=kimi-k2.5
```

## Tier 2b — HEP hospital case study (paper §5)

The scripted, gap-driven refinement study (orthopedic elective surgery capacity
planning) that dynamically generates three new templates
(`FlexibleTheatreSession`, `SurgerySchedule`, `WardBedsWithDelays`) and converges
to ~76% bed utilization / ~372 surgeries, then runs the three what-if scenarios.

```bash
python reproduce/hep_case_study/hep_experiment_script.py
```

This narrates the four iterations and the scenario sweep. It uses the same
generator as the rest of the system: with an LLM key set it parses with the LLM;
without one it falls back to keyword parsing. Supporting material:

- [`hep_case_study/hep_experiment_design.md`](hep_case_study/hep_experiment_design.md) — experiment design and expected outcomes
- [`hep_case_study/hep_experiment_log.md`](hep_case_study/hep_experiment_log.md) — per-iteration log
- [`hep_case_study/flexible_theatre_session_template.py`](hep_case_study/flexible_theatre_session_template.py) — one of the dynamically generated templates
- [`hep_case_study/inject_template.py`](hep_case_study/inject_template.py) — registry injection helper

## Caveat on Tier 2 numbers

LLMs are non-deterministic and evolve. Treat the paper's Tier-2 numbers as the
result obtained with Kimi K2.5 at the time of writing, not as a bit-for-bit
target. The *method* (and the deterministic Tier-1 engine results) is what
reproduces exactly.
