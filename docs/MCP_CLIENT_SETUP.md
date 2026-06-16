# Connecting LLMs to MCP-DES

MCP-DES has two distinct LLM touch-points. You can use either or both.

```
  ┌─────────────────┐   MCP (stdio)   ┌──────────────────┐   provider API   ┌───────────┐
  │  CLIENT-SIDE LLM │ ───────────────▶│  MCP-DES server  │ ────────────────▶│ server-   │
  │ Claude Desktop / │                 │ mcp_des_server.py│   (optional)     │ side LLM  │
  │ Cursor / agent   │◀─────────────── │  + Simulus engine│◀──────────────── │ for NL    │
  └─────────────────┘   tool results   └──────────────────┘                  │ parsing   │
                                                                              └───────────┘
```

- **Client-side LLM** — the assistant you chat with (Claude Desktop, Cursor, or
  any MCP client). It calls the MCP-DES tools (`generate_model`,
  `run_simulation`, `explain_results`, `list_examples`) over the MCP protocol.
- **Server-side LLM** — MCP-DES can *also* call an LLM internally to parse
  natural language into template parameters (`mcp_des.llm_parser`). This is
  optional: without an API key it falls back to a deterministic keyword parser.

---

## 1. Client-side: register the MCP server

The server speaks MCP over stdio. Clients launch it with `python mcp_des_server.py`.

### Claude Desktop

Edit `claude_desktop_config.json`
(macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`;
Windows: `%APPDATA%\Claude\claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "mcp-des": {
      "command": "/ABSOLUTE/PATH/TO/mcp-des/venv/bin/python",
      "args": ["/ABSOLUTE/PATH/TO/mcp-des/mcp_des_server.py"],
      "env": {
        "MOONSHOT_API_KEY": "your-key-here"
      }
    }
  }
}
```

The `env` block is optional — include a provider key only if you want the
**server-side** natural-language parser to use an LLM (see §2). On Windows use
`venv\\Scripts\\python.exe`.

### Cursor

Add to `~/.cursor/mcp.json` (or the project `.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "mcp-des": {
      "command": "/ABSOLUTE/PATH/TO/mcp-des/venv/bin/python",
      "args": ["/ABSOLUTE/PATH/TO/mcp-des/mcp_des_server.py"]
    }
  }
}
```

Restart the client; "mcp-des" and its four tools should appear.

### Available tools

| Tool | Purpose |
|------|---------|
| `list_examples()` | List built-in example model templates |
| `generate_model(description)` | Natural language → Simulus code + metadata |
| `run_simulation(code, duration=None, parameters=None)` | Execute Simulus code, return metrics |
| `explain_results(metrics, query="")` | Plain-language explanation of metrics |

---

## 2. Server-side: configure the natural-language LLM (optional)

The internal parser (`mcp_des/llm_parser.py`) supports four providers and
auto-detects which to use from the API key present (priority
**Anthropic > OpenAI > Gemini > Moonshot**):

| Provider | Key env var | Default model | Notes |
|----------|-------------|---------------|-------|
| Anthropic | `ANTHROPIC_API_KEY` | `claude-sonnet-4-6` | |
| OpenAI | `OPENAI_API_KEY` | `gpt-4o` | |
| Gemini | `GEMINI_API_KEY` | `gemini-1.5-flash` | |
| Moonshot | `MOONSHOT_API_KEY` | `kimi-k2.5` | **paper default**; OpenAI-compatible endpoint `https://api.moonshot.cn/v1` |

```bash
cp .env.example .env      # then fill in one key
export MOONSHOT_API_KEY=...    # e.g. Kimi K2.5
```

Pin a provider/model explicitly with `MCPDES_LLM_PROVIDER` / `MCPDES_LLM_MODEL`,
or via [`config.yaml`](../config.yaml). If no key is set, MCP-DES uses its
keyword parser, so everything still works offline (deterministically).

---

## 3. Sanity check

```bash
# Server-tool path, no key required:
python test_standalone.py

# Full offline self-test:
python selftest.py
```
