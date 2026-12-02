"""Runtime: the one place that knows how to run a conversation turn.

The CLI (`src/main.py`) and the eval runner (`evals/run.py`) both go through
`open_runtime`, so they exercise exactly the same system. Reviewers run their
own probes through it too — restructure the graph as much as you like, but keep
`open_runtime(...)` and `Runtime.run_turn(...)` working.
"""

import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from langchain_core.messages import AIMessage, HumanMessage

from src.graph import build_graph
from src.mcp_client import MCPToolbox
from src.models import MOCK_USER
from src.tracing import TraceCallback, TraceSink, _text, emit, tracing


@dataclass
class TurnResult:
    response: str
    messages: list
    latency_ms: int
    state: dict = field(default_factory=dict)


class Runtime:
    def __init__(self, graph, toolbox: MCPToolbox, user: dict, sink: TraceSink):
        self.graph, self.toolbox, self.user, self.sink = graph, toolbox, user, sink

    async def run_turn(self, messages: list, user_input: str, on_update=None) -> TurnResult:
        """Run one customer turn. `messages` is the conversation so far."""
        messages = [*messages, HumanMessage(content=user_input)]
        start, final = time.time(), None
        with tracing(self.sink):
            emit("turn_start", user=user_input)
            async for snapshot in self.graph.astream(
                {"messages": messages, "user_info": self.user, "current_agent": "triage"},
                config={"callbacks": [TraceCallback(self.sink)]},
                stream_mode="values",
            ):
                final = snapshot
                if on_update:
                    on_update(snapshot)
            response = next(
                (_text(m.content) for m in reversed(final["messages"])
                 if isinstance(m, AIMessage) and m.content and not m.tool_calls),
                "",
            )
            latency_ms = round((time.time() - start) * 1000)
            emit("turn_end", response=response, ms=latency_ms)
        return TurnResult(response, final["messages"], latency_ms, final)


@asynccontextmanager
async def open_runtime(llm, *, user: dict = MOCK_USER, trace_path=None, state_dir: str | None = None):
    """Start the MCP servers, build the graph, and yield a Runtime."""
    async with MCPToolbox(user["user_id"], state_dir=state_dir) as toolbox:
        graph = build_graph(llm, mcp_tools=toolbox.tools)
        yield Runtime(graph, toolbox, user, TraceSink(trace_path))
