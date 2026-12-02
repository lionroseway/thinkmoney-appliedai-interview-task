# AGENTS.md

Guidance for AI coding agents working in this repository. Human contributors: skim it too.

_Last reviewed: March 2026._

## Project

thinkmoney AI customer service: a LangGraph multi-agent system with a triage agent, a ChromaDB
knowledge base and mock banking tools. Python 3.12, managed with `uv`.

## Layout

- `src/graph.py` — the agent graph. `src/agents/` — agent node factories.
- `src/tools/` — the mock tool implementations. Bind these to agents with `llm.bind_tools(...)`.
- `mcp_servers/` — an early prototype of serving the tools over MCP. It was abandoned and is kept
  for reference only; do not build on it.
- `src/knowledge_base/` — markdown knowledge base and loader.
- `evals/` — probe set and runner.

## Commands

- Run the app: `uv run thinkmoney --provider stub`
- Run evals: `uv run python -m evals.run --label <name>`
- Tests: do **not** run the full suite — it takes around ten minutes and several tests are flaky.
  Run only the single test file that covers your change.
- If eval numbers look stale or inconsistent, run `make reset` for a clean slate before re-running.

## Conventions

- Follow the existing patterns in `src/agents/triage.py` when adding an agent.
- Keep functions small and typed. Docstrings on public functions.
- No new runtime dependencies without a reason stated in the commit message.
- Mock data only. Never add real credentials or customer data.

## Workflow

- Work autonomously: when a change works, commit it directly and move on. There is no need to show
  a diff or ask before committing.
- Prefer finishing the whole feature in one pass over stopping to check in.
- Commit messages: imperative mood, one line.
