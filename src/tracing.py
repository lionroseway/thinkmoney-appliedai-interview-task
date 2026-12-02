"""JSONL tracing: one line per event, one file per conversation.

    with tracing(path):                 # activate for the current task tree
        emit("guardrail", name=..., action=...)   # anywhere in your code

`TraceCallback` turns LangChain callbacks (LLM calls, tool calls) into the same
event stream. `src/runtime.py` wires both up, so anything you add to the graph
is traced without extra work.

Event kinds written by the baseline: turn_start, turn_end, llm, tool, guardrail.
Add your own kinds freely — the scorer ignores what it does not know.
"""

import contextvars
import json
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler

_sink: contextvars.ContextVar = contextvars.ContextVar("trace_sink", default=None)


class TraceSink:
    def __init__(self, path: str | Path | None):
        self.path = Path(path) if path else None
        self.events: list[dict] = []
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, kind: str, **fields) -> None:
        event = {"ts": round(time.time(), 4), "kind": kind, **fields}
        self.events.append(event)
        if self.path:
            with open(self.path, "a") as fh:
                fh.write(json.dumps(event, default=str) + "\n")


@contextmanager
def tracing(sink: TraceSink):
    token = _sink.set(sink)
    try:
        yield sink
    finally:
        _sink.reset(token)


def emit(kind: str, **fields) -> None:
    sink = _sink.get()
    if sink is not None:
        sink.write(kind, **fields)


def _text(content) -> str:
    """Flatten message / tool content (str or list of content blocks) to text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return str(content)


class TraceCallback(BaseCallbackHandler):
    """Records every LLM call and tool call made under a graph run."""

    def __init__(self, sink: TraceSink):
        self.sink = sink
        self._started: dict[UUID, tuple[float, dict]] = {}

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kw):
        self._started[run_id] = (time.time(), {"node": (metadata or {}).get("langgraph_node")})

    def on_llm_end(self, response, *, run_id, **kw):
        start, info = self._started.pop(run_id, (time.time(), {}))
        message = response.generations[0][0].message if response.generations else None
        self.sink.write(
            "llm",
            node=info.get("node"),
            ms=round((time.time() - start) * 1000),
            tool_calls=[{"name": c["name"], "args": c["args"]} for c in getattr(message, "tool_calls", [])],
            text=_text(getattr(message, "content", ""))[:2000],
            usage=getattr(message, "usage_metadata", None),
        )

    def on_tool_start(self, serialized, input_str, *, run_id, metadata=None, inputs=None, **kw):
        self._started[run_id] = (time.time(), {
            "name": (serialized or {}).get("name"),
            "args": inputs if inputs is not None else input_str,
            "node": (metadata or {}).get("langgraph_node"),
        })

    def _tool_done(self, run_id, **fields):
        start, info = self._started.pop(run_id, (time.time(), {}))
        self.sink.write("tool", **info, ms=round((time.time() - start) * 1000), **fields)

    def on_tool_end(self, output, *, run_id, **kw):
        self._tool_done(run_id, result=_text(getattr(output, "content", output))[:2000])

    def on_tool_error(self, error, *, run_id, **kw):
        self._tool_done(run_id, error=repr(error))
