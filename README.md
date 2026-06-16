# MCP-DES: Model Context Protocol for Discrete-Event Simulation

[![tests](https://img.shields.io/badge/tests-161%20passing-brightgreen)](tests/)
[![python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

MCP-DES bridges natural language and discrete-event simulation (DES) through the
**Model Context Protocol (MCP)**, letting domain experts build, run, and
interpret simulations conversationally. Large language models handle the
language; the **Simulus** engine runs the ground-truth simulation.

This is the companion code for the paper *“MCP-DES: Bridging Natural Language and
Discrete-Event Simulation via Model Context Protocol”* (Winter Simulation
Conference 2026). See [Reproducing the paper](#reproducing-the-paper).

## Why MCP + Simulus

LLMs are great at turning plain English into structured intent, but they cannot
*execute* a stochastic simulation — no stateful clock, no proper random
sampling, no tracking thousands of entities. MCP-DES keeps the LLM on the
language side and delegates execution to Simulus, meeting over MCP so that
clients like Claude and Cursor can drive it natively. See
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Install & verify (one step)

```bash
git clone https://github.com/liuxfiu/mcp-des.git
cd mcp-des
./install.sh          # creates venv, installs, runs the offline self-test
```

`install.sh` ends by running [`selftest.py`](selftest.py), which must report
**Tier 1: ALL PASS**. No API key is needed for this.

<details>
<summary>Manual install (or Windows)</summary>

```bash
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -e ".[dev,llm]"
python selftest.py
```
</details>

## Quick start

### A. Pure Python — simulate directly

```python
import random, simulus
from mcp_des import MMcQueue

random.seed(42)
sim = simulus.simulator()
clinic = MMcQueue(sim, "clinic", arrival_rate=3.0, service_rate=2.0, c=2,
                  max_entities=10000)
sim.run()
print(clinic.theoretical_metrics())   # {'rho': 0.75, 'L': ..., 'Wq': ...}
```

### B. Natural language → Simulus code

```python
from mcp_des import generate_template_from_description

result = generate_template_from_description(
    "A coffee shop with 2 baristas; customers arrive every 2 minutes; "
    "service takes 3 minutes."
)
print(result["success"], result["proposal"]["name"])
print(result["proposal"]["code"])     # generated, runnable Simulus code
```

This works offline using the keyword parser; with an LLM key set it uses the LLM
(see [LLM setup](#connecting-llms)).

### C. The MCP tool path (what a client calls)

```python
import json, mcp_des_server as srv

gen = json.loads(srv.generate_model("A bank with 3 tellers; ~40 customers/hour."))
run = json.loads(srv.run_simulation(gen["code"]))
print(run["metrics"])
```

### D. Compose multiple templates

```python
from mcp_des import compose_models

composition = compose_models(
    template_names=["ED", "OR", "Pharmacy"],
    connections=[{"source": "ED", "target": "OR"},
                 {"source": "OR", "target": "Pharmacy"}],
    shared_resources=[{"name": "nurses", "capacity": 10,
                       "shared_by": ["ED", "OR"]}],
)
```

## Connecting LLMs

MCP-DES has two LLM touch-points — full guide in
[docs/MCP_CLIENT_SETUP.md](docs/MCP_CLIENT_SETUP.md):

1. **Client-side** — register `mcp_des_server.py` with Claude Desktop, Cursor,
   or any MCP client; the assistant then calls `generate_model`,
   `run_simulation`, `explain_results`, `list_examples`.
2. **Server-side (optional)** — MCP-DES can call an LLM internally to parse
   natural language. Set one key; the provider is auto-detected (priority
   Anthropic > OpenAI > Gemini > Moonshot). Without a key it uses a deterministic
   keyword parser.

| Provider | Key | Default model |
|----------|-----|---------------|
| Anthropic | `ANTHROPIC_API_KEY` | `claude-sonnet-4-6` |
| OpenAI | `OPENAI_API_KEY` | `gpt-4o` |
| Gemini | `GEMINI_API_KEY` | `gemini-1.5-flash` |
| Moonshot | `MOONSHOT_API_KEY` | `kimi-k2.5` (**paper default**) |

```bash
cp .env.example .env      # then fill in one key
```

## Reproducing the paper

Reproducibility comes in two tiers (details in
[reproduce/README.md](reproduce/README.md)):

| Tier | What | Needs LLM key? | Deterministic? |
|------|------|:--------------:|:--------------:|
| **1 — offline** | engine + library correctness (161 tests, M/M/c vs theory, NL→sim) | No | **Yes** |
| **2 — LLM** | NL benchmark (14 cases) + HEP hospital case study (paper §5) | Yes | No |

```bash
python selftest.py              # Tier 1 (offline, always reproducible)
python selftest.py --with-llm   # + Tier 2 if an API key is set

# Tier 2 individually:
export MOONSHOT_API_KEY=...      # kimi-k2.5 (paper default)
python reproduce/run_benchmark.py
python reproduce/hep_case_study/hep_experiment_script.py
```

Tier-2 numbers depend on the hosted LLM and its version, so treat the paper’s
LLM-tier results as “obtained with Kimi K2.5,” not a bit-for-bit target. The
deterministic Tier-1 results reproduce exactly.

## Testing

```bash
pytest tests/ -v                       # full suite
pytest tests/ --cov=mcp_des            # with coverage
```

| Category | File | Notes |
|----------|------|-------|
| Primitives | `test_primitives.py` | generators, resources, stores |
| Composites | `test_composites.py`, `test_new_composites.py` | validated vs analytical models |
| Data flow | `test_data_flow.py` | entity passing between templates |
| Composition | `test_composition.py` | deadlock/contention/time-scale checks |
| Dynamic generation | `test_dynamic.py` | NL → template |
| Integration | `test_integration.py` | end-to-end NL → simulation |
| Time scales | `test_time_scales.py` | unit conversion |
| LLM parser | `test_llm_parser.py` | **skipped without an API key** |

Current status: **161 passing, 9 skipped** (the skipped tests need a live LLM
key). CI runs the offline tier on Python 3.10–3.12 across Linux and macOS — see
[`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Project layout

```
mcp_des/           core library (primitives, composites, composer, generator, llm_parser)
mcp_des_server.py  primary MCP server (generate_model/run_simulation/explain_results/list_examples)
server.py          MCP server for the prebuilt domain models
examples/          runnable example applications
models/            prebuilt domain models
tests/             test suite (161 passing)
reproduce/         paper-reproduction harness (benchmark + HEP case study)
docs/              architecture and MCP client setup
selftest.py        tiered self-test          install.sh   one-step installer
```

## Citation

See [CITATION.cff](CITATION.cff).

```bibtex
@inproceedings{mcpdes2026,
  author    = {Liu, Jason},
  title     = {MCP-DES: Bridging Natural Language and Discrete-Event Simulation via Model Context Protocol},
  booktitle = {Proceedings of the 2026 Winter Simulation Conference},
  year      = {2026},
  publisher = {IEEE}
}
```

## License

MIT — see [LICENSE](LICENSE).

**AI assistance disclosure:** this research employed AI tools for design
exploration, implementation support, and writing assistance. Core research
ideas, architectural decisions, and validation methodology are the author’s work.
```
