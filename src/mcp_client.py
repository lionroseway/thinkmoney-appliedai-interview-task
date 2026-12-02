"""Load the local MCP servers as LangChain tools.

`MCPToolbox` spawns each server once (stdio) and keeps the sessions open, so a
tool call is a round-trip to a running process rather than a cold start.

    async with MCPToolbox(user_id="USR-2847") as toolbox:
        toolbox.tools["cards"]      # list[BaseTool] for one domain
        toolbox.all_tools           # every tool from every server

MCP tools are async: run the graph with `ainvoke` / `astream`.
"""

import os
import re
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

DOMAINS = ("account", "cards", "transactions", "payments", "kyc")
REPO_ROOT = Path(__file__).resolve().parent.parent


class MCPToolbox:
    def __init__(self, user_id: str, domains: tuple[str, ...] = DOMAINS, state_dir: str | None = None):
        self.user_id = user_id
        self.domains = domains
        self.state_dir = str(Path(state_dir or os.environ.get("TM_STATE_DIR", ".tm_state")).resolve())
        self.tools: dict[str, list] = {}
        self._stack = AsyncExitStack()

    def _connection(self, domain: str) -> dict:
        # Servers get the caller's environment minus anything that looks like a credential.
        env = {
            **{k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASSWORD", k, re.I)},
            "TM_STATE_DIR": self.state_dir,
            "TM_SESSION_USER_ID": self.user_id,
        }
        return {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", f"mcp_servers.{domain}"],
            "env": env,
            "cwd": str(REPO_ROOT),
        }

    async def __aenter__(self) -> "MCPToolbox":
        client = MultiServerMCPClient({d: self._connection(d) for d in self.domains})
        for domain in self.domains:
            session = await self._stack.enter_async_context(client.session(domain))
            self.tools[domain] = await load_mcp_tools(session)
        return self

    async def __aexit__(self, *exc) -> None:
        await self._stack.aclose()

    @property
    def all_tools(self) -> list:
        return [tool for tools in self.tools.values() for tool in tools]
