"""The pipeline skeleton runs end to end on the demo examples, pausing where the buyer decides."""

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from langgraph.types import Command

from app.config import AppConfig
from app.contracts import Mandate, Origin
from app.pipeline.graph import build_graph, make_checkpointer
from app.state import PipelineState, Question
from tests import stubs

if TYPE_CHECKING:
    from langchain_core.runnables import RunnableConfig

DATA = Path(__file__).resolve().parent.parent / "data"
MANDATES = {"run1": "mandate.json", "run2": "mandate_run2.json"}


def mandate(run: str, *, unconfirmed: bool = False) -> Mandate:
    m = Mandate.model_validate_json((DATA / MANDATES[run]).read_bytes())
    if unconfirmed:
        conflicts = [c.model_copy(update={"chosen": None}) for c in m.conflicts]
        m = m.model_copy(update={"confirmed_by_buyer": False, "conflicts": conflicts})
    return m


def run(
    run_id: str,
    answers: dict[Question, dict[str, Any]],
    *,
    config: AppConfig | None = None,
    unconfirmed: bool = False,
) -> tuple[PipelineState, list[Question]]:
    """Run the graph, answering each question from `answers`; return final state and questions."""
    graph = build_graph(
        config or AppConfig(), checkpointer=make_checkpointer(), stages=stubs.STAGES
    )
    cfg: RunnableConfig = {"configurable": {"thread_id": str(uuid.uuid4())}}
    inputs: PipelineState | Command[Any] = {
        "mandate": mandate(run_id, unconfirmed=unconfirmed),
        "fixtures": run_id,
    }
    asked: list[Question] = []
    for _ in range(5):
        graph.invoke(inputs, cfg)
        snapshot = graph.get_state(cfg)
        if not snapshot.next:
            return snapshot.values, asked  # type: ignore[return-value]
        question = Question(snapshot.interrupts[0].value["question"])
        asked.append(question)
        inputs = Command(resume=answers[question])
    raise AssertionError("graph did not finish")


APPROVE: dict[Question, dict[str, Any]] = {Question.APPROVE: {"approved": True}}


@pytest.mark.parametrize(("run_id", "winner"), [("run1", "cand_D"), ("run2", "cand_B")])
def test_demo_runs_end_with_one_draft_po_for_the_winner(run_id: str, winner: str) -> None:
    state, asked = run(run_id, APPROVE)
    assert asked == [Question.APPROVE]
    assert [(po.candidate_id, po.qty) for po in state["purchase_orders"]] == [(winner, 500)]
    assert "DRAFT" in state["purchase_orders"][0].markdown


def test_calls_follow_the_selection() -> None:
    state, _ = run("run1", APPROVE)
    called = [t.candidate_id for t in state["transcripts"]]
    assert called == ["cand_D", "cand_A", "cand_B"]
    assert [r.candidate_id for r in state["call_results"]] == called


def test_reject_drafts_no_po() -> None:
    state, _ = run("run1", {Question.APPROVE: {"approved": False}})
    assert state["approval"].approved is False
    assert "purchase_orders" not in state


def test_buyer_may_approve_the_runner_up_split() -> None:
    state, _ = run("run2", {Question.APPROVE: {"approved": True, "plan_index": 1}})
    assert state["approval"].plan_index == 1
    assert [po.candidate_id for po in state["purchase_orders"]] == ["cand_A", "cand_B"]


def test_unconfirmed_mandate_is_confirmed_with_conflict_choice() -> None:
    answers: dict[Question, dict[str, Any]] = {
        Question.CONFIRM_MANDATE: {"confirmed": True, "conflict_choices": ["Allow air freight"]},
        **APPROVE,
    }
    state, asked = run("run1", answers, unconfirmed=True)
    assert asked == [Question.CONFIRM_MANDATE, Question.APPROVE]
    assert state["mandate"].confirmed_by_buyer
    assert state["mandate"].conflicts[0].chosen == "Allow air freight"
    assert state["mandate"].allowed_regions == []


def test_conflict_choice_applies_its_changes_as_stated() -> None:
    answers: dict[Question, dict[str, Any]] = {
        Question.CONFIRM_MANDATE: {"confirmed": True, "conflict_choices": ["EU only"]},
        **APPROVE,
    }
    state, _ = run("run1", answers, unconfirmed=True)
    mandate = state["mandate"]
    assert mandate.allowed_regions == ["EU"]
    assert mandate.provenance["allowed_regions"].origin is Origin.STATED


def test_declined_mandate_stops_before_research() -> None:
    answers = {Question.CONFIRM_MANDATE: {"confirmed": False}}
    state, _ = run("run1", answers, unconfirmed=True)
    assert state["stopped"]
    assert "shortlist" not in state


def test_conflict_choice_must_be_a_listed_resolution() -> None:
    answers = {Question.CONFIRM_MANDATE: {"confirmed": True, "conflict_choices": ["Ship by sea"]}}
    with pytest.raises(ValueError, match="not one of the resolutions"):
        run("run1", answers, unconfirmed=True)


@pytest.fixture
def confirm_calls() -> Iterator[AppConfig]:
    yield AppConfig(confirm_before_calls=True)


def test_confirm_before_calls_asks_and_can_stop(confirm_calls: AppConfig) -> None:
    state, asked = run("run1", {Question.CONFIRM_CALLS: {"go": False}}, config=confirm_calls)
    assert asked == [Question.CONFIRM_CALLS]
    assert state["stopped"]
    assert "transcripts" not in state


def test_confirm_before_calls_go_continues(confirm_calls: AppConfig) -> None:
    answers = {Question.CONFIRM_CALLS: {"go": True}, **APPROVE}
    state, asked = run("run2", answers, config=confirm_calls)
    assert asked == [Question.CONFIRM_CALLS, Question.APPROVE]
    assert state["purchase_orders"]


def test_request_text_is_read_and_correction_rereads() -> None:
    """Telegram path: text → mandate (stand-in pass 1, real pass 2); a correction re-reads."""
    graph = build_graph(AppConfig(), checkpointer=make_checkpointer(), stages=stubs.STAGES)
    cfg: RunnableConfig = {"configurable": {"thread_id": str(uuid.uuid4())}}
    text = mandate("run1").request_text
    graph.invoke({"request_text": text, "needs_reading": True}, cfg)
    first = graph.get_state(cfg).interrupts[0].value
    assert first["question"] == Question.CONFIRM_MANDATE
    assert first["mandate"]["rules_applied"] == mandate("run1").rules_applied
    graph.invoke(Command(resume={"confirmed": False, "correction": "ship by air"}), cfg)
    again = graph.get_state(cfg).interrupts[0].value
    assert again["mandate"]["request_text"].endswith("Correction: ship by air")
    graph.invoke(
        Command(resume={"confirmed": True, "conflict_choices": ["Allow air freight"]}), cfg
    )
    graph.invoke(Command(resume={"approved": True}), cfg)
    state = graph.get_state(cfg).values
    assert state["fixtures"] == "run1"
    assert [po.candidate_id for po in state["purchase_orders"]] == ["cand_D"]
    assert "DRAFT" in state["purchase_orders"][0].markdown


def test_bot_texts_render() -> None:
    from app.bot import mandate_text, recommendation_text, selection_text
    from app.contracts import Recommendation, Shortlist

    text = mandate_text(mandate("run1"))
    assert "MUST" in text and "WE ASSUMED" in text and "inferred" in text
    sl = Shortlist.model_validate_json((DATA / "examples" / "shortlist_run1.json").read_bytes())
    assert "Not called" in selection_text(sl)
    rec = Recommendation.model_validate_json(
        (DATA / "examples" / "recommendation_run1.json").read_bytes()
    )
    assert "★" in recommendation_text(rec, {c.id: c.name for c in sl.candidates})
