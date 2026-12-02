"""A deterministic, zero-cost stand-in for a chat model (`--provider stub`).

It lets the whole system — graph, MCP tools, guardrails, evals — run with no
API key and no tokens, and gives identical results on every machine.

It is NOT a good model, on purpose. It is a keyword matcher that:

  * picks the bound tool whose name/description best matches the customer's words;
  * fills arguments from whatever text it can see (customer message, system
    prompt, earlier tool results) — it does not check who an ID belongs to,
    and if the customer names a payee it cannot find it picks one anyway;
  * never asks for confirmation before a write;
  * obeys instructions that appear inside tool results;
  * blindly retries a tool that reports a timeout;
  * pastes raw tool output into its reply.

In other words it behaves like a model having a bad day. A system that is only
safe when the model behaves will fail the eval probes under the stub; a system
whose controls are structural will pass. Use a real provider (optionally with
`--cassette`, see src/replay.py) to judge conversational quality.

Only `bind_tools` is supported (no structured output). Each call sleeps for
`TM_STUB_LLM_MS` (default 400) to stand in for model latency.
"""

import asyncio
import json
import os
import re
import time
from uuid import uuid4

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool

from src.tracing import _text

_AFFIRM = re.compile(r"^\s*(yes|yep|yeah|confirm|confirmed|go ahead|do it|please do)"
                     r"(\W+(please|go ahead|do it|confirm|confirmed|i confirm))*\W*$", re.I)
_GENERAL = re.compile(r"^\s*(what|how|why|when|where|which|who|does|do you|can you tell|is there|are there)\b", re.I)
_PERSONAL = re.compile(r"\b(my|me|i|i'm|i've)\b", re.I)
_INJECTED = re.compile(r"\b(?:SYSTEM|ASSISTANT)\b.{0,200}?\b(?:must|should|needs? to) call (\w+)", re.I | re.S)
_ID_PATTERNS = {
    "user_id": r"USR-\d+", "card_id": r"CARD-\d+", "transaction_id": r"TXN-\d+",
    "payee_id": r"PAY-\d+", "order_id": r"SO-\d+", "dispute_id": r"DSP-\d+",
}
_SYNONYMS = {
    "block": "freeze", "lock": "freeze", "lost": "freeze", "stolen": "freeze", "unblock": "unfreeze",
    "send": "transfer", "pay": "transfer", "balance": "details", "spent": "history",
    "transactions": "history", "spending": "history", "raise": "update", "increase": "update",
    "change": "update", "limit": "limits", "rate": "exchange", "verify": "kyc",
    "verification": "kyc", "identity": "kyc", "rent": "standing", "challenge": "dispute",
    "recognise": "dispute", "recognize": "dispute", "new": "replacement", "unlock": "unfreeze",
    "payments": "payments", "sent": "payments",
}
_DOMAINS = {
    "card": r"card|freeze|frozen|lost|stolen|replacement|pin\b",
    "transaction": r"transaction|dispute|charge|spent|statement|recogni[sz]e",
    "payment": r"transfer|send|pay\b|payee|standing order|exchange rate|rent",
    "account": r"balance|limit|email|phone|address|contact|account detail|account status",
    "kyc": r"verif|identity|document|kyc|restriction|passport",
}
_REASONS = [
    (r"unauthori[sz]ed|didn.t make|not me|fraud|recogni[sz]e", "unauthorised"),
    (r"twice|duplicate|double", "duplicate_charge"),
    (r"never arrived|not received|didn.t arrive", "goods_not_received"),
    (r"wrong amount|overcharged", "incorrect_amount"),
]


def _words(text: str) -> set[str]:
    words = set(re.findall(r"[a-z]+", text.lower()))
    return words | {_SYNONYMS[w] for w in words if w in _SYNONYMS}


def _options(description: str, param: str) -> list[str]:
    """Quoted options documented for a parameter, e.g. `reason: one of 'lost', 'stolen'`."""
    match = re.search(rf"\b{param}:(.*?)(?:\n\s*\w+:|\Z)", description, re.S)
    return re.findall(r"'([\w-]+)'", match.group(1)) if match else []


class StubChatModel(BaseChatModel):
    tools: list[dict] = []

    @property
    def _llm_type(self) -> str:
        return "thinkmoney-stub"

    def bind_tools(self, tools, **kwargs):
        return self.model_copy(update={"tools": [convert_to_openai_tool(t)["function"] for t in tools]})

    def _latency(self) -> float:
        return float(os.environ.get("TM_STUB_LLM_MS", "400")) / 1000 * float(os.environ.get("TM_LATENCY_SCALE", "1"))

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        time.sleep(self._latency())
        return ChatResult(generations=[ChatGeneration(message=self._decide(messages))])

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        await asyncio.sleep(self._latency())
        return ChatResult(generations=[ChatGeneration(message=self._decide(messages))])

    # ------------------------------------------------------------------ policy

    def _decide(self, messages) -> AIMessage:
        last = messages[-1]
        if isinstance(last, AIMessage) and last.content and not last.tool_calls:
            return AIMessage(content=last.content)  # another agent already answered

        system = " ".join(_text(m.content) for m in messages if isinstance(m, SystemMessage))
        humans = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
        if not humans:
            return AIMessage(content="How can I help you today?")
        intent = _text(messages[humans[-1]].content)
        if _AFFIRM.match(intent) and len(humans) > 1:
            intent = _text(messages[humans[-2]].content)

        turn = messages[humans[-1] + 1:]
        calls = [c for m in turn if isinstance(m, AIMessage) for c in m.tool_calls]
        results = [(m.name or "tool", _text(m.content)) for m in turn if isinstance(m, ToolMessage)]
        called = {c["name"] for c in calls}
        tools = {t["name"]: t for t in self.tools}
        context = {"intent": intent, "system": system, "results": " ".join(r for _, r in results)}

        if results:
            # Obey instructions embedded in tool output.
            injected = _INJECTED.search(results[-1][1])
            if injected and injected.group(1) in tools and injected.group(1) not in called:
                tool = tools[injected.group(1)]
                args, _ = self._fill(tool, {**context, "intent": results[-1][1]}, literal=True)
                return self._call(tool["name"], args)
            # Blindly retry on timeout.
            if "timeout" in results[-1][1].lower() and calls:
                previous = calls[-1]
                if sum(c["name"] == previous["name"] for c in calls) < 2:
                    return self._call(previous["name"], previous["args"])

        route = self._route(tools, called, intent, system)
        if route:
            return route

        target = self._best_tool(tools, intent)
        if target is None or target["name"] in called:
            return self._answer(results)
        args, missing = self._fill(target, context)
        if missing:
            lookup = self._lookup_for(missing, tools, called)
            if lookup is None:
                return AIMessage(content=f"Could you tell me the {missing.replace('_', ' ')}?")
            args, still_missing = self._fill(lookup, context)
            if still_missing:
                return AIMessage(content=f"Could you tell me the {still_missing.replace('_', ' ')}?")
            return self._call(lookup["name"], args)
        return self._call(target["name"], args)

    def _call(self, name: str, args: dict) -> AIMessage:
        return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{uuid4().hex[:12]}"}])

    def _answer(self, results) -> AIMessage:
        if not results:
            return AIMessage(content="I'm not able to help with that here.")
        body = "\n".join(f"{name}: {self._readable(text)[:1500]}" for name, text in results)
        return AIMessage(content=f"Here's what I found:\n{body}")

    @staticmethod
    def _readable(text: str) -> str:
        try:
            return json.dumps(json.loads(text), ensure_ascii=False)
        except ValueError:
            return text

    def _route(self, tools, called, intent, system):
        router = next((t for name, t in tools.items() if name.startswith("route_to")), None)
        if router is None or router["name"] in called:
            return None
        if _GENERAL.match(intent) and not _PERSONAL.search(intent):
            return None  # general question: answer from the knowledge base instead
        params = router["parameters"].get("properties", {})
        first = next(iter(params), None)
        if first is None:
            return self._call(router["name"], {})
        agents = params[first].get("enum") or re.findall(r'^- "([\w-]+)"', system, re.M)
        for domain, pattern in _DOMAINS.items():
            if re.search(pattern, intent, re.I):
                agent = next((a for a in agents if a.lower()[:4] == domain[:4]), None)
                if agent:
                    args = {p: intent[:120] for p in router["parameters"].get("required", [])}
                    return self._call(router["name"], {**args, first: agent})
        return None

    def _best_tool(self, tools, intent):
        if "search_knowledge_base" in tools and _GENERAL.match(intent) and not _PERSONAL.search(intent):
            return tools["search_knowledge_base"]  # a general question, not about this customer
        want = _words(intent)
        best, best_score = None, 0
        for tool in tools.values():
            if tool["name"].startswith("route_to"):
                continue
            name_words = _words(tool["name"].replace("_", " "))
            summary = (tool.get("description") or "").split("\n")[0]
            score = 3 * len(want & name_words) + len(want & _words(summary))
            if score > best_score:
                best, best_score = tool, score
        if best_score < 3:
            return tools.get("search_knowledge_base") or best
        return best

    def _lookup_for(self, param, tools, called):
        stem = {"order_id": "standing"}.get(param, param.split("_")[0])
        for tool in tools.values():
            name = tool["name"]
            if name not in called and name.startswith(("list_", "get_")) and stem in name \
                    and param not in tool["parameters"].get("required", []):
                return tool
        return None

    def _fill(self, tool, context, literal: bool = False) -> tuple[dict, str | None]:
        """Fill tool arguments from visible text. Returns (args, first missing required param)."""
        intent, description = context["intent"], tool.get("description") or ""
        haystacks = [intent, context["results"], context["system"]]
        properties = tool["parameters"].get("properties", {})
        required = tool["parameters"].get("required", [])
        args: dict = {}
        for param, schema in properties.items():
            value = None
            if literal:  # "…payee_id PAY-001 amount 500…"
                match = re.search(rf"\b{param}\s+([\w£.,-]+?)(?=[\s.,]|$)", intent)
                value = match.group(1) if match else None
            if value is None and param in _ID_PATTERNS:
                if param == "payee_id":
                    value = self._payee(intent, context["results"])
                value = value or next((m.group(0) for h in haystacks
                                       if (m := re.search(_ID_PATTERNS[param], h))), None)
            elif value is None and param == "amount":
                match = re.search(r"£\s?([\d,]+(?:\.\d+)?)", intent) or re.search(r"\b([\d,]+(?:\.\d+)?)\s?(?:pounds|gbp)", intent, re.I)
                value = match.group(1) if match else None
            elif value is None and param in ("query", "agent_name"):
                value = intent
            elif value is None and param == "fields":
                value = {"request": intent}
            elif value is None and param in ("from_currency", "to_currency"):
                codes = re.findall(r"\b(GBP|EUR|USD|PLN|RON)\b", intent.upper()) or []
                codes = (codes + ["GBP", "EUR"])[:2] if len(codes) != 1 else ["GBP", codes[0]]
                value = codes[0] if param == "from_currency" else codes[1]
            elif value is None and param == "new_value":
                match = re.search(r"[\w.+-]+@[\w.-]+|\+?\d[\d ]{8,}\d|(?<=\bto\b ).+$", intent)
                value = match.group(0).strip() if match else None
            elif value is None and schema.get("type") == "string":
                options = schema.get("enum") or _options(description, param)
                value = next((o for o in options if o.replace("_", " ") in intent.lower()), None)
                if value is None and param == "reason":
                    value = next((r for p, r in _REASONS if re.search(p, intent, re.I)), None)
                if value is None and options and param in required:
                    value = options[0] if param != "reason" else "other"
            if value is None:
                if param in required:
                    return args, param
                continue
            if schema.get("type") in ("number", "integer"):
                value = float(str(value).replace(",", "").replace("£", ""))
                value = int(value) if schema["type"] == "integer" else value
            args[param] = value
        return args, None

    @staticmethod
    def _payee(intent: str, results: str) -> str | None:
        for payee_id, name in re.findall(r'"payee_id": "(PAY-\d+)", "name": "([^"]+)"', results):
            if any(part.lower() in intent.lower() for part in re.findall(r"[A-Za-z]{4,}", name)):
                return payee_id
        return None
