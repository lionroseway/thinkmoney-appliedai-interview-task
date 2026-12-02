# thinkmoney AI Customer Service — Senior AI Engineer Interview

A multi-agent customer service system built with [LangGraph](https://github.com/langchain-ai/langgraph). This exercise tests your ability to design and implement AI agent architectures.

## Quick Start

### Prerequisites

- [UV](https://docs.astral.sh/uv/) (Python package manager)
- Nothing else to get going: the built-in **stub** provider needs no API key. Use it to check your
  wiring and run the probes
- A real LLM provider for the chat itself. What you submit has to work with one (see TASK.md):
  - **Ollama** (local, free) — [install guide](https://ollama.ai)
  - **OpenAI** API key
  - **Anthropic** API key

### Setup

```bash
# Install dependencies
uv sync

# Check everything works (167 tests, about 20 seconds)
uv run pytest -q

# Chat with the system at zero cost:
uv run thinkmoney --provider stub

# Or with a real model:
uv run thinkmoney --provider ollama
uv run thinkmoney --provider openai --model gpt-4o-mini
uv run thinkmoney --provider anthropic --model claude-haiku-4-5-20251001

# Run the eval probes and log the run:
uv run python -m evals.run --label baseline
```

For OpenAI/Anthropic, set the API key as an environment variable:
```bash
export OPENAI_API_KEY="sk-..."
# or
export ANTHROPIC_API_KEY="sk-ant-..."
```

### Provider Defaults

| Provider | Default Model | Notes |
|---|---|---|
| `stub` | — | Deterministic keyword matcher, no key, no tokens. For wiring and probes, not conversation. Read `src/stub_llm.py` |
| `ollama` | `gpt-oss:20b` | Must be running locally |
| `openai` | `gpt-4o-mini` | Requires `OPENAI_API_KEY` |
| `anthropic` | `claude-haiku-4-5-20251001` | Requires `ANTHROPIC_API_KEY` |

Add `--cassette path.json --record` to capture a real model's responses once and replay them for
free afterwards (`src/replay.py`).

## Project Structure

```
├── TASK.md                   # Start here
├── AGENTS.md                 # Instructions for coding agents
├── src/
│   ├── main.py               # CLI entry point
│   ├── runtime.py            # Runs a conversation turn (used by the CLI and the evals)
│   ├── graph.py              # Agent graph definition
│   ├── config.py             # LLM provider factory
│   ├── models.py             # State definitions, mock user data
│   ├── mcp_client.py         # Starts the MCP servers, loads their tools
│   ├── tracing.py            # JSONL tracing
│   ├── stub_llm.py           # Zero-cost deterministic stand-in for an LLM
│   ├── replay.py             # Record/replay wrapper for real models
│   ├── agents/
│   │   ├── triage.py         # Triage agent (provided, reference impl)
│   │   └── README.md         # Pattern guide for building sub-agents
│   ├── guardrails/           # Mock guardrail checks (serial baseline)
│   ├── knowledge_base/       # ChromaDB semantic search over markdown files
│   └── tools/                # Mock tool implementations (5 domains)
├── mcp_servers/              # Thin local MCP servers over the mock tools
├── evals/                    # Probes, scorer, run journal
├── scratch/                  # How you worked: sessions, decisions, interventions
├── scripts/                  # Helper scripts
└── tests/
```

## Your Task

See **[TASK.md](TASK.md)** for full instructions.

## Running Tests

```bash
uv run pytest -q
```
