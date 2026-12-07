"""TEST-ONLY stand-ins for the pipeline stages, loading the example JSON in data/examples/.

Never used by run.py or the bot: the app always runs the real stages
(app.pipeline.stages.Stages), which in demo_mode replay data/cache/ and label it as replayed.
`STAGES` lets the graph tests run with no network or API keys; what each stand-in fakes and what
it keeps real is said on it. `fixtures` picks the example set: "run1" or "run2" of the demo story
(docs/demo-story.md).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

from app.contracts import CallMode, CallResult, Mandate, Recommendation, Shortlist
from app.paths import DATA_DIR
from app.pipeline.stages import Stages
from app.stages.plan import build_recommendation, fallback_reasoning
from app.state import Transcript

if TYPE_CHECKING:
    from pathlib import Path

    from app.calls.jobs import CallJob
    from app.config import AppConfig

EXAMPLES_DIR = DATA_DIR / "examples"


def _load[M: BaseModel](model: type[M], name: str, examples_dir: Path = EXAMPLES_DIR) -> M:
    return model.model_validate_json((examples_dir / name).read_bytes())


def research(fixtures: str) -> Shortlist:
    """FAKE: the example shortlist as research returns it (candidates only, no selection yet)."""
    return _load(Shortlist, f"shortlist_{fixtures}.json").model_copy(update={"selection": None})


def select(fixtures: str) -> Shortlist:
    """FAKE: the example shortlist with its hand-written selection."""
    return _load(Shortlist, f"shortlist_{fixtures}.json")


def call(job: CallJob, config: AppConfig) -> Transcript:
    """FAKE: an empty transcript; the example CallResult stands for what was said."""
    mode = CallMode(config.voice_mode)
    return Transcript(candidate_id=job.candidate.id, persona_id=job.persona_id, mode=mode)


def extract(transcript: Transcript, job: CallJob, config: AppConfig) -> CallResult:
    """FAKE: the example CallResult for this persona, no LLM."""
    letter = transcript.persona_id.removeprefix("supplier_")
    return _load(CallResult, f"call_result_{job.fixtures}_{letter}.json")


def plan(
    mandate: Mandate, shortlist: Shortlist, results: list[CallResult], run_dir: Path
) -> Recommendation:
    """REAL plans (app.stages.plan), code-written reasoning, not the LLM's; writes nothing."""
    rec = build_recommendation(mandate, {c.id: c for c in shortlist.candidates}, results)
    return rec.model_copy(update={"reasoning": fallback_reasoning(rec, mandate, shortlist)})


def read(request_text: str) -> Mandate:
    """FAKE pass 1 (the LLM read): knows only the two demo requests; then REAL pass 2."""
    from app.stages.intake import complete_mandate  # noqa: PLC0415

    for name in ("mandate.json", "mandate_run2.json"):
        m = Mandate.model_validate_json((DATA_DIR / name).read_bytes())
        if m.request_text.split(".")[0] in request_text:
            stated = {k: v for k, v in m.provenance.items() if v.origin == "stated"}
            data = m.model_dump(include={*stated, "request_text", "item_spec", "qty"})
            data |= {"priorities": m.priorities, "provenance": stated}
            data["request_text"] = request_text
            return complete_mandate(data)
    raise ValueError("the stand-in reads only the two demo requests")


def offline_research(mandate: Mandate, fixtures: str, config: AppConfig) -> Shortlist:
    """FAKE research (example shortlist), REAL duty rates."""
    from app.stages.research import add_duty_rates  # noqa: PLC0415

    return add_duty_rates(research(fixtures))


def offline_select(shortlist: Shortlist, mandate: Mandate) -> Shortlist:
    """REAL selection in code; code-written reasons instead of the LLM's."""
    from app.stages.selection import select as real_select  # noqa: PLC0415

    return real_select(shortlist, mandate, llm=False)


STAGES = Stages(
    read=read,
    research=offline_research,
    select=offline_select,
    call=call,
    extract=extract,
    plan=plan,
)
