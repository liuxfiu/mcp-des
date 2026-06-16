# MCP-DES Architecture

MCP-DES bridges natural language and discrete-event simulation (DES). Large
language models handle natural-language understanding; the **Simulus** engine
runs the ground-truth simulation (proper stochastic sampling, full trace
capture, scaling to 10⁶+ events). The **Model Context Protocol (MCP)** is the
standardized layer the two meet over.

## Why this split

LLMs are excellent at turning a plain-English description into structured intent,
but they cannot *execute* a stochastic simulation: they have no stateful clock,
invent dynamics, and cannot track thousands of entities. So MCP-DES keeps the LLM
on the language side and delegates execution to Simulus:

| Need | Handled by |
|------|-----------|
| Understand a natural-language description | LLM (or keyword fallback) |
| Stochastic sampling, event scheduling, scale | Simulus engine |
| Reproducible, ground-truth metrics & traces | Simulus engine |
| Tool discovery, multi-turn context, composability | MCP |

MCP (rather than a bespoke API) is used because clients such as Claude and Cursor
speak it natively, tools are schema-discoverable, conversation state is built in,
and the simulation engine behind the protocol is interchangeable.

## Three-level template taxonomy

1. **Primitives** ([`mcp_des/primitives.py`](../mcp_des/primitives.py)) —
   fundamental building blocks: `EntityGenerator`, `ResourcePool`, `Store`,
   `EventScheduler`, plus entity-flow plumbing (`EntityPort`, `Bridge`).
2. **Composites** ([`mcp_des/composites.py`](../mcp_des/composites.py)) —
   validated configurations of primitives: `GGcQueue`/`MMcQueue`,
   `InventorySystem`, `AssemblyStation`, `ForkJoin`, `BatchProcess`,
   `JobRouter`, `Sequencer`, `LoadBalancer`. Composite metrics are checked
   against analytical results (e.g. M/M/c) in the test suite.
3. **Domain models** — application-specific compositions assembled from the
   above (see [`examples/`](../examples) and [`models/`](../models)).

## Components

| Component | File | Role |
|-----------|------|------|
| MCP server (primary) | [`mcp_des_server.py`](../mcp_des_server.py) | FastMCP/stdio server exposing `generate_model`, `run_simulation`, `explain_results`, `list_examples` |
| MCP server (prebuilt models) | [`server.py`](../server.py) | Runs the four prebuilt domain models with trace querying and scenario comparison |
| Dynamic generator | [`mcp_des/dynamic_generator.py`](../mcp_des/dynamic_generator.py) | Builds and validates new templates from a description; maintains the template registry |
| Composer | [`mcp_des/composer.py`](../mcp_des/composer.py) | Composes templates into systems; validates for deadlocks, contention, data-flow compatibility, and time-scale consistency |
| LLM parser | [`mcp_des/llm_parser.py`](../mcp_des/llm_parser.py) | Provider-agnostic NL parsing (Anthropic/OpenAI/Gemini/Moonshot) with a keyword fallback |
| Structured output | [`mcp_des/structured_llm.py`](../mcp_des/structured_llm.py) | Schema-constrained parameter extraction on top of the LLM parser |
| MCP tool surface | [`mcp_des/mcp_tools.py`](../mcp_des/mcp_tools.py) | Tool implementations shared by the servers |
| HTTP bridge (optional) | [`mcp_bridge.py`](../mcp_bridge.py) | Thin HTTP front-end demonstrating the server-side LLM wiring |

## Request flow (natural language → answer)

```
description ──▶ dynamic_generator ──▶ template proposal ──▶ validation
                    │  (llm_parser or keyword fallback)        │
                    ▼                                           ▼
              template registry ◀───────────────── composer (multi-template systems)
                    │
                    ▼
        Simulus simulation run ──▶ ground-truth metrics ──▶ explain_results (NL)
```

## Reproducibility model

Two tiers, by design (see [`../reproduce/README.md`](../reproduce/README.md)):

- **Deterministic / offline** — the engine, templates, composition checks, and
  the NL→sim keyword path. Fixed seeds; identical across runs and machines.
  Verified by `selftest.py` and the `tests/` suite.
- **LLM-dependent** — the natural-language benchmark and the HEP case study.
  These call a hosted LLM (the paper used Kimi K2.5) and are therefore
  non-deterministic.
