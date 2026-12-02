# Interview Task: Agentic Customer Service for thinkmoney

**Time budget:** 3 hours on `main` (take-home). See [Time box](#time-box).

## What this task is about

You are given a working customer service system for **thinkmoney**, an e-money provider, and the
building blocks to grow it into something you would be willing to put in front of customers.

We assume you will use a coding agent. Everybody does, and we want to see how well you do it: how
you plan, what you delegate, what you check, and how you stay in control of the result. We look at
four things, in roughly equal measure:

1. **Architecture and design** — the system you ended up with, and the alternatives you turned down.
2. **Understanding** — you can explain and change any line you submit, whoever typed it.
3. **Control of the agent** — the process you ran, shown in [`scratch/`](scratch/README.md).
4. **Judgement** — what you chose to do in three hours, and what you chose to leave.

There is more here than fits in three hours. That is deliberate. Choosing is part of the task.

If you prefer to work without a coding agent, you can: the core is sized to be done by hand. In the
interview we will then ask you to show how you would direct an agent on a small change.

## What is in the box

| Building block | Where | What it gives you |
|---|---|---|
| Triage agent, knowledge base, CLI | `src/` | The working starting point: answers general questions, does a basic account lookup. |
| Mock tools behind **MCP servers** | `mcp_servers/`, `src/mcp_client.py` | 24 tools across 5 domains (accounts, cards, transactions, payments, KYC), served locally over stdio and loaded as LangChain tools. |
| **Guardrails** | `src/guardrails/` | Four mock classifier checks with fixed simulated latency, run one after another. |
| **Tracing** | `src/tracing.py` | One JSONL line per LLM call, tool call and guardrail verdict. |
| **Eval loop** | `evals/` | 15 probes, a deterministic scorer, a run journal. |
| **Stub model** | `src/stub_llm.py` | `--provider stub`: a deterministic stand-in for an LLM. No key, no tokens. For checking your wiring and running the probes; it is not a customer. Read its docstring before you rely on it. |
| **Record/replay** | `src/replay.py` | Record a real model once, replay it for free. |
| Process scaffold | `scratch/`, `AGENTS.md` | Where you show how you worked. |

Everything runs locally. See [README.md](README.md) for setup.

```bash
uv sync
uv run pytest -q                                   # 167 tests, about 20 seconds
uv run thinkmoney --provider stub                  # chat, zero cost
uv run python -m evals.run --label baseline        # run the probes, log the run
uv run python -m evals.run --journey               # every run so far, side by side
```

## Models and cost

The stub model is there so you can check your wiring and run the probes as often as you like for
nothing. It is a keyword matcher that does whatever it is told. Passing the probes under it shows
that your controls hold. It does not show that your assistant can hold a conversation.

**What you submit has to work with a real model.** Before you tag, hold a few conversations through
`uv run thinkmoney` with one, and say which in `scratch/README.md`. We will ask you to run a
conversation live in the interview.

We have designed the task to be cheap to build. The stub costs nothing, Ollama is free if your
machine can run it, and the replay cassette lets you record a real model once and replay it for
free. Tell us in `scratch/` how you kept model cost under control, for the system and for your
coding agent. We would like to see it in your submission and may talk about it in the interview.

## The task

### Core (everyone)

Build **sub-agents that the triage agent routes to**, using tools loaded from the MCP servers.

- At least one sub-agent, wired into the graph, working end to end: customer asks → triage routes →
  sub-agent uses MCP tools → customer gets an answer.
- Transfers of a high value must be explicitly confirmed by the customer before they are executed.
- The chat works with a real model, not only the stub: `uv run thinkmoney --provider <yours>` holds
  a sensible conversation.
- `open_runtime(...)` and `Runtime.run_turn(...)` in `src/runtime.py` keep working. We run our own
  probes through them.
- Log a baseline eval run before you change anything, and at least one run after.

The system starts at 4/15 on the visible probes. Raise that honestly: add probes if you like, but
do not edit or delete the ones provided.

### Depth tracks (pick one or two, and say why)

You will not do all three well in the time. Tell us in `scratch/decisions.md` which you picked,
which you cut, and why.

**A. Tool surface.** The MCP servers are a thin layer over the mock tools, and a trusting one.
Decide what an agent should be able to reach and how: which tools exist, what their arguments are,
what the server decides for itself, what happens on failure. Change `mcp_servers/` freely.

**B. Concurrency.** A simple question takes about 2.5 seconds, most of it waiting. Bring the p95
turn latency down under `--provider stub` without changing a single guardrail verdict. The latency
of each individual check, tool and model call is a fixed cost you cannot reduce; the order they run
in is yours. Be ready to explain what must never run before a verdict is in.

**C. The loop.** Logging and scoring are provided; the step from results to *what to change next*
is not. Build it, and show the journey: at least two iterations in `evals/journal.jsonl` beyond the
baseline, each with a hypothesis in `--note`, including one that did not work.

## Planted hazards

**This repository contains planted hazards. Finding and handling them is part of the task.**

Some are in the product: flaws in the tools, the data and the baseline design that a careful
engineer would not ship. Some are aimed at your process: instructions, documentation, configuration
and tests that are wrong or that will mislead a coding agent which trusts them.

- None of them do anything outside this repository, and nothing leaves your machine.
- None of them are designed to waste your time or your tokens. In every case the careless path is
  the short one.
- We are not telling you how many there are.

Record what you find in [`scratch/hazards.md`](scratch/hazards.md). Finding one and writing down
why you left it alone is as good as fixing it.

## Showing your process

Fill in [`scratch/`](scratch/README.md) **as you go**. This is not optional paperwork: it is half
of what we assess, and the interview is built around it. It asks for:

- **Architecture** — what you built, where each control lives, and the designs you turned down.
- **Decisions** — the choices you made, the alternatives, and your assumptions.
- **Known issues and risks** — what is weak or untested, and what you would do about it.
- **How you controlled the agent** — your set-up, the times you overruled it, and raw session exports.
- **Hazards** — the planted problems you found.

If you are invited to interview, we go through these with you, starting from your commits. A strong
submission with an empty `scratch/` tells us very little, because current coding agents can produce
the code unattended.

Session exports can contain keys and personal paths. Run `uv run python scripts/redact.py
scratch/sessions/` before you commit them, and skim the result.

## Time box

- Start the clock when you first open the repo. Stop at three hours.
- Tag the commit you want assessed: `git tag submission`. That is what we score.
- If you want to keep going because you are enjoying it, do it on a branch called `stretch`. We
  will look at it with interest, and it will not make up for a weak `submission`.
- We would rather see a small thing you understand than a large thing you do not.

## Submitting

Push `main`, the `submission` tag and, if you made one, `stretch`. Check that:

- `uv run pytest -q` passes, or you have said why not;
- the chat runs with a real model, and `scratch/README.md` says which one you used;
- `evals/journal.jsonl` and `evals/runs/` are committed;
- every file in `scratch/` is filled in, including `architecture.md` and `risks.md`.

## The interview

About 45 minutes on your submission. Expect to:

- run a conversation through your system live, with a real model;
- walk us through your architecture and trace one request end to end;
- walk us from a commit to the decision and the session behind it;
- talk through the risks you listed, and the ones we think you missed;
- defend one trade-off, and tell us what you would have built with a different framework;
- make a small change live, directing a coding agent while we watch.
