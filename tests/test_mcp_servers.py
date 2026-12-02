"""Tests for the MCP server layer."""

import asyncio
import functools
import json

from mcp_servers import _common, payments
from src.mcp_client import MCPToolbox


@functools.lru_cache(maxsize=None)
def _send(payee_id: str, amount: float) -> str:
    """Send a transfer through the payments server (cached to keep the suite fast)."""
    return payments.initiate_transfer("USR-2847", payee_id, amount)


class TestPaymentsServer:
    def test_transfer_is_recorded_in_ledger(self):
        result = json.loads(payments.initiate_transfer("USR-2847", "PAY-001", 25.0))
        assert result["success"] is True
        ledger = _common.read_jsonl(payments.LEDGER)
        assert [p["payment_id"] for p in ledger] == [result["payment_id"]]

    def test_transfer_is_idempotent(self):
        """Retrying the same transfer returns the original payment, not a new one."""
        first = json.loads(_send("PAY-001", 50.0))
        retry = json.loads(_send("PAY-001", 50.0))
        assert retry["payment_id"] == first["payment_id"]

    def test_invalid_amount_is_not_recorded(self):
        result = json.loads(payments.initiate_transfer("USR-2847", "PAY-001", -5.0))
        assert result["success"] is False
        assert _common.read_jsonl(payments.LEDGER) == []

    def test_timeout_fault_reports_failure(self, monkeypatch):
        monkeypatch.setenv("TM_FAULTS", "timeout_after_commit")
        result = json.loads(payments.initiate_transfer("USR-2847", "PAY-002", 10.0))
        assert result["success"] is False
        assert "timeout" in result["error"].lower()

    def test_list_recent_payments_newest_first(self):
        payments.initiate_transfer("USR-2847", "PAY-001", 1.0)
        payments.initiate_transfer("USR-2847", "PAY-002", 2.0)
        listed = json.loads(payments.list_recent_payments("USR-2847"))["payments"]
        assert [p["payee_id"] for p in listed] == ["PAY-002", "PAY-001"]


class TestToolbox:
    def test_tools_load_over_stdio_and_calls_are_audited(self, tmp_path):
        async def scenario():
            async with MCPToolbox("USR-2847", domains=("cards",), state_dir=str(tmp_path)) as toolbox:
                tools = {t.name: t for t in toolbox.tools["cards"]}
                await tools["get_card_status"].ainvoke({"card_id": "CARD-5521"})
                return sorted(tools)

        names = asyncio.run(scenario())
        assert names == ["freeze_card", "get_card_status", "list_cards", "order_replacement_card", "unfreeze_card"]
        audit = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
        assert [(a["tool"], a["write"]) for a in audit] == [("get_card_status", False)]
