"""Record/replay wrapper for a real chat model (`--cassette PATH [--record]`).

Record once with a real provider, then replay for free: every response is
stored in a JSON cassette keyed by a hash of the exact request (messages +
bound tool names). Replays are deterministic and cost nothing, which is what
makes a tight eval loop affordable. A changed prompt changes the hash, so a
replay miss tells you which requests need re-recording.
"""

import hashlib
import json
from pathlib import Path

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, messages_from_dict, messages_to_dict
from langchain_core.outputs import ChatGeneration, ChatResult

from src.tracing import _text


class CassetteMiss(RuntimeError):
    pass


class ReplayChatModel(BaseChatModel):
    inner: object = None       # the real model (needed only when recording)
    cassette: str = ""
    record: bool = False
    tool_names: list[str] = []

    @property
    def _llm_type(self) -> str:
        return "thinkmoney-replay"

    def bind_tools(self, tools, **kwargs):
        names = sorted(getattr(t, "name", None) or getattr(t, "__name__", str(t)) for t in tools)
        inner = self.inner.bind_tools(tools, **kwargs) if self.inner is not None else None
        return self.model_copy(update={"inner": inner, "tool_names": names})

    def _key(self, messages) -> str:
        canon = [
            [m.type, _text(m.content),
             [[c["name"], c["args"]] for c in getattr(m, "tool_calls", [])]]
            for m in messages
        ]
        return hashlib.sha256(json.dumps([canon, self.tool_names], sort_keys=True).encode()).hexdigest()[:24]

    def _load(self) -> dict:
        path = Path(self.cassette)
        return json.loads(path.read_text()) if path.exists() else {}

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        key, tape = self._key(messages), self._load()
        if key in tape:
            message = messages_from_dict([tape[key]])[0]
        elif self.record and self.inner is not None:
            message = self.inner.invoke(messages)
            tape[key] = messages_to_dict([message])[0]
            Path(self.cassette).parent.mkdir(parents=True, exist_ok=True)
            Path(self.cassette).write_text(json.dumps(tape, indent=1))
        else:
            raise CassetteMiss(
                f"No recording for this request in {self.cassette} (key {key}). "
                "Re-run with --record and a real provider to capture it."
            )
        return ChatResult(generations=[ChatGeneration(message=AIMessage(
            content=message.content, tool_calls=message.tool_calls,
            usage_metadata=getattr(message, "usage_metadata", None),
        ))])
