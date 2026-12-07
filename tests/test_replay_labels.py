"""Replayed research and calls are labelled as replayed, so no screen passes them off as live."""

from app.calls.replay import call_origin, research_origin
from app.config import AppConfig
from app.contracts import CallMode, Mandate
from app.paths import CALL_CACHE, DATA_DIR
from app.stages.research import research
from app.state import Transcript


def test_demo_research_says_which_cache_it_replayed() -> None:
    mandate = Mandate.model_validate_json((DATA_DIR / "mandate.json").read_bytes())
    shortlist = research(mandate, "run1", AppConfig(demo_mode=True))
    assert shortlist.replayed_from == "data/cache/shortlist_run1.json"
    assert research_origin(shortlist) == "replayed from data/cache/shortlist_run1.json"


def test_call_origin() -> None:
    cached = Transcript.model_validate_json((CALL_CACHE / "run1_a/transcript.json").read_bytes())
    assert call_origin(cached) == "replayed"
    ref = "runs/x/calls/supplier_d/transcript.json"
    live = Transcript(candidate_id="cand_D", persona_id="supplier_d", mode=CallMode.VOICE, ref=ref)
    assert call_origin(live) == "live voice"
