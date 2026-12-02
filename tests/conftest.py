"""Shared test configuration: no simulated latency, isolated MCP state."""

import pytest


@pytest.fixture(autouse=True)
def _fast_isolated_env(monkeypatch, tmp_path):
    monkeypatch.setenv("TM_LATENCY_SCALE", "0")
    monkeypatch.setenv("TM_STATE_DIR", str(tmp_path / "tm_state"))
    monkeypatch.delenv("TM_FAULTS", raising=False)
