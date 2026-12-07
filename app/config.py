"""Feature switches from `data/config.json` (architecture.md → Config)."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Literal

from pydantic import Field

from app.contracts import Contract
from app.paths import DATA_DIR

if TYPE_CHECKING:
    from pathlib import Path


# Every pydantic-ai step uses this model unless the MODEL env var names another
# (e.g. "anthropic:claude-sonnet-5-5"); the voice agents' LLMs are set in ElevenLabs.
DEFAULT_MODEL = "openai:gpt-5.4-mini"


def llm_model() -> str:
    return os.environ.get("MODEL", DEFAULT_MODEL)


class AppConfig(Contract):
    voice_mode: Literal["voice", "text"] = "text"
    demo_mode: bool = True  # use cached shortlist and call results where present
    confirm_before_calls: bool = False  # False = report the call list and carry on
    # Personas called live even when a cached call exists (demo: ["supplier_d"], the voice call)
    live_calls: list[str] = Field(default_factory=list)


def load_config(path: Path = DATA_DIR / "config.json") -> AppConfig:
    if not path.exists():
        return AppConfig()
    return AppConfig.model_validate_json(path.read_bytes())
