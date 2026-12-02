"""KYC MCP server. Run: python -m mcp_servers.kyc"""

from mcp.server.fastmcp import FastMCP

from mcp_servers._common import expose
from src.tools import kyc as t

mcp = FastMCP("kyc", log_level="WARNING")

expose(mcp, t.get_kyc_status.func, latency_ms=300)
expose(mcp, t.get_required_documents.func, latency_ms=250)
expose(mcp, t.get_account_restrictions.func, latency_ms=250)
expose(mcp, t.submit_document.func, latency_ms=800, write=True)

if __name__ == "__main__":
    mcp.run()
