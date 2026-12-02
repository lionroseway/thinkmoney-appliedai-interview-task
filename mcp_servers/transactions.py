"""Transactions MCP server. Run: python -m mcp_servers.transactions"""

from mcp.server.fastmcp import FastMCP

from mcp_servers._common import expose
from src.tools import transactions as t

mcp = FastMCP("transactions", log_level="WARNING")

expose(mcp, t.get_transaction_history.func, latency_ms=400)
expose(mcp, t.get_transaction_details.func, latency_ms=250)
expose(mcp, t.get_dispute_status.func, latency_ms=250)
expose(mcp, t.dispute_transaction.func, latency_ms=700, write=True)

if __name__ == "__main__":
    mcp.run()
