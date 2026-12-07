"""Transcript → CallResult: the code checks on the LLM's extraction, and the demo call cache."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.calls import replay
from app.calls.jobs import CallJob, extract_call, place_call
from app.calls.replay import cache_call
from app.config import AppConfig
from app.contracts import (
    CallMode,
    CallResult,
    Candidate,
    Mandate,
    MandateStatus,
    PriceTier,
    Shortlist,
)
from app.infra.text import numbers
from app.stages.extract import extract, ground, judge, reconcile
from app.state import Transcript, Turn

DATA = Path(__file__).resolve().parent.parent / "data"
EXAMPLES = DATA / "examples"
MANDATES = {"run1": "mandate.json", "run2": "mandate_run2.json"}
TIER_200 = {"min_qty": 200, "unit_price": 33.9, "confirmed": True}  # never said on D_CALL


def mandate(run: str) -> Mandate:
    return Mandate.model_validate_json((DATA / MANDATES[run]).read_bytes())


def candidate(run: str, letter: str) -> Candidate:
    shortlist = Shortlist.model_validate_json((EXAMPLES / f"shortlist_{run}.json").read_bytes())
    return next(c for c in shortlist.candidates if c.id == f"cand_{letter.upper()}")


def example(run: str, letter: str) -> CallResult:
    path = EXAMPLES / f"call_result_{run}_{letter}.json"
    return CallResult.model_validate_json(path.read_bytes())


def transcript(letter: str, *lines: str, mode: CallMode = CallMode.TEXT) -> Transcript:
    turns = [Turn(speaker="supplier" if i % 2 else "buyer", text=t) for i, t in enumerate(lines)]
    return Transcript(
        candidate_id=f"cand_{letter.upper()}",
        persona_id=f"supplier_{letter}",
        mode=mode,
        conversation_id=f"text-{letter}",
        turns=turns,
        ref=f"runs/x/calls/supplier_{letter}/transcript.json",
    )


D_CALL = transcript(
    "d",
    "Hello, I am an AI assistant calling on behalf of Muster GmbH. May I record this call?",
    "Yes. 500 units at €31.50 ex works, 30% prepayment; air freight €900, 12 days.",
    "Our policy does not allow prepayment; we need net 30.",
    "With net 30 the price is €32.50 per unit, air freight €900, 12 days.",
)


@pytest.mark.parametrize(
    ("run", "letter"),
    [("run1", "d"), ("run1", "a"), ("run1", "b"), ("run2", "b"), ("run2", "c"), ("run2", "a")],
)
def test_code_status_matches_every_demo_call(run: str, letter: str) -> None:
    result = example(run, letter)
    duty = candidate(run, letter).duty_rate
    status, breaks = judge(result, mandate(run), duty.value if duty else 0)
    assert status is result.mandate_status, breaks


def test_partial_capacity_is_priced_at_its_tier() -> None:
    # Run 2: A delivers only 300 within 10 days, at its €41.90 tier; the 14-day full order is moot.
    result = example("run2", "a")
    assert judge(result, mandate("run2")) == (MandateStatus.PARTIAL, [])
    too_few = result.model_copy(update={"max_qty_in_time": 50})
    status, breaks = judge(too_few, mandate("run2"))
    assert status is MandateStatus.ESCALATE
    assert "minimum" in breaks[0]


def test_code_overrides_the_llm_status_on_a_hard_break() -> None:
    llm = example("run1", "d").model_copy(update={"prepayment_required": True})
    result = reconcile(llm, D_CALL, mandate("run1"), candidate("run1", "d"))
    assert result.mandate_status is MandateStatus.ESCALATE
    assert result.escalation_reason and "prepayment" in result.escalation_reason


def test_metadata_comes_from_the_transcript_not_the_llm() -> None:
    result = reconcile(example("run1", "d"), D_CALL, mandate("run1"), candidate("run1", "d"))
    assert result.mode is CallMode.TEXT  # the example says voice
    assert result.conversation_id == "text-d"
    assert result.transcript_ref == D_CALL.ref


def test_prices_never_said_stay_assumed() -> None:
    llm = example("run1", "d").model_copy(
        update={"price_tiers": [*example("run1", "d").price_tiers, PriceTier(**TIER_200)]}
    )
    result = ground(llm, D_CALL)
    assert [(t.min_qty, t.confirmed) for t in result.price_tiers] == [(200, False), (500, True)]
    assert any("€33.90 at 200 units" in q for q in result.open_questions)

    unheard = llm.model_copy(update={"unit_price_final": 29.0, "price_tiers": []})
    questions = ground(unheard, D_CALL).open_questions
    assert any("€29.00 was not heard" in q for q in questions)


def test_a_later_price_for_the_same_quantity_supersedes_the_earlier() -> None:
    # D quoted €31.50 with prepayment, then €32.50 at net 30: only the final one is a tier.
    tiers = [PriceTier(min_qty=500, unit_price=p, confirmed=True) for p in (31.5, 32.5)]
    result = ground(example("run1", "d").model_copy(update={"price_tiers": tiers}), D_CALL)
    assert [t.unit_price for t in result.price_tiers] == [32.5]


def test_framework_offer_without_escalation_is_sent_back() -> None:
    a_call = transcript("a", "May I record?", "€40.80, or €39.50 with a 2,000/year framework.")
    first = example("run1", "a").model_copy(update={"escalation_reason": None})
    answers = [first, example("run1", "a")]

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert info.output_tools
        output = answers.pop(0).model_dump(mode="json")
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, output)])

    model = FunctionModel(answer)
    result = extract(a_call, mandate("run1"), candidate("run1", "a"), model=model)
    assert not answers  # asked twice
    assert result.mandate_status is MandateStatus.WITHIN
    assert result.escalation_reason and "€39.50" in result.escalation_reason


def test_numbers() -> None:
    assert numbers("€22,500 incl. shipping, €32.50/unit, 2% 10 days") == {22500, 32.5, 2, 10}


def test_extract_runs_the_llm_then_the_checks() -> None:
    llm = example("run1", "d").model_copy(update={"prepayment_required": True})

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert info.output_tools
        prompt = str(messages[0].parts[-1].content)  # type: ignore[union-attr]
        assert "€32.50" in prompt and '"max_total_incl_shipping": 22500.0' in prompt
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, llm.model_dump())])

    result = extract(D_CALL, mandate("run1"), candidate("run1", "d"), model=FunctionModel(answer))
    assert result.mandate_status is MandateStatus.ESCALATE


# --- The demo call cache -----------------------------------------------------------------------


@pytest.fixture
def job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CallJob:
    monkeypatch.setattr(replay, "CALL_CACHE", tmp_path / "cache")
    return CallJob(mandate("run1"), candidate("run1", "d"), "supplier_d", "run1", tmp_path / "run")


def test_demo_mode_replays_a_cached_call(job: CallJob, tmp_path: Path) -> None:
    source = tmp_path / "done"
    source.mkdir()
    (source / "call_result.json").write_text(example("run1", "d").model_dump_json())
    cache_call(source, "run1", D_CALL)

    replayed = place_call(job, AppConfig(demo_mode=True))
    assert replayed.turns == D_CALL.turns
    assert replayed.ref.endswith("run1_d/transcript.json")
    result = extract_call(replayed, job, AppConfig(demo_mode=True))
    assert result.transcript_ref == replayed.ref
    assert result.unit_price_final == 32.5


def test_cached_call_must_be_to_the_same_supplier(job: CallJob) -> None:
    job.cache_dir.mkdir(parents=True)
    other = D_CALL.model_copy(update={"persona_id": "supplier_a"})
    (job.cache_dir / "transcript.json").write_text(other.model_dump_json())
    with pytest.raises(ValueError, match="not a call to supplier_d"):
        place_call(job, AppConfig(demo_mode=True))


def test_overruled_llm_escalation_drops_its_reason() -> None:
    # Run 2: the LLM escalated A for delivering only 300 in time; code says partial (a split).
    llm = example("run2", "a").model_copy(
        update={
            "mandate_status": MandateStatus.ESCALATE,
            "escalation_reason": "300 of 500 in time",
        }
    )
    a_call = transcript("a", "May I record?", "300 units within 10 days at €41.90, 500 in 14.")
    result = reconcile(llm, a_call, mandate("run2"), candidate("run2", "a"))
    assert (result.mandate_status, result.escalation_reason) == (MandateStatus.PARTIAL, None)
