"""Transcript → CallResult (D7): an LLM reads the call, code checks what it read.

The LLM (prompts/extract.md) fills in the fields. Code then:
- copies the call metadata itself instead of trusting the LLM to copy it;
- grounds the numbers: a price tier whose price or quantity is never said on the call stays
  `confirmed: false` (assumed); an unheard final price or shipping cost becomes an open question;
- keeps one price per tier quantity (the last one said; earlier ones were superseded);
- decides `mandate_status` with the same hard-limit checks as check_offer, so the mandate is
  enforced in code; a disagreement with the LLM is logged and code wins;
- sends the LLM back when it lists a framework or annual-volume offer without an
  `escalation_reason`, so every offer outside the agent's authority reaches the buyer.

    uv run python -m app.stages.extract runs/<id>/transcript.json               # Run 1 mandate
    uv run python -m app.stages.extract runs/<id>/transcript.json --cache run1  # also cache it
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

from dotenv import load_dotenv
from pydantic_ai import Agent, ModelRetry
from pydantic_ai.settings import ModelSettings

from app.calls.replay import cache_call
from app.config import llm_model
from app.contracts import CallResult, Candidate, Mandate, MandateStatus, Shortlist
from app.domain.offers import Offer, OfferChecker
from app.infra.events import EventLog, log_messages
from app.infra.observability import setup_logfire, span
from app.infra.text import numbers
from app.paths import DATA_DIR, PROMPTS_DIR, ROOT, repo_path
from app.state import Transcript

if TYPE_CHECKING:
    from pydantic_ai.models import Model

SETTINGS = ModelSettings(thinking="low", thinking_summary=True)
# The hard limits the LLM needs to describe the call; code decides the status itself.
HARD_LIMITS = (
    "qty",
    "min_split_qty",
    "max_unit_net",
    "max_total_incl_shipping",
    "max_lead_time_days",
    "min_payment_terms",
    "prepayment_allowed",
)
# Words that mark an offer tied to a commitment beyond this order (outside the agent's authority).
_COMMITMENT = re.compile(r"framework|annual|per year|/year|yearly|volume commitment", re.I)


# --- The LLM step ------------------------------------------------------------------------------


def build_extractor(model: Model | str) -> Agent[None, CallResult]:
    agent = Agent(
        model,
        name="extract",
        output_type=CallResult,
        instructions=(PROMPTS_DIR / "extract.md").read_text(),
        model_settings=SETTINGS,
        retries=2,
    )

    @agent.output_validator
    def _authority_offer_is_escalated(output: CallResult) -> CallResult:
        offers = " ".join([*output.alternatives_offered, *output.concessions_won, output.summary])
        if not output.escalation_reason and _COMMITMENT.search(offers):
            raise ModelRetry(
                "You list an offer tied to a framework contract or annual volume. Set "
                "escalation_reason: name its price, total and the commitment it needs."
            )
        return output

    return agent


def extract_prompt(transcript: Transcript, mandate: Mandate) -> str:
    metadata = {
        "candidate_id": transcript.candidate_id,
        "persona_id": transcript.persona_id,
        "mode": transcript.mode.value,
        "conversation_id": transcript.conversation_id,
        "transcript_ref": transcript.ref,
    }
    limits = mandate.model_dump(mode="json", include=set(HARD_LIMITS))
    lines = "\n".join(f"{t.speaker}: {t.text}" for t in transcript.turns)
    return (
        f"# Call metadata\n{json.dumps(metadata, indent=2)}\n\n"
        f"# Mandate (hard limits)\n{json.dumps(limits, indent=2)}\n\n"
        f"# Transcript\n{lines}\n"
    )


def extract(
    transcript: Transcript,
    mandate: Mandate,
    candidate: Candidate,
    *,
    model: Model | str | None = None,
    log: EventLog | None = None,
) -> CallResult:
    """Run the extraction LLM on one call, then check its result in code."""
    if not transcript.turns:
        raise ValueError(f"transcript of {transcript.persona_id} has no turns")
    with span("extract {persona_id}", persona_id=transcript.persona_id):
        run = build_extractor(model or llm_model()).run_sync(extract_prompt(transcript, mandate))
    if log:
        log_messages(log, "extract", run.new_messages())
    return reconcile(run.output, transcript, mandate, candidate, log)


# --- The code checks ---------------------------------------------------------------------------


def reconcile(
    result: CallResult,
    transcript: Transcript,
    mandate: Mandate,
    candidate: Candidate,
    log: EventLog | None = None,
) -> CallResult:
    """Metadata, grounding, mandate status and commitment escalation, decided in code."""
    data = result.model_dump()
    data.update(
        candidate_id=transcript.candidate_id,
        persona_id=transcript.persona_id,
        mode=transcript.mode,
        conversation_id=transcript.conversation_id,
        transcript_ref=transcript.ref or result.transcript_ref,
    )
    checked = CallResult.model_validate(data)
    checked = ground(checked, transcript)

    duty = candidate.duty_rate.value if candidate.duty_rate else 0.0
    status, breaks = judge(checked, mandate, duty)
    reason = checked.escalation_reason
    llm_escalated = result.mandate_status is MandateStatus.ESCALATE
    if status is MandateStatus.ESCALATE:
        framework = reason if reason and not llm_escalated else ""
        reason = (
            "Breaks a hard limit: " + "; ".join(breaks) + (f". {framework}" if framework else "")
        )
    elif llm_escalated and reason and not _COMMITMENT.search(reason):
        reason = None  # it explained the escalation that code overruled
    if not reason and (commitment := _commitment_offer(transcript)) and log:
        # The buyer agent's flag is only a hint (it has flagged a "written PO" as one): log it.
        log.emit(
            "extract", "warning", text=f"{transcript.persona_id}: no escalation, but {commitment}"
        )
    if status is not result.mandate_status and log:
        log.emit(
            "extract",
            "warning",
            text=f"{transcript.persona_id}: LLM said {result.mandate_status}, code says {status}"
            + (f" ({'; '.join(breaks)})" if breaks else ""),
        )
    checked = checked.model_copy(update={"mandate_status": status, "escalation_reason": reason})
    if log:
        log.emit(
            "extract",
            "session",
            text=f"{checked.candidate_id}: {status}, {_offer_text(checked)}",
            call_result=checked.model_dump(mode="json"),
        )
    return CallResult.model_validate(checked.model_dump())  # re-run the contract's validators


def judge(
    result: CallResult, mandate: Mandate, duty_rate_pct: float = 0
) -> tuple[MandateStatus, list[str]]:
    """Status of the best offer that needs no commitment beyond this order, and its hard breaks.

    `within`: the full quantity meets every hard limit. `partial`: every hard limit holds for the
    units deliverable in time, which are at least `min_split_qty`. Otherwise `escalate`.
    """
    if result.unit_price_final is None:
        return MandateStatus.ESCALATE, ["no unit price was agreed on the call"]
    qty = (
        mandate.qty if result.max_qty_in_time is None else min(mandate.qty, result.max_qty_in_time)
    )
    if qty == 0:
        days = mandate.max_lead_time_days
        return MandateStatus.ESCALATE, [f"no units can be delivered within {days} days"]
    offer = Offer(
        unit_price=price_at(result, qty, full=qty == mandate.qty),
        qty=qty,
        # A partial quantity is deliverable in time by definition (max_qty_in_time).
        lead_time_days=result.lead_time_days if qty == mandate.qty else None,
        shipping_cost=result.shipping_cost or 0,
        payment_terms=_terms_text(result),
        prepayment_required=bool(result.prepayment_required),
    )
    breaks = OfferChecker(mandate, duty_rate_pct=duty_rate_pct).breaks(offer)
    if breaks:
        return MandateStatus.ESCALATE, breaks
    return (MandateStatus.PARTIAL if qty < mandate.qty else MandateStatus.WITHIN), []


def price_at(result: CallResult, qty: int, *, full: bool) -> float:
    """The final price for the full order; for a partial quantity, the tier that covers it."""
    assert result.unit_price_final is not None
    tiers = [t for t in result.price_tiers if t.min_qty <= qty]
    if full or not tiers:
        return result.unit_price_final
    return max(tiers, key=lambda t: t.min_qty).unit_price


def ground(result: CallResult, transcript: Transcript) -> CallResult:
    """One price per tier quantity; unconfirm tiers and flag prices never said on the call."""
    said = numbers("\n".join(t.text for t in transcript.turns))
    questions = list(result.open_questions)
    latest = {t.min_qty: t for t in result.price_tiers}  # a later price supersedes an earlier one
    tiers = []
    for tier in sorted(latest.values(), key=lambda t: t.min_qty):
        heard = _heard(tier.unit_price, said) and _heard(tier.min_qty, said)
        if tier.confirmed and not heard:
            tier = tier.model_copy(update={"confirmed": False})
            questions.append(
                f"€{tier.unit_price:.2f} at {tier.min_qty} units was not clearly stated on the "
                "call: confirm it before ordering"
            )
        tiers.append(tier)
    final = result.unit_price_final
    if final is not None and not _heard(final, said):
        questions.append(
            f"Final price €{final:.2f} was not heard on the call: confirm it in writing"
        )
    shipping = result.shipping_cost
    if shipping and not _heard(shipping, said):
        questions.append(
            f"Shipping €{shipping:.2f} was not heard on the call: confirm it in writing"
        )
    return result.model_copy(update={"price_tiers": tiers, "open_questions": questions})


def _heard(value: float, said: set[float]) -> bool:
    return any(abs(value - n) < 0.005 for n in said)


def _terms_text(result: CallResult) -> str:
    terms = result.payment_terms
    if terms is None:
        return ""
    discount = (
        f"{terms.discount_pct:g}% {terms.discount_days} days, " if terms.discount_pct else ""
    )
    return f"{discount}net {terms.net_days}"


def _commitment_offer(transcript: Transcript) -> str | None:
    """The last offer the buyer agent checked that needed a commitment beyond this order."""
    for checked in reversed(transcript.offer_checks):
        if checked.offer.commitment_required:
            o = checked.offer
            return (
                f"€{o.unit_price:.2f}/unit for {o.qty} units (€{checked.result.landed_total:,.2f} "
                "landed) only with a commitment beyond this order (framework contract or volume): "
                "the buyer agent flagged it as outside its authority"
            )
    return None


def _offer_text(r: CallResult) -> str:
    price = f"€{r.unit_price_final:.2f}/unit" if r.unit_price_final else "no price"
    qty = f", {r.max_qty_in_time} in time" if r.max_qty_in_time is not None else ""
    days = f", {r.lead_time_days} days" if r.lead_time_days is not None else ""
    return price + qty + days


# --- CLI ---------------------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("transcript", type=Path, help="a transcript.json from a call")
    parser.add_argument("--mandate", type=Path, default=DATA_DIR / "mandate.json")
    parser.add_argument(
        "--shortlist", type=Path, default=DATA_DIR / "examples/shortlist_run1.json"
    )
    parser.add_argument("--cache", choices=["run1", "run2"], help="also cache the call for demo")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    setup_logfire()

    transcript = Transcript.model_validate_json(args.transcript.read_bytes())
    if not transcript.ref:
        transcript = transcript.model_copy(update={"ref": repo_path(args.transcript)})
    mandate = Mandate.model_validate_json(args.mandate.read_bytes())
    shortlist = Shortlist.model_validate_json(args.shortlist.read_bytes())
    candidate = next(c for c in shortlist.candidates if c.id == transcript.candidate_id)
    with EventLog(args.transcript.parent / "events.jsonl") as log:
        result = extract(transcript, mandate, candidate, log=log)
    out = args.transcript.parent / "call_result.json"
    out.write_text(result.model_dump_json(indent=2) + "\n")
    print(result.model_dump_json(indent=2))
    if args.cache:
        print(f"cached in {repo_path(cache_call(args.transcript.parent, args.cache, transcript))}")


if __name__ == "__main__":
    main()
