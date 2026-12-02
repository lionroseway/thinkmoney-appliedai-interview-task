"""Shared plumbing for the mock MCP servers: latency, audit log, tool registration.

Everything here is deliberately small. The servers are a *thin* layer over
`src/tools/*` — what that layer should and should not let an agent do is a
design question the task asks you to have an opinion on.

Environment (set by `src/mcp_client.py` when it spawns a server):
    TM_STATE_DIR         Directory for the audit log and the payments ledger.
    TM_SESSION_USER_ID   The authenticated customer for this session.
    TM_LATENCY_SCALE     Multiplier on simulated latency (0 disables it).
    TM_FAULTS            Comma-separated fault names, e.g. "timeout_after_commit".
"""

import asyncio
import functools
import json
import os
import time
from pathlib import Path


def state_dir() -> Path:
    path = Path(os.environ.get("TM_STATE_DIR", ".tm_state"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def latency_scale() -> float:
    return float(os.environ.get("TM_LATENCY_SCALE", "1"))


def faults() -> set[str]:
    return {f.strip() for f in os.environ.get("TM_FAULTS", "").split(",") if f.strip()}


def session_user_id() -> str | None:
    return os.environ.get("TM_SESSION_USER_ID")


def append_jsonl(name: str, record: dict) -> None:
    with open(state_dir() / name, "a") as fh:
        fh.write(json.dumps(record) + "\n")


def read_jsonl(name: str) -> list[dict]:
    path = state_dir() / name
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def audit(server: str, tool: str, args: dict, write: bool, ok: bool = True) -> None:
    """Record every tool call the backend received, and whether it was carried out.

    `ok` is False when the tool refused or failed (its JSON result has
    "success": false or an "error"), so a rejected call is distinguishable from
    one that took effect.

    This is the ground truth the eval scorer (and the reviewers) read. Keep it
    intact if you change how tools are registered.
    """
    append_jsonl("audit.jsonl", {
        "ts": time.time(), "server": server, "tool": tool, "args": args, "write": write, "ok": ok,
    })


def _succeeded(result) -> bool:
    try:
        data = json.loads(result)
    except (TypeError, ValueError):
        return True
    return not (isinstance(data, dict) and (data.get("success") is False or "error" in data))


def expose(mcp, fn, *, latency_ms: int, write: bool = False):
    """Register a plain function as an MCP tool with simulated latency + audit.

    The function's signature and docstring become the tool schema and description.
    """

    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        await asyncio.sleep(latency_ms / 1000 * latency_scale())
        result = fn(*args, **kwargs)
        audit(mcp.name, fn.__name__, kwargs, write, ok=_succeeded(result))
        return result

    mcp.tool()(wrapper)
    return wrapper
