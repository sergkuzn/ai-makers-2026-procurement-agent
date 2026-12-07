"""Call results → Recommendation: plans, split, hard limits, deviations, and the reasoning step."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.contracts import (
    CallResult,
    Candidate,
    Mandate,
    MandateStatus,
    PlanLine,
    PriceTier,
    Recommendation,
    Shortlist,
)
from app.stages.plan import build_recommendation, explain, fallback_reasoning

DATA = Path(__file__).resolve().parent.parent / "data"
EXAMPLES = DATA / "examples"
MANDATES = {"run1": "mandate.json", "run2": "mandate_run2.json"}


def mandate(run: str, **update: Any) -> Mandate:  # noqa: ANN401
    m = Mandate.model_validate_json((DATA / MANDATES[run]).read_bytes())
    return Mandate.model_validate({**m.model_dump(), **update})


def shortlist(run: str) -> Shortlist:
    return Shortlist.model_validate_json((EXAMPLES / f"shortlist_{run}.json").read_bytes())


def candidates(run: str) -> dict[str, Candidate]:
    return {c.id: c for c in shortlist(run).candidates}


def calls(run: str) -> list[CallResult]:
    paths = sorted(EXAMPLES.glob(f"call_result_{run}_*.json"))
    return [CallResult.model_validate_json(p.read_bytes()) for p in paths]


def example(run: str) -> Recommendation:
    return Recommendation.model_validate_json(
        (EXAMPLES / f"recommendation_{run}.json").read_bytes()
    )


def build(
    run: str, m: Mandate | None = None, results: list[CallResult] | None = None
) -> Recommendation:
    return build_recommendation(m or mandate(run), candidates(run), results or calls(run))


def _line(ln: PlanLine) -> tuple[str, int, float, float, float]:
    return (ln.candidate_id, ln.qty, ln.unit_price, ln.shipping, ln.duties)


@pytest.mark.parametrize("run", MANDATES)
def test_rebuilds_the_example_recommendation(run: str) -> None:
    """Content's hand-made recommendations come out of the code, number for number."""
    rec, expected = build(run), example(run)
    assert len(rec.plans) == len(expected.plans)
    for got, want in zip(rec.plans, expected.plans, strict=True):
        key = [
            (ln.candidate_id, ln.qty, ln.unit_price, ln.shipping, ln.duties) for ln in got.lines
        ]
        assert key == [
            (ln.candidate_id, ln.qty, ln.unit_price, ln.shipping, ln.duties) for ln in want.lines
        ]
        assert got.landed_total == pytest.approx(want.landed_total)
        assert got.lead_time_days == want.lead_time_days
        assert got.scores == pytest.approx(want.scores, abs=0.01)
        assert got.total_score == pytest.approx(want.total_score, abs=0.01)
        assert {(d.field, d.origin) for d in got.deviations} == {
            (d.field, d.origin) for d in want.deviations
        }
        assert bool(got.split_explanation) == bool(want.split_explanation)
    assert rec.recommended_plan_index == expected.recommended_plan_index
    assert rec.weights_used == pytest.approx(expected.weights_used, abs=0.01)
    assert [nd.candidate_ids for nd in rec.needs_decision] == [
        nd.candidate_ids for nd in expected.needs_decision
    ]


def test_no_split_when_the_cheapest_delivers_everything() -> None:
    assert all(len(p.lines) == 1 for p in build("run1").plans)


def test_split_takes_the_cheapest_partial_and_fills_up() -> None:
    split = next(p for p in build("run2").plans if len(p.lines) == 2)
    assert [(ln.candidate_id, ln.qty) for ln in split.lines] == [("cand_A", 300), ("cand_B", 200)]
    assert "300 units within 10 days" in split.split_explanation


def test_no_split_when_splitting_is_not_allowed() -> None:
    rec = build("run2", mandate("run2", allow_split=False))
    assert all(len(p.lines) == 1 for p in rec.plans)


def test_a_plan_over_budget_needs_a_decision() -> None:
    rec = build("run1", mandate("run1", max_total_incl_shipping=20000))
    assert [p.lines[0].candidate_id for p in rec.plans] == ["cand_D"]
    over = [nd for nd in rec.needs_decision if nd.landed_total and nd.landed_total > 20000]
    assert {nd.candidate_ids[0] for nd in over} == {"cand_A", "cand_B"}
    assert all("budget" in nd.reason for nd in over)


def test_escalated_call_is_never_a_plan() -> None:
    results = calls("run1")
    results[0] = results[0].model_copy(
        update={"mandate_status": MandateStatus.ESCALATE, "escalation_reason": "too dear"}
    )
    rec = build("run1", results=results)
    planned = {ln.candidate_id for p in rec.plans for ln in p.lines}
    assert results[0].candidate_id not in planned
    escalated = next(nd for nd in rec.needs_decision if nd.reason == "too dear")
    assert escalated.landed_total is not None


def test_unconfirmed_tier_is_an_assumption() -> None:
    results = calls("run2")
    a = next(r for r in results if r.candidate_id == "cand_A")
    tiers = [PriceTier(min_qty=300, unit_price=41.9, confirmed=False)]
    results[results.index(a)] = a.model_copy(update={"price_tiers": tiers})
    split = next(p for p in build("run2", results=results).plans if len(p.lines) == 2)
    assert not split.lines[0].price_confirmed
    assert any("€41.90 at 300 units" in a for a in split.assumptions)


def test_nothing_fits_means_nothing_is_recommended() -> None:
    rec = build("run1", mandate("run1", max_total_incl_shipping=10000))
    assert rec.plans == [] and rec.recommended_plan_index is None
    assert rec.gaps[0].startswith("No plan meets every hard limit")
    assert "nothing is recommended" in fallback_reasoning(rec, mandate("run1"))


def test_duty_estimate_is_named() -> None:
    d_plan = build("run1").plans[0]
    assert any("3% " in a and "TARIC" in a for a in d_plan.assumptions)


# --- The reasoning step ------------------------------------------------------------------------


def _model(texts: list[str]) -> FunctionModel:
    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert info.output_tools
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, {"reasoning": texts.pop(0)})]
        )

    return FunctionModel(answer)


def test_invented_amounts_are_sent_back() -> None:
    rec, m = build("run1"), mandate("run1")
    texts = ["D is €999.99 cheaper.", "D lands at €17,637.50, €2,912.50 below A."]
    reasoning = explain(rec, m, shortlist("run1"), model=_model(texts))
    assert not texts  # asked twice
    assert reasoning.startswith("D lands at €17,637.50")


def test_llm_failure_falls_back_to_the_code_text() -> None:
    rec, m = build("run1"), mandate("run1")
    reasoning = explain(rec, m, shortlist("run1"), model=_model(["€1.23"] * 5))
    assert reasoning == fallback_reasoning(rec, m, shortlist("run1"))
    assert "€17,637.50" in reasoning and "+€2,912.50" in reasoning
