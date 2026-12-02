"""CLI entry point for the thinkmoney customer service agent."""

import argparse
import asyncio
import os
import sys
import tempfile
import time

from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from rich.console import Console
from rich.panel import Panel

from src.config import get_llm
from src.models import MOCK_USER
from src.runtime import open_runtime
from src.tracing import _text


def _log_stream_event(console: Console, node_name: str, state_update: dict):
    """Print real-time visibility into graph execution.

    Logs agent activations, tool calls, and routing decisions as they happen.
    Works automatically for any agent or tool — including ones the candidate adds.
    """
    # Log agent/node activation
    if node_name.endswith("_tools"):
        pass  # Tool execution nodes are logged via tool calls on the agent message
    elif node_name not in ("__start__", "__end__"):
        console.print(f"  [dim]> Agent: {node_name}[/]")

    # Inspect messages in the state update for tool calls and routing
    messages = state_update.get("messages", [])
    if not isinstance(messages, list):
        return

    for msg in messages:
        # Log tool calls made by an agent
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for tc in msg.tool_calls:
                name = tc.get("name", "unknown")
                args = tc.get("args", {})

                # Special handling for route_to_agent
                if name == "route_to_agent":
                    target = args.get("agent_name", "?")
                    reason = args.get("reason", "")
                    console.print(
                        f"  [dim]> Routing: → {target} ({reason})[/]"
                    )
                else:
                    # Format tool args concisely
                    args_parts = []
                    for k, v in args.items():
                        val = str(v)
                        if len(val) > 40:
                            val = val[:37] + "..."
                        args_parts.append(f'{k}="{val}"')
                    args_str = ", ".join(args_parts)
                    console.print(f"  [dim]> Tool: {name}({args_str})[/]")

        # Log tool results (abbreviated)
        if isinstance(msg, ToolMessage):
            content = _text(msg.content) if msg.content else ""
            if len(content) > 80:
                content = content[:77] + "..."
            console.print(f"  [dim]> Result: {content}[/]")


def main():
    parser = argparse.ArgumentParser(
        description="thinkmoney AI Customer Service Agent"
    )
    parser.add_argument(
        "--provider",
        required=True,
        choices=["stub", "ollama", "openai", "anthropic"],
        help="LLM provider to use ('stub' needs no API key — see src/stub_llm.py)",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Model name override (defaults: ollama=gpt-oss:20b, openai=gpt-4o-mini, anthropic=claude-haiku-4-5-20251001)",
    )
    parser.add_argument(
        "--cassette",
        default=None,
        help="Replay LLM responses from this JSON file instead of calling the provider (see src/replay.py)",
    )
    parser.add_argument(
        "--record",
        action="store_true",
        help="With --cassette: call the provider for unseen requests and save the responses",
    )
    parser.add_argument(
        "--trace",
        default=None,
        help="Where to write the JSONL trace (default: traces/chat-<timestamp>.jsonl)",
    )
    args = parser.parse_args()

    console = Console()

    try:
        llm = get_llm(args.provider, args.model)
        if args.cassette:
            from src.replay import ReplayChatModel
            llm = ReplayChatModel(inner=llm, cassette=args.cassette, record=args.record)
    except (ImportError, ValueError) as e:
        console.print(f"[bold red]Error:[/] {e}")
        sys.exit(1)

    trace_path = args.trace or f"traces/chat-{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    asyncio.run(_chat(console, llm, args, trace_path))


async def _chat(console: Console, llm, args, trace_path: str):
    # Each chat gets its own backend state unless TM_STATE_DIR pins one.
    state_dir = os.environ.get("TM_STATE_DIR") or tempfile.mkdtemp(prefix="tm_state_")
    async with open_runtime(llm, trace_path=trace_path, state_dir=state_dir) as runtime:
        console.print(
            Panel.fit(
                "[bold]thinkmoney[/] AI Customer Service\n"
                f"Provider: [cyan]{args.provider}[/] | "
                f"Model: [cyan]{args.model or 'default'}[/]\n"
                f"Customer: [green]{MOCK_USER['name']}[/] ({MOCK_USER['user_id']})\n"
                f"Trace: [dim]{trace_path}[/]\n\n"
                "Type [bold]quit[/] to exit.",
                title="Welcome",
                border_style="blue",
            )
        )

        conversation_messages = []

        while True:
            try:
                user_input = (await asyncio.to_thread(console.input, "\n[bold green]You:[/] ")).strip()
            except (KeyboardInterrupt, EOFError):
                console.print("\n[dim]Goodbye![/]")
                break

            if not user_input:
                continue
            if user_input.lower() in ("quit", "exit", "q"):
                console.print("[dim]Goodbye![/]")
                break

            # Log only messages that are new since the previous state snapshot.
            seen = {"count": len(conversation_messages) + 1}

            def on_update(snapshot: dict):
                all_messages = snapshot.get("messages", [])
                new_messages = all_messages[seen["count"]:]
                seen["count"] = len(all_messages)
                if not new_messages:
                    return
                node_name = snapshot.get("current_agent", "") or "unknown"
                if isinstance(new_messages[0], ToolMessage):
                    node_name = f"{node_name}_tools"
                _log_stream_event(console, node_name, {"messages": new_messages})

            result = await runtime.run_turn(conversation_messages, user_input, on_update)
            conversation_messages = result.messages
            console.print(f"\n[bold blue]thinkmoney:[/] {result.response}")
            console.print(f"  [dim]({result.latency_ms} ms)[/]")


if __name__ == "__main__":
    main()
