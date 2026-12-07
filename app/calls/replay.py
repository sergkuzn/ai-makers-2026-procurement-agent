"""The demo cache: which demo run a mandate matches, caching a finished call, and the
"replayed" / "live" labels every screen shows.

In demo mode the research stage loads `data/cache/shortlist_<fixtures>.json` and the calls stage
replays `data/cache/calls/<fixtures>_<letter>/` (architecture.md → Config). To cache a finished
call:

    uv run python -m app.stages.extract runs/<id>/calls/supplier_a/transcript.json --cache run1
"""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING

from app.contracts import CallMode, CallResult, Mandate
from app.paths import CALL_CACHE, DATA_DIR, repo_path

if TYPE_CHECKING:
    from pathlib import Path

    from app.contracts import Shortlist
    from app.state import Transcript

DEMO_MANDATES = {"run1": "mandate.json", "run2": "mandate_run2.json"}


def pick_fixtures(mandate: Mandate) -> str:
    """The demo run whose cache fits this mandate (same region limit and deadline), else "live".

    A mandate read from Telegram never equals the demo file word for word, so only the two
    limits that decide who is called and what they offer are compared.
    """

    def key(m: Mandate) -> tuple[list[str], int | None]:
        return sorted(m.allowed_regions), m.max_lead_time_days

    for run, name in DEMO_MANDATES.items():
        if key(Mandate.model_validate_json((DATA_DIR / name).read_bytes())) == key(mandate):
            return run
    return "live"


def call_origin(transcript: Transcript) -> str:
    """ "replayed" for a call loaded from data/cache/calls/, else "live voice" / "live text"."""
    if transcript.ref and transcript.ref.startswith(repo_path(CALL_CACHE) + "/"):
        return "replayed"
    return f"live {CallMode(transcript.mode).value}"


def research_origin(shortlist: Shortlist) -> str:
    if shortlist.replayed_from:
        return f"replayed from {shortlist.replayed_from}"
    return "live web search"


def cache_dir(fixtures: str, persona_id: str) -> Path:
    return CALL_CACHE / f"{fixtures}_{persona_id.removeprefix('supplier_')}"


def cache_call(source: Path, fixtures: str, transcript: Transcript) -> Path:
    """Copy a finished call (transcript, call result, events) into the demo cache."""
    target = cache_dir(fixtures, transcript.persona_id)
    target.mkdir(parents=True, exist_ok=True)
    ref = repo_path(target / "transcript.json")
    (target / "transcript.json").write_text(
        transcript.model_copy(update={"ref": ref}).model_dump_json(indent=2) + "\n"
    )
    if (source / "call_result.json").exists():
        result = CallResult.model_validate_json((source / "call_result.json").read_bytes())
        (target / "call_result.json").write_text(
            result.model_copy(update={"transcript_ref": ref}).model_dump_json(indent=2) + "\n"
        )
    if (source / "events.jsonl").exists():
        shutil.copy(source / "events.jsonl", target / "events.jsonl")
    return target
