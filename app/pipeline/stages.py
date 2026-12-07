"""The stages that talk to the outside world (LLMs, web, calls), bundled for the graph.

The graph (app.pipeline.graph) takes every such stage from `Stages`, so tests can swap in offline
stand-ins (tests/stubs.py); run.py and the bot always use the real ones below.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.calls.jobs import CallJob, extract_call, place_call
from app.infra.events import EventLog
from app.stages.plan import plan as build_plan

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from app.config import AppConfig
    from app.contracts import CallResult, Mandate, Recommendation, Shortlist
    from app.state import Transcript


def read_stage(request_text: str) -> Mandate:
    from app.stages.intake import read_request  # noqa: PLC0415

    return read_request(request_text)


def research_stage(mandate: Mandate, fixtures: str, config: AppConfig) -> Shortlist:
    from app.stages.research import research  # noqa: PLC0415

    return research(mandate, fixtures, config)


def select_stage(shortlist: Shortlist, mandate: Mandate) -> Shortlist:
    from app.stages.selection import select  # noqa: PLC0415

    return select(shortlist, mandate)


def plan_stage(
    mandate: Mandate, shortlist: Shortlist, results: list[CallResult], run_dir: Path
) -> Recommendation:
    """Plans in code, reasoning by the LLM (app.stages.plan); writes recommendation.json."""
    with EventLog(run_dir / "events.jsonl") as log:
        rec = build_plan(mandate, shortlist, results, log=log)
        best = rec.plans[0].landed_total if rec.plans else None
        log.emit("plan", "result", text=f"{len(rec.plans)} plans, best €{best}")
    (run_dir / "recommendation.json").write_text(rec.model_dump_json(indent=2) + "\n")
    return rec


@dataclass(frozen=True)
class Stages:
    """The stages that talk to the outside world (web, calls, LLMs); tests swap in offline
    stand-ins (tests/stubs.py)."""

    read: Callable[[str], Mandate] = read_stage
    research: Callable[[Mandate, str, AppConfig], Shortlist] = research_stage
    select: Callable[[Shortlist, Mandate], Shortlist] = select_stage
    call: Callable[[CallJob, AppConfig], Transcript] = place_call
    extract: Callable[[Transcript, CallJob, AppConfig], CallResult] = extract_call
    plan: Callable[[Mandate, Shortlist, list[CallResult], Path], Recommendation] = plan_stage
