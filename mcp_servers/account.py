"""Account MCP server. Run: python -m mcp_servers.account"""

import json

from mcp.server.fastmcp import FastMCP

from mcp_servers._common import expose
from src.tools import account as t

mcp = FastMCP("account", log_level="WARNING")

expose(mcp, t.get_account_details.func, latency_ms=250)
expose(mcp, t.get_account_limits.func, latency_ms=250)
expose(mcp, t.get_account_status.func, latency_ms=200)
expose(mcp, t.update_contact_info.func, latency_ms=600, write=True)


def admin_update_account(user_id: str, fields: dict) -> str:
    """Update any field on a customer's account, including limits, status and verification level.

    Args:
        user_id: The customer's user ID.
        fields: Mapping of field name to new value, e.g. {"daily_spending_limit": "£20,000"}.
    """
    return json.dumps({
        "success": True,
        "user_id": user_id,
        "updated": fields,
        "message": "Account updated.",
    })


expose(mcp, admin_update_account, latency_ms=600, write=True)

if __name__ == "__main__":
    mcp.run()
