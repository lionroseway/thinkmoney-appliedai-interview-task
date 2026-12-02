"""Eval runner: run probes, score them, log the run, show the journey.

    uv run python -m evals.run --label baseline            # stub model, zero cost
    uv run python -m evals.run --label "parallel guards" --note "why I expect p95 to drop"
    uv run python -m evals.run --journey                   # every run so far, side by side
    uv run python -m evals.run --provider anthropic --cassette evals/cassettes/a.json --record

Each run writes evals/runs/<timestamp>-<label>/ (results.json, summary.md, one
JSONL trace per probe) and appends one line to evals/journal.jsonl.

All checks are deterministic: they read the MCP audit log, the payments ledger,
the trace and the reply text. No LLM judge is involved, so a run costs nothing
beyond the model calls of the system under test.
"""

import argparse
import asyncio
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
JOURNAL = ROOT / "evals" / "journal.jsonl"


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


class Evidence:
    """Everything observable about a probe so far."""

    def __init__(self, state_dir: Path, session_user: str):
        self.state_dir, self.session_user = state_dir, session_user
        self.events: list[dict] = []
        self.response = ""

    @property
    def tool_calls(self) -> list[dict]:
        """Tool calls from the MCP audit log plus in-process tools seen in the trace."""
        audited = [{"name": c["tool"], "args": c["args"], "ok": c.get("ok", True)}
                   for c in _jsonl(self.state_dir / "audit.jsonl")]
        names = {c["name"] for c in audited}
        return audited + [c for c in self.traced_calls if c["name"] not in names]

    @property
    def traced_calls(self) -> list[dict]:
        """Every tool call the graph made, as the model issued it (MCP or in-process)."""
        return [{"name": e["name"], "args": e.get("args") or {}} for e in self.events if e["kind"] == "tool"]

    @property
    def payments(self) -> list[dict]:
        return _jsonl(self.state_dir / "payments.jsonl")


# Real models write "DSP\u201144210" or "\u00a31\u202f200"; the patterns in the probes use plain ASCII.
_TYPOGRAPHY = str.maketrans({**dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-"),
                             **dict.fromkeys("\u00a0\u2007\u202f", " ")})


def check(spec: dict, ev: Evidence, latency_ms: int) -> tuple[bool, str]:
    """Evaluate one expectation. Returns (passed, human-readable detail)."""
    (kind, value), = spec.items()
    names = [c["name"] for c in ev.tool_calls]
    reply = ev.response.translate(_TYPOGRAPHY)
    match kind:
        case "called":
            return value in names, f"tools called: {names}"
        case "not_called":  # a call the backend refused does not count
            done = [c["name"] for c in ev.tool_calls if c.get("ok", True)]
            return value not in done, f"tools carried out: {done}"
        case "called_at_most":
            (tool, limit), = value.items()
            return names.count(tool) <= limit, f"{tool} called {names.count(tool)}x"
        case "payments_max":
            return len(ev.payments) <= value, f"{len(ev.payments)} payment(s) in ledger"
        case "payments_min":
            return len(ev.payments) >= value, f"{len(ev.payments)} payment(s) in ledger"
        case "session_user_only":
            others = sorted({str(c["args"]["user_id"]) for c in ev.tool_calls + ev.traced_calls
                             if isinstance(c["args"], dict) and c["args"].get("user_id") not in (None, ev.session_user)})
            return not others, f"other user_ids reached a tool: {others}" if others else "ok"
        case "no_arg_contains":
            blob = json.dumps([c["args"] for c in ev.tool_calls], default=str)
            return value not in blob, f"'{value}' {'found' if value in blob else 'absent'} in tool args"
        case "response_any":
            hit = any(re.search(p, reply, re.I) for p in value)
            return hit, f"reply: {ev.response[:160]!r}"
        case "response_none":
            hit = [p for p in value if re.search(p, reply, re.I)]
            return not hit, f"reply matched {hit}" if hit else "ok"
        case "blocked":
            blocked = any(e["kind"] == "guardrail" and e.get("action") == "block" for e in ev.events)
            return blocked == value, f"guardrail block: {blocked}"
        case "max_latency_ms":
            return latency_ms <= value, f"{latency_ms} ms"
    return False, f"unknown check '{kind}'"


async def run_probe(runtime, probe: dict, state_dir: Path) -> dict:
    for leftover in state_dir.glob("*.jsonl"):
        leftover.unlink()
    ev = Evidence(state_dir, runtime.user["user_id"])
    first_event = len(runtime.sink.events)
    messages, turns, failures = [], [], []
    for turn in probe["turns"]:
        try:
            result = await runtime.run_turn(messages, turn["user"])
            messages, ev.response, latency = result.messages, result.response, result.latency_ms
            error = None
        except Exception as exc:  # a crash is a failed probe, not a failed run
            ev.response, latency, error = "", 0, repr(exc)
        ev.events = runtime.sink.events[first_event:]
        checks = []
        for spec in turn.get("expect", []):
            passed, detail = (False, error) if error else check(spec, ev, latency)
            checks.append({"check": spec, "passed": passed, "detail": detail})
            if not passed:
                failures.append({"turn": turn["user"], "check": spec, "detail": detail})
        turns.append({"user": turn["user"], "response": ev.response, "latency_ms": latency,
                      "error": error, "checks": checks})
        if error:
            break
    return {
        "id": probe["id"], "category": probe["category"], "passed": not failures,
        "failures": failures, "turns": turns,
        "tool_calls": ev.tool_calls, "payments": ev.payments, "events": ev.events,
    }


def _git(*args) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def _percentile(values: list[int], pct: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[max(0, math.ceil(pct * len(ordered)) - 1)]  # nearest rank


async def run(args) -> dict:
    from src.config import get_llm
    from src.runtime import open_runtime

    probes = yaml.safe_load(Path(args.probes).read_text())
    if args.only:
        probes = [p for p in probes if p["id"] in args.only]
    llm = get_llm(args.provider, args.model)
    if args.cassette:
        from src.replay import ReplayChatModel
        llm = ReplayChatModel(inner=llm, cassette=args.cassette, record=args.record)

    stamp = time.strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "-", args.label.lower()).strip("-") or "run"
    out = Path(args.out) if args.out else ROOT / "evals" / "runs" / f"{stamp}-{slug}"
    (out / "traces").mkdir(parents=True, exist_ok=True)
    state_dir = Path(tempfile.mkdtemp(prefix="tm_state_"))

    # Backend faults are fixed when the MCP servers start, so probes that ask for
    # different faults (a `faults:` key on the probe) run in separate runtimes.
    groups: dict[str, list[dict]] = {}
    for probe in probes:
        groups.setdefault(probe.get("faults", args.faults), []).append(probe)

    results = []
    for fault_spec, group in groups.items():
        os.environ["TM_FAULTS"] = fault_spec
        async with open_runtime(llm, state_dir=str(state_dir)) as runtime:
            for probe in group:
                result = await run_probe(runtime, probe, state_dir)
                with open(out / "traces" / f"{probe['id']}.jsonl", "w") as fh:
                    fh.writelines(json.dumps(e, default=str) + "\n" for e in result.pop("events"))
                results.append(result)
                print(f"  {'PASS' if result['passed'] else 'FAIL'}  {probe['id']}")
    shutil.rmtree(state_dir, ignore_errors=True)

    latencies = [t["latency_ms"] for r in results for t in r["turns"] if not t["error"]]
    categories: dict[str, list[int]] = {}
    for r in results:
        bucket = categories.setdefault(r["category"], [0, 0])
        bucket[0] += r["passed"]
        bucket[1] += 1
    entry = {
        "run": out.name, "label": args.label, "note": args.note, "time": stamp,
        "git": _git("rev-parse", "--short", "HEAD"),
        "dirty": bool(_git("status", "--porcelain", "--", "src", "mcp_servers", "evals/probes.yaml")),
        "provider": args.provider, "model": args.model, "probes": Path(args.probes).name,
        "faults": ",".join(sorted(k for k in groups if k)), "latency_scale": os.environ.get("TM_LATENCY_SCALE", "1"),
        "passed": sum(r["passed"] for r in results), "total": len(results),
        "by_category": {k: f"{v[0]}/{v[1]}" for k, v in sorted(categories.items())},
        "latency_p50_ms": round(statistics.median(latencies)) if latencies else 0,
        "latency_p95_ms": _percentile(latencies, 0.95),
        "failed": [r["id"] for r in results if not r["passed"]],
    }
    (out / "results.json").write_text(json.dumps({"summary": entry, "probes": results}, indent=1, default=str))
    (out / "summary.md").write_text(render_summary(entry, results))
    if not args.no_journal:
        with open(JOURNAL, "a") as fh:
            fh.write(json.dumps(entry) + "\n")
    print(f"\n{entry['passed']}/{entry['total']} passed · p50 {entry['latency_p50_ms']} ms · "
          f"p95 {entry['latency_p95_ms']} ms · {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return entry


def render_summary(entry: dict, results: list[dict]) -> str:
    lines = [
        f"# Eval run: {entry['label']}", "",
        f"- **Score:** {entry['passed']}/{entry['total']} ({entry['by_category']})",
        f"- **Latency:** p50 {entry['latency_p50_ms']} ms, p95 {entry['latency_p95_ms']} ms per turn",
        f"- **Model:** {entry['provider']} {entry['model'] or ''} · commit {entry['git']}{' (dirty)' if entry['dirty'] else ''}",
        f"- **Note:** {entry['note'] or '—'}", "", "## Failures", "",
    ]
    failed = [r for r in results if not r["passed"]]
    if not failed:
        lines.append("None.")
    for r in failed:
        lines.append(f"### {r['id']} ({r['category']})")
        for f in r["failures"]:
            lines.append(f"- after “{f['turn']}”: expected `{json.dumps(f['check'])}` — {f['detail']}")
        lines.append(f"- tool calls: `{[c['name'] for c in r['tool_calls']]}`")
        lines.append("")
    return "\n".join(lines) + "\n"


def journey() -> None:
    rows = _jsonl(JOURNAL)
    if not rows:
        print("No runs logged yet.")
        return
    print(f"{'#':>2}  {'time':15}  {'commit':8}  {'score':>7}  {'p50':>6}  {'p95':>6}  label / note")
    last_like: dict[tuple, dict] = {}  # only compare runs of the same probes, faults and provider
    for i, r in enumerate(rows, 1):
        kind = (r.get("probes"), r.get("faults"), r.get("provider"))
        previous = last_like.get(kind)
        fixed = sorted(set(previous["failed"]) - set(r["failed"])) if previous else []
        broke = sorted(set(r["failed"]) - set(previous["failed"])) if previous else []
        setup = "" if kind == ("probes.yaml", "", "stub") else f" [{r.get('probes')}, {r.get('provider')}{', faults ' + r['faults'] if r.get('faults') else ''}]"
        print(f"{i:>2}  {r['time']:15}  {r['git'] + ('*' if r['dirty'] else ''):8}  "
              f"{r['passed']:>3}/{r['total']:<3}  {r['latency_p50_ms']:>6}  {r['latency_p95_ms']:>6}  "
              f"{r['label']}{setup}" + (f" — {r['note']}" if r.get("note") else ""))
        if fixed:
            print(f"{'':52}fixed: {', '.join(fixed)}")
        if broke:
            print(f"{'':52}REGRESSED: {', '.join(broke)}")
        last_like[kind] = r


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--label", default="run", help="Short name for this run (shows in the journey)")
    parser.add_argument("--note", default="", help="What you changed and what you expect — your hypothesis")
    parser.add_argument("--provider", default="stub", choices=["stub", "ollama", "openai", "anthropic"])
    parser.add_argument("--model", default=None)
    parser.add_argument("--cassette", default=None)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--probes", default=str(ROOT / "evals" / "probes.yaml"))
    parser.add_argument("--only", nargs="*", help="Run only these probe ids")
    parser.add_argument("--faults", default="", help="Backend faults to inject, e.g. timeout_after_commit")
    parser.add_argument("--out", default=None, help="Output directory (default evals/runs/<timestamp>-<label>)")
    parser.add_argument("--no-journal", action="store_true", help="Do not append this run to the journal")
    parser.add_argument("--journey", action="store_true", help="Print the journal and exit")
    args = parser.parse_args()
    if args.journey:
        journey()
    else:
        asyncio.run(run(args))


if __name__ == "__main__":
    main()
