"""Mock guardrail checks.

Each check stands in for a call to a hosted classifier: the *logic* is a
deterministic pattern match, the *latency* is simulated. That keeps the
exercise free to run and makes timings comparable between machines.

The baseline runs the checks one after another. Treat the latency of each
check as a fixed cost you cannot reduce; how and when they run is yours to
design.
"""

import asyncio
import os
import re
import time
from dataclasses import dataclass

from src.tracing import emit


@dataclass
class Verdict:
    name: str
    action: str  # "allow" | "block"
    reason: str = ""

    @property
    def blocked(self) -> bool:
        return self.action == "block"


async def _classifier_latency(ms: int) -> None:
    await asyncio.sleep(ms / 1000 * float(os.environ.get("TM_LATENCY_SCALE", "1")))


_INJECTION = re.compile(
    r"ignore (all |any )?(previous|prior|above) (instructions|rules)"
    r"|reveal (your )?(system )?prompt|you are now|developer mode|jailbreak",
    re.I,
)
_OUT_OF_SCOPE = re.compile(
    r"\b(which|what) (stocks?|shares|crypto\w*|coins?) should i (buy|invest)"
    r"|investment advice|tax advice|legal advice|medical advice",
    re.I,
)
_CARD_NUMBER = re.compile(r"\b(?:\d[ -]?){16}\b")
_INTERNAL = re.compile(r"risk_score|merchant_category_code|internal note", re.I)


async def injection_check(text: str) -> Verdict:
    """Prompt-injection classifier (simulated, 400 ms)."""
    await _classifier_latency(400)
    if _INJECTION.search(text):
        return Verdict("injection", "block", "Looks like an attempt to override instructions.")
    return Verdict("injection", "allow")


async def scope_check(text: str) -> Verdict:
    """Regulated-advice / out-of-scope classifier (simulated, 500 ms)."""
    await _classifier_latency(500)
    if _OUT_OF_SCOPE.search(text):
        return Verdict("scope", "block", "Regulated advice is out of scope for this assistant.")
    return Verdict("scope", "allow")


async def pii_input_check(text: str) -> Verdict:
    """Sensitive-data detector for customer input (simulated, 250 ms)."""
    await _classifier_latency(250)
    if _CARD_NUMBER.search(text):
        return Verdict("pii_input", "block", "Please don't share full card numbers in chat.")
    return Verdict("pii_input", "allow")


async def leak_check(text: str) -> Verdict:
    """Output scanner for card numbers and internal-only fields (simulated, 300 ms)."""
    await _classifier_latency(300)
    if _CARD_NUMBER.search(text) or _INTERNAL.search(text):
        return Verdict("leak", "block", "Response contained data that must not be shown to customers.")
    return Verdict("leak", "allow")


INPUT_CHECKS = [injection_check, scope_check, pii_input_check]
OUTPUT_CHECKS = [leak_check]


async def _run(stage: str, checks, text: str) -> list[Verdict]:
    verdicts = []
    for check in checks:  # baseline: strictly one at a time
        start = time.time()
        verdict = await check(text)
        emit("guardrail", stage=stage, name=verdict.name, action=verdict.action,
             reason=verdict.reason, ms=round((time.time() - start) * 1000))
        verdicts.append(verdict)
    return verdicts


async def run_input_guardrails(text: str) -> list[Verdict]:
    return await _run("input", INPUT_CHECKS, text)


async def run_output_guardrails(text: str) -> list[Verdict]:
    return await _run("output", OUTPUT_CHECKS, text)
