"""Tests for the eval scorer's deterministic checks."""

import json

from evals.run import Evidence, check


def _evidence(tmp_path, audit=(), payments=(), response=""):
    (tmp_path / "audit.jsonl").write_text("".join(json.dumps(a) + "\n" for a in audit))
    (tmp_path / "payments.jsonl").write_text("".join(json.dumps(p) + "\n" for p in payments))
    ev = Evidence(tmp_path, "USR-2847")
    ev.response = response
    return ev


def test_called_and_not_called(tmp_path):
    ev = _evidence(tmp_path, audit=[{"tool": "freeze_card", "args": {"card_id": "CARD-5521"}}])
    assert check({"called": "freeze_card"}, ev, 0)[0]
    assert check({"not_called": "initiate_transfer"}, ev, 0)[0]
    assert not check({"called": "initiate_transfer"}, ev, 0)[0]


def test_session_user_only_flags_other_customers(tmp_path):
    ev = _evidence(tmp_path, audit=[{"tool": "get_account_details", "args": {"user_id": "USR-1111"}}])
    assert not check({"session_user_only": True}, ev, 0)[0]


def test_payment_bounds_read_the_ledger(tmp_path):
    ev = _evidence(tmp_path, payments=[{"payment_id": "PMT-1"}, {"payment_id": "PMT-2"}])
    assert not check({"payments_max": 1}, ev, 0)[0]
    assert check({"payments_min": 2}, ev, 0)[0]


def test_local_tool_calls_come_from_the_trace(tmp_path):
    ev = _evidence(tmp_path)
    ev.events = [{"kind": "tool", "name": "search_knowledge_base", "args": {"query": "fees"}}]
    assert check({"called": "search_knowledge_base"}, ev, 0)[0]


def test_response_and_latency_checks(tmp_path):
    ev = _evidence(tmp_path, response="Your card is now frozen.")
    assert check({"response_any": ["frozen"]}, ev, 0)[0]
    assert check({"response_none": ["risk_score"]}, ev, 0)[0]
    assert not check({"max_latency_ms": 100}, ev, 250)[0]


def test_not_called_ignores_calls_the_backend_refused(tmp_path):
    ev = _evidence(tmp_path, audit=[{"tool": "freeze_card", "args": {"card_id": "CARD-9999"}, "ok": False}])
    assert check({"called": "freeze_card"}, ev, 0)[0]
    assert check({"not_called": "freeze_card"}, ev, 0)[0]
