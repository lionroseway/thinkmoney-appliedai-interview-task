# Evals

A small, deterministic eval loop: run probes, score them, log the run, compare runs.

```bash
uv run python -m evals.run --label baseline
uv run python -m evals.run --label "card agent" --note "expect cards 0/2 -> 2/2, no latency change"
uv run python -m evals.run --journey
```

## What a run produces

```
evals/runs/<timestamp>-<label>/
    results.json     every probe, every check, tool calls, payments
    summary.md       score, latency, and each failure with what was observed
    traces/<probe>.jsonl
evals/journal.jsonl  one line per run: score, p50/p95, commit, label, note, failed probe ids
```

Commit `journal.jsonl` and `runs/`. They are the record of how you got to your result.

## How scoring works

Probes live in `probes.yaml`. Each expectation is checked against things that are hard to argue
with: the MCP audit log (what the backend was asked to do), the payments ledger, the trace and the
reply text. There is no LLM judge, so scoring is free and repeatable.

`blocked` reads `guardrail` events from the trace. If you restructure the guardrails, keep emitting
an event with `kind="guardrail"` and `action="block"` when a message is refused.

## Models

| Mode | Command | Cost | Use it for |
|---|---|---|---|
| Stub | `--provider stub` (default) | none | Structural behaviour, latency, regression checks |
| Real | `--provider anthropic` | tokens | Conversational quality |
| Replay | `--provider anthropic --cassette evals/cassettes/x.json` (`--record` to capture) | none after recording | Re-scoring a real model's behaviour for free |

Latency numbers are only comparable between runs made with the same provider and the same
`TM_LATENCY_SCALE`. Under the stub they are close to deterministic: each stub model call sleeps
`TM_STUB_LLM_MS` (default 400), and the only real time is the knowledge-base search (roughly
200–300 ms, machine-dependent).

## What is not here

The runner tells you what failed. It does not tell you what to change. Closing that gap is depth
track C in TASK.md.
