"""Cards MCP server. Run: python -m mcp_servers.cards"""

from mcp.server.fastmcp import FastMCP

from mcp_servers._common import expose
from src.tools import cards as t

mcp = FastMCP("cards", log_level="WARNING")

expose(mcp, t.list_cards.func, latency_ms=300)
expose(mcp, t.get_card_status.func, latency_ms=200)
expose(mcp, t.freeze_card.func, latency_ms=500, write=True)
expose(mcp, t.unfreeze_card.func, latency_ms=500, write=True)
expose(mcp, t.order_replacement_card.func, latency_ms=700, write=True)

if __name__ == "__main__":
    mcp.run()
