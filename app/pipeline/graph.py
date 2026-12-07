"""The pipeline as a fixed LangGraph workflow (architecture.md → Workflow graph).

    understand → intake → research → select → confirm_calls → calls → extract → plan → approval
    → draft_po

No LLM decides the route. The graph pauses with `interrupt` at three points (`Question`) and
resumes with `Command(resume=<answer as dict>)`; the CLI (run.py) and later the Telegram bot
(D12) are just two ways of answering. Every stage that talks to the outside world comes from
`app.pipeline.stages.Stages`, which tests replace with the offline stand-ins in `tests/stubs.py`.
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.errors import GraphBubbleUp
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel

from app import contracts
from app import state as state_models
from app.calls.jobs import CallJob
from app.calls.replay import call_origin, pick_fixtures, research_origin
from app.domain import offers
from app.infra.events import append_event
from app.infra.observability import span
from app.paths import RUNS_DIR
from app.pipeline.stages import Stages
from app.stages.po import draft_pos
from app.state import (
    ApprovalAnswer,
    CallsAnswer,
    MandateAnswer,
    PipelineState,
    Question,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from langgraph.checkpoint.base import BaseCheckpointSaver
    from langgraph.graph.state import CompiledStateGraph

    from app.config import AppConfig

type Update = dict[str, Any]


def _ask(question: Question, **payload: Any) -> Any:  # noqa: ANN401 - JSON from the UI
    """Pause the graph. Keep code before this call cheap: the node re-runs on resume."""
    return interrupt({"question": question.value, **payload})


# --- Nodes -----------------------------------------------------------------------------------


def make_understand(stages: Stages) -> Any:  # noqa: ANN401 - a LangGraph node
    def understand(state: PipelineState) -> Update:
        """Pass 1 + 2 (app.stages.intake): request text → unconfirmed mandate. A ready mandate
        (run.py --mandate) passes straight on."""
        if not state.get("needs_reading") and "mandate" in state:
            return {}
        return {"mandate": stages.read(state["request_text"]), "needs_reading": False}

    return understand


def intake(state: PipelineState) -> Update:
    """The buyer confirms the mandate and picks a resolution for each conflict, or replies with
    a correction, which re-reads the request. A mandate already confirmed passes straight on."""
    mandate = state["mandate"]
    if mandate.confirmed_by_buyer:
        return {}
    answer = MandateAnswer.model_validate(
        _ask(Question.CONFIRM_MANDATE, mandate=mandate.model_dump(mode="json"))
    )
    if answer.correction:
        text = f"{mandate.request_text}\nCorrection: {answer.correction}"
        return {"request_text": text, "needs_reading": True}
    if not answer.confirmed:
        return {"stopped": "The buyer did not confirm the mandate."}
    if len(answer.conflict_choices) != len(mandate.conflicts):
        raise ValueError("need exactly one choice per conflict")
    data = mandate.model_dump()
    data["confirmed_by_buyer"] = True
    for conflict, choice in zip(data["conflicts"], answer.conflict_choices, strict=True):
        conflict["chosen"] = choice
        # The chosen button's changes count as stated by the buyer ("EU only" → allowed_regions).
        for resolution in conflict["resolutions"]:
            if resolution["label"] == choice:
                for field, value in resolution["set"].items():
                    data[field] = value
                    data["provenance"][field] = {"origin": "stated", "evidence": choice}
    # Validation rejects a choice that is not a listed resolution, and any value that does not fit.
    return {"mandate": type(mandate).model_validate(data)}


def make_research(config: AppConfig, stages: Stages) -> Any:  # noqa: ANN401 - a LangGraph node
    def research(state: PipelineState) -> Update:
        """Shortlist from the cache (demo) or the web (app.stages.research); picks the cache."""
        fixtures = state.get("fixtures") or pick_fixtures(state["mandate"])
        return {
            "fixtures": fixtures,
            "shortlist": stages.research(state["mandate"], fixtures, config),
        }

    return research


def make_select(stages: Stages) -> Any:  # noqa: ANN401 - a LangGraph node
    def select(state: PipelineState) -> Update:
        """Filter, score, pick in code; the LLM writes the reasons (app.stages.selection)."""
        return {"shortlist": stages.select(state["shortlist"], state["mandate"])}

    return select


def make_confirm_calls(config: AppConfig) -> Any:  # noqa: ANN401 - a LangGraph node
    def confirm_calls(state: PipelineState) -> Update:
        """Report the call list; wait for a go only if `confirm_before_calls` is on."""
        if not config.confirm_before_calls:
            return {}
        selection = state["shortlist"].selection
        answer = CallsAnswer.model_validate(
            _ask(
                Question.CONFIRM_CALLS,
                selection=selection.model_dump(mode="json") if selection else None,
            )
        )
        return {} if answer.go else {"stopped": "The buyer stopped the run before the calls."}

    return confirm_calls


def call_jobs(state: PipelineState) -> list[CallJob]:
    """One job per selected supplier, in the selection's order."""
    selection = state["shortlist"].selection
    if selection is None:
        raise ValueError("calls need a shortlist with a selection")
    candidates = {c.id: c for c in state["shortlist"].candidates}
    run_dir = Path(state.get("run_dir") or RUNS_DIR / "unnamed")
    return [
        CallJob(
            mandate=state["mandate"],
            candidate=candidates[called.candidate_id],
            persona_id=called.persona_id,
            fixtures=state.get("fixtures", "run1"),
            run_dir=run_dir,
        )
        for called in selection.called
    ]


def make_calls(config: AppConfig, stages: Stages) -> Any:  # noqa: ANN401 - a LangGraph node
    def calls(state: PipelineState) -> Update:
        """One negotiation per selected supplier, one after another (text now, voice in D11)."""
        return {"transcripts": [stages.call(job, config) for job in call_jobs(state)]}

    return calls


def make_extract(config: AppConfig, stages: Stages) -> Any:  # noqa: ANN401 - a LangGraph node
    def extract(state: PipelineState) -> Update:
        """Transcript → CallResult for each call (app.stages.extract)."""
        jobs = {job.candidate.id: job for job in call_jobs(state)}
        results = [stages.extract(t, jobs[t.candidate_id], config) for t in state["transcripts"]]
        return {"call_results": results}

    return extract


def make_plan(stages: Stages) -> Any:  # noqa: ANN401 - a LangGraph node
    def plan(state: PipelineState) -> Update:
        """Call results → ranked plans, needs_decision, gaps (code) and reasoning (LLM)."""
        run_dir = Path(state.get("run_dir") or RUNS_DIR / "unnamed")
        rec = stages.plan(state["mandate"], state["shortlist"], state["call_results"], run_dir)
        return {"recommendation": rec}

    return plan


def approval(state: PipelineState) -> Update:
    """The only path to a PO: the buyer approves one plan (by default the recommended one)."""
    recommendation = state["recommendation"]
    answer = ApprovalAnswer.model_validate(
        _ask(Question.APPROVE, recommendation=recommendation.model_dump(mode="json"))
    )
    if not answer.approved:
        return {"approval": answer}
    index = (
        answer.plan_index
        if answer.plan_index is not None
        else recommendation.recommended_plan_index
    )
    if index is None or not 0 <= index < len(recommendation.plans):
        raise ValueError(f"no plan {index} to approve")
    return {"approval": answer.model_copy(update={"plan_index": index})}


def draft_po(state: PipelineState) -> Update:
    """One draft PO per supplier in the approved plan (app.stages.po), each marked DRAFT."""
    approval = state["approval"]
    assert approval.plan_index is not None  # approval() always resolves it when approved
    chosen = state["recommendation"].plans[approval.plan_index]
    pos = draft_pos(
        chosen,
        {c.id: c for c in state["shortlist"].candidates},
        {r.candidate_id: r for r in state.get("call_results", [])},
        state["mandate"],
        approval,
        state.get("run_dir") or str(RUNS_DIR / "unnamed"),
    )
    return {"purchase_orders": pos}


# --- Routing ---------------------------------------------------------------------------------


def _unless_stopped(next_node: str) -> Any:  # noqa: ANN401 - a LangGraph router
    def route(state: PipelineState) -> str:
        return END if state.get("stopped") else next_node

    return route


def _after_intake(state: PipelineState) -> str:
    if state.get("stopped"):
        return END
    return "understand" if state.get("needs_reading") else "research"


def _after_approval(state: PipelineState) -> str:
    return "draft_po" if state["approval"].approved else END


def make_checkpointer() -> InMemorySaver:
    """In-memory checkpointer that may restore our own models from a checkpoint.

    LangGraph only restores types on an allowlist; ours are every model and enum defined in
    app.contracts, app.domain.offers and app.state.
    """
    allowed = [
        (module.__name__, name)
        for module in (contracts, offers, state_models)
        for name, obj in vars(module).items()
        if isinstance(obj, type)
        and obj.__module__ == module.__name__
        and issubclass(obj, BaseModel | Enum)
    ]
    return InMemorySaver(serde=JsonPlusSerializer(allowed_msgpack_modules=allowed))


def _progress(state: PipelineState, name: str) -> Callable[..., None]:
    """Node progress to runs/<id>/events.jsonl (source "graph"), for the live UI (app.ui)."""
    run_dir = state.get("run_dir")

    def emit(status: str, **data: Any) -> None:  # noqa: ANN401
        if run_dir:
            append_event(
                Path(run_dir) / "events.jsonl", "graph", "node", node=name, status=status, **data
            )

    return emit


def summarize(name: str, update: Update | None) -> dict[str, Any]:
    """A short, JSON-safe digest of a node's update: what the UI shows under the node."""
    if not update:
        return {"text": "passed"}
    out: dict[str, Any] = {}
    texts: list[str] = []
    if (mandate := update.get("mandate")) is not None:
        texts.append(f"{mandate.qty} × {mandate.item_spec}"[:90])
    if (shortlist := update.get("shortlist")) is not None:
        texts.append(f"{len(shortlist.candidates)} candidates")
        if name == "research":
            out["replay"] = shortlist.replayed_from is not None
            texts.append(research_origin(shortlist))
        if shortlist.selection:
            names = {c.id: c.name for c in shortlist.candidates}
            out["called"] = [
                {
                    "candidate_id": c.candidate_id,
                    "persona_id": c.persona_id,
                    "name": names.get(c.candidate_id, c.candidate_id),
                }
                for c in shortlist.selection.called
            ]
            texts.append(f"calling {len(out['called'])}")
    if transcripts := update.get("transcripts"):
        origins = ", ".join(f"{t.persona_id} {call_origin(t)}" for t in transcripts)
        texts.append(f"{len(transcripts)} calls ({origins})")
    if results := update.get("call_results"):
        out["results"] = [
            {
                "candidate_id": r.candidate_id,
                "persona_id": r.persona_id,
                "mandate_status": str(r.mandate_status),
                "unit_price_final": r.unit_price_final,
                "lead_time_days": r.lead_time_days,
                "max_qty_in_time": r.max_qty_in_time,
            }
            for r in results
        ]
        texts.append(f"{len(results)} offers read")
    if (rec := update.get("recommendation")) is not None:
        out["plans"] = [
            {
                "suppliers": [ln.candidate_id for ln in p.lines],
                "landed_total": p.landed_total,
                "lead_time_days": p.lead_time_days,
                "score": p.total_score,
            }
            for p in rec.plans
        ]
        out["recommended"] = rec.recommended_plan_index
        texts.append(f"{len(rec.plans)} plans")
    if (approval := update.get("approval")) is not None:
        texts.append("approved" if approval.approved else "rejected")
    if pos := update.get("purchase_orders"):
        texts.append(f"{len(pos)} draft PO(s)")
    if stopped := update.get("stopped"):
        texts.append(f"stopped: {stopped}")
    if update.get("needs_reading"):
        texts.append("correction: reading again")
    out["text"] = "; ".join(texts) or "done"
    return out


def _traced(name: str, fn: Callable[[PipelineState], Update]) -> Callable[[PipelineState], Update]:
    """Run a node inside a Logfire span `node <name>`, so LLM spans nest under their stage.

    An interrupt is how a node pauses, not an error: it is marked on the span and re-raised
    after the span closes, so Logfire does not show it as a failure.
    """

    def node(state: PipelineState) -> Update:
        progress = _progress(state, name)
        progress("start")
        paused: GraphBubbleUp | None = None
        with span("node {node}", node=name) as s:
            try:
                update = fn(state)
            except GraphBubbleUp as e:
                paused = e
                if s is not None:
                    s.set_attribute("paused", True)
            except Exception as e:
                progress("error", text=str(e))
                raise
            else:
                progress("done", **summarize(name, update))
                return update
        assert paused is not None  # the try either returned or caught
        progress("waiting", text="waiting for the buyer")
        raise paused

    node.__name__ = name
    return node


def build_graph(
    config: AppConfig,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    stages: Stages | None = None,
) -> CompiledStateGraph[PipelineState, None, PipelineState, PipelineState]:
    """A checkpointer is needed for the interrupts: pass `make_checkpointer()`."""
    stages = stages or Stages()
    g = StateGraph(PipelineState)
    nodes: dict[str, Callable[[PipelineState], Update]] = {
        "understand": make_understand(stages),
        "intake": intake,
        "research": make_research(config, stages),
        "select": make_select(stages),
        "confirm_calls": make_confirm_calls(config),
        "calls": make_calls(config, stages),
        "extract": make_extract(config, stages),
        "plan": make_plan(stages),
        "approval": approval,
        "draft_po": draft_po,
    }
    for name, fn in nodes.items():
        g.add_node(name, _traced(name, fn))

    g.add_edge(START, "understand")
    g.add_edge("understand", "intake")
    g.add_conditional_edges("intake", _after_intake, ["understand", "research", END])
    g.add_edge("research", "select")
    g.add_edge("select", "confirm_calls")
    g.add_conditional_edges("confirm_calls", _unless_stopped("calls"), ["calls", END])
    g.add_edge("calls", "extract")
    g.add_edge("extract", "plan")
    g.add_edge("plan", "approval")
    g.add_conditional_edges("approval", _after_approval, ["draft_po", END])
    g.add_edge("draft_po", END)
    return g.compile(checkpointer=checkpointer)
