"""Run event log: what the agents said, heard, decided and called, one JSON object per line.

Every agent step (voice bridge now; text mode, extract and plan later) writes here, so a run can be
replayed and debugged from `runs/<run_id>/events.jsonl` without any external service. Selected
events are also printed to the console as they happen, and mirrored to Logfire once it is set up
(app.infra.observability).
"""

from __future__ import annotations

import json
import sys
import threading
import time
from typing import TYPE_CHECKING, Any, Self, TextIO

from pydantic_ai.messages import ThinkingPart, ToolCallPart, ToolReturnPart

from app.infra.observability import log_event

if TYPE_CHECKING:
    from pathlib import Path
    from types import TracebackType

    from pydantic_ai.messages import ModelMessage

# Event kinds printed to the console (everything is written to the file).
_CONSOLE_KINDS = {
    "said": "💬",
    "reasoning": "🧠",
    "heard": "👂",
    "corrected": "✂️",
    "interrupted": "⏸",
    "tool_call": "🔧",
    "tool_result": "🔧",
    "session": "📞",
    "warning": "⚠️",
}


class EventLog:
    """Thread-safe JSONL writer; ElevenLabs callbacks arrive on several threads."""

    def __init__(self, path: Path, *, console: TextIO | None = sys.stdout) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._file = path.open("a", encoding="utf-8")
        self._console = console
        self._lock = threading.Lock()
        self._t0 = time.monotonic()

    def emit(self, source: str, kind: str, **data: Any) -> None:  # noqa: ANN401
        elapsed = round(time.monotonic() - self._t0, 2)
        record = {"ts": time.time(), "t": elapsed, "source": source, "kind": kind, **data}
        line = json.dumps(record, ensure_ascii=False, default=str)
        with self._lock:
            self._file.write(line + "\n")
            self._file.flush()
        if kind not in _CONSOLE_KINDS:
            return
        text = str(data.get("text") or _short(data))
        if self._console:
            with self._lock:
                print(
                    f"{elapsed:7.1f}s {_CONSOLE_KINDS[kind]} {source:<8} {text}",
                    file=self._console,
                )
        log_event(source, kind, text, {k: v for k, v in data.items() if k != "text"})

    def close(self) -> None:
        with self._lock:
            self._file.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


def append_event(path: Path, source: str, kind: str, **data: Any) -> None:  # noqa: ANN401
    """Write one event to a run's log without console or Logfire output (graph progress, UI)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"ts": time.time(), "source": source, "kind": kind, **data}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def log_messages(log: EventLog, role: str, messages: list[ModelMessage]) -> None:
    """Reasoning, tool calls and tool results of one agent turn (the reply is logged as said)."""
    for message in messages:
        for part in message.parts:
            if isinstance(part, ThinkingPart) and part.content:
                log.emit(role, "reasoning", text=part.content)
            elif isinstance(part, ToolCallPart):
                log.emit(
                    role,
                    "tool_call",
                    text=f"{part.tool_name}({part.args_as_json_str()})",
                    tool=part.tool_name,
                    args=part.args_as_dict(),
                )
            elif isinstance(part, ToolReturnPart):
                log.emit(
                    role,
                    "tool_result",
                    text=f"{part.tool_name} → {part.model_response_str()}",
                    tool=part.tool_name,
                )


def _short(data: dict[str, Any], limit: int = 200) -> str:
    text = json.dumps(data, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[: limit - 1] + "…"
