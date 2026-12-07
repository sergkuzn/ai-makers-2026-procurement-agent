"""Run the pipeline from the terminal, answering the graph's questions at the prompt.

    uv run run.py --mandate data/mandate.json            # demo Run 1
    uv run run.py --mandate data/mandate_run2.json --yes # demo Run 2, approve everything
    uv run run.py --mandate data/mandate.json --ask-confirm  # also ask to confirm the mandate

Writes the calls, the final state and the draft POs to runs/<timestamp>/. With `demo_mode` on
(data/config.json), research and calls cached in data/cache/ are replayed, the others run live;
each step's line says which ("replayed from …", "live voice", "live text").
"""

from __future__ import annotations

import argparse
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from dotenv import load_dotenv
from langgraph.types import Command

from app.calls.replay import call_origin, pick_fixtures, research_origin
from app.config import load_config
from app.contracts import Mandate, Recommendation
from app.infra.observability import setup_logfire, span
from app.paths import RUNS_DIR
from app.pipeline.graph import build_graph, make_checkpointer
from app.state import PipelineState, Question

if TYPE_CHECKING:
    from langchain_core.runnables import RunnableConfig


def ask(prompt: str, auto: str | None) -> str:
    if auto is not None:
        print(f"{prompt}{auto}  (--yes)")
        return auto
    return input(prompt).strip()


def answer_confirm_mandate(payload: dict[str, Any], auto: bool) -> dict[str, Any]:
    mandate = Mandate.model_validate(payload["mandate"])
    print(f"\n📋 Mandate: {mandate.qty} × {mandate.item_spec} → {mandate.ship_to}")
    limits = {
        "max unit price": mandate.max_unit_net,
        "budget incl. shipping": mandate.max_total_incl_shipping,
        "max lead time (days)": mandate.max_lead_time_days,
        "prepayment allowed": mandate.prepayment_allowed,
    }
    for label, value in limits.items():
        if value is not None:
            print(f"   {label}: {value}")
    choices = []
    for conflict in mandate.conflicts:
        print(f"\n⚠️  {conflict.explanation}")
        for i, option in enumerate(conflict.resolutions, 1):
            print(f"   {i}. {option.label}")
        pick = ask("Choose a number: ", "1" if auto else None)
        choices.append(conflict.resolutions[int(pick) - 1].label)
    confirmed = ask("Confirm the mandate? [y/n] ", "y" if auto else None).lower() == "y"
    return {"confirmed": confirmed, "conflict_choices": choices}


def answer_confirm_calls(payload: dict[str, Any], auto: bool) -> dict[str, Any]:
    print("\n📞 Calls to make:")
    for called in (payload.get("selection") or {}).get("called", []):
        print(f"   {called['candidate_id']} ({called['persona_id']}): {called['reason']}")
    return {"go": ask("Start the calls? [y/n] ", "y" if auto else None).lower() == "y"}


def answer_approve(payload: dict[str, Any], auto: bool) -> dict[str, Any]:
    rec = Recommendation.model_validate(payload["recommendation"])
    print("\n🧾 Recommendation")
    for i, p in enumerate(rec.plans):
        mark = "★" if i == rec.recommended_plan_index else " "
        lines = " + ".join(f"{ln.candidate_id} {ln.qty}×€{ln.unit_price:.2f}" for ln in p.lines)
        print(
            f" {mark} [{i}] {lines}: €{p.landed_total:,.2f} landed, "
            f"{p.lead_time_days} days, score {p.total_score}"
        )
    for nd in rec.needs_decision:
        print(f"   ⚖️  needs your decision: {', '.join(nd.candidate_ids)}: {nd.reason}")
    for gap in rec.gaps:
        print(f"   ❔ {gap}")
    print(f"\n{rec.reasoning}\n")
    if not rec.plans:
        ask("Nothing can be approved. Press Enter to reject. ", "" if auto else None)
        return {"approved": False}
    reply = ask("approve [plan number] / reject: ", "approve" if auto else None).split()
    if not reply or reply[0].lower() != "approve":
        return {"approved": False}
    return {"approved": True, "plan_index": int(reply[1]) if len(reply) > 1 else None}


ANSWER = {
    Question.CONFIRM_MANDATE: answer_confirm_mandate,
    Question.CONFIRM_CALLS: answer_confirm_calls,
    Question.APPROVE: answer_approve,
}


def show(node: str, update: dict[str, Any] | None) -> None:
    if not update:
        print(f"✔ {node}")
        return
    summary = []
    if shortlist := update.get("shortlist"):
        picked = shortlist.selection
        summary.append(
            f"{len(shortlist.candidates)} candidates"
            + (f", calling {[c.candidate_id for c in picked.called]}" if picked else "")
            + ("" if picked else f" ({research_origin(shortlist)})")
        )
    if results := update.get("call_results"):
        summary.extend(f"{r.candidate_id}: {r.mandate_status}" for r in results)
    if transcripts := update.get("transcripts"):
        summary.append(", ".join(f"{t.persona_id} {call_origin(t)}" for t in transcripts))
    if stopped := update.get("stopped"):
        summary.append(f"stopped: {stopped}")
    if approval := update.get("approval"):
        summary.append("approved" if approval.approved else "rejected")
    if pos := update.get("purchase_orders"):
        summary.append(f"{len(pos)} draft PO(s)")
    print(f"✔ {node}: {'; '.join(summary) or 'done'}")


def save(state: PipelineState, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    dumpable = {k: v for k, v in state.items() if k != "purchase_orders"}
    (out / "state.json").write_text(
        json.dumps(dumpable, default=lambda m: m.model_dump(mode="json"), indent=2) + "\n"
    )
    for po in state.get("purchase_orders", []):
        (out / f"po_{po.candidate_id}.md").write_text(po.markdown)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mandate", type=Path, required=True, help="a Mandate JSON file")
    parser.add_argument(
        "--fixtures",
        choices=["run1", "run2", "live"],
        help="demo cache to replay in demo_mode (default: the run whose region limit and "
        "deadline match the mandate, else live)",
    )
    parser.add_argument("--yes", action="store_true", help="answer every question with yes")
    parser.add_argument(
        "--ask-confirm", action="store_true", help="ask to confirm the mandate even if confirmed"
    )
    args = parser.parse_args()
    load_dotenv()
    setup_logfire()

    mandate = Mandate.model_validate_json(args.mandate.read_bytes())
    if args.ask_confirm:
        conflicts = [c.model_copy(update={"chosen": None}) for c in mandate.conflicts]
        mandate = mandate.model_copy(update={"confirmed_by_buyer": False, "conflicts": conflicts})
    fixtures = args.fixtures or pick_fixtures(mandate)

    graph = build_graph(load_config(), checkpointer=make_checkpointer())
    config: RunnableConfig = {"configurable": {"thread_id": str(uuid.uuid4())}}
    run_dir = RUNS_DIR / datetime.now().strftime("%Y%m%d-%H%M%S")
    inputs: PipelineState | Command[Any] = {
        "mandate": mandate,
        "fixtures": fixtures,
        "run_dir": str(run_dir),
    }
    # One Logfire trace per run: every node span (and the LLM spans inside it) nests under this.
    with span("pipeline {run}", run=run_dir.name, mandate=args.mandate.name, fixtures=fixtures):
        while True:
            for chunk in graph.stream(inputs, config, stream_mode="updates"):
                for node, update in chunk.items():
                    if node != "__interrupt__":
                        show(node, update)
            pending = graph.get_state(config)
            if not pending.next:
                break
            payload = pending.interrupts[0].value
            inputs = Command(resume=ANSWER[Question(payload["question"])](payload, args.yes))

    save(graph.get_state(config).values, run_dir)  # type: ignore[arg-type]
    print(f"\nSaved to {run_dir.relative_to(RUNS_DIR.parent)}/")


if __name__ == "__main__":
    main()
