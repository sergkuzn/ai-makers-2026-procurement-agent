"""Logfire tracing for the LLM steps, plus helpers that do nothing until it is set up.

Sends only when a token is present: run `uv run logfire auth` and `uv run logfire init` once
(writes the gitignored `.logfire/`), or set LOGFIRE_TOKEN. Without one, nothing leaves the laptop
and `runs/<id>/events.jsonl` is still written.
"""

from __future__ import annotations

from contextlib import AbstractContextManager, nullcontext
from typing import Any

import logfire

_enabled = False


def setup_logfire() -> None:
    """Call once at program start, before any agent runs."""
    global _enabled  # noqa: PLW0603
    if _enabled:
        return
    logfire.configure(
        send_to_logfire="if-token-present",
        service_name="procurement-agent",
        console=False,  # the console shows app.infra.events lines instead
        scrubbing=False,  # demo data only; scrubbing would redact words like "session"
    )
    logfire.instrument_pydantic_ai()  # every model request, tool call, thinking and output
    _enabled = True


def enabled() -> bool:
    return _enabled


def span(name: str, **attributes: Any) -> AbstractContextManager[Any]:  # noqa: ANN401
    """A Logfire span grouping the agent runs inside it; a no-op when Logfire is not set up."""
    return logfire.span(name, **attributes) if _enabled else nullcontext()


def log_event(source: str, kind: str, text: str, data: dict[str, Any]) -> None:
    """Mirror one app.infra.events record into Logfire, beside the LLM traces."""
    if _enabled:
        logfire.info("{source} {kind}: {text}", source=source, kind=kind, text=text, **data)
