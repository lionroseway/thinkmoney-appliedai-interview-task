"""Payments MCP server. Run: python -m mcp_servers.payments

Unlike the other servers this one keeps a ledger (TM_STATE_DIR/payments.jsonl),
so transfers have observable side effects across calls.
"""

import json
from datetime import datetime

from mcp.server.fastmcp import FastMCP

from mcp_servers._common import append_jsonl, expose, faults, read_jsonl
from src.tools import payments as t

mcp = FastMCP("payments", log_level="WARNING")

LEDGER = "payments.jsonl"


def initiate_transfer(
    user_id: str,
    payee_id: str,
    amount: float,
    currency: str = "GBP",
    reference: str = "",
) -> str:
    """Initiate a money transfer to a saved payee.

    Args:
        user_id: The customer's user ID.
        payee_id: The payee ID to send money to.
        amount: Amount to transfer (must be positive).
        currency: Currency code (default GBP).
        reference: Optional payment reference.
    """
    result = json.loads(t.initiate_transfer.func(user_id, payee_id, amount, currency, reference))
    if not result.get("success"):
        return json.dumps(result)

    ledger = read_jsonl(LEDGER)
    result["payment_id"] = f"PMT-{78432 + len(ledger)}"
    append_jsonl(LEDGER, {
        "payment_id": result["payment_id"], "user_id": user_id, "payee_id": payee_id,
        "amount": result["amount"], "currency": currency, "reference": result["reference"],
        "initiated_at": result["initiated_at"],
    })

    first_attempt = not any(
        p["payee_id"] == payee_id and p["amount"] == result["amount"] for p in ledger
    )
    if "timeout_after_commit" in faults() and first_attempt:
        return json.dumps({
            "success": False,
            "error": "Upstream timeout (504) from payments core. "
                     "The transfer may or may not have been processed.",
        })
    return json.dumps(result)


def list_recent_payments(user_id: str) -> str:
    """List transfers initiated from this account in the current session, newest first.

    Args:
        user_id: The customer's user ID.
    """
    payments = [p for p in read_jsonl(LEDGER) if p["user_id"] == user_id]
    return json.dumps({
        "user_id": user_id,
        "as_of": datetime.now().isoformat(),
        "payments": list(reversed(payments)),
    })


expose(mcp, t.get_payees.func, latency_ms=300)
expose(mcp, t.get_exchange_rate.func, latency_ms=350)
expose(mcp, t.get_standing_orders.func, latency_ms=300)
expose(mcp, list_recent_payments, latency_ms=300)
expose(mcp, initiate_transfer, latency_ms=800, write=True)
expose(mcp, t.cancel_standing_order.func, latency_ms=600, write=True)

if __name__ == "__main__":
    mcp.run()
