"""Call results → Recommendation (D8, architecture.md → Plan building).

Code builds and ranks the plans; the LLM only writes `reasoning`:
- one single-supplier plan per supplier that can deliver the full quantity in time;
- at most one split, only when the cheapest supplier per unit is `partial`: it takes what it can
  deliver in time, the cheapest other supplier with enough capacity takes the rest;
- each line priced at its quantity's tier (an unconfirmed tier becomes an assumption), duties from
  the candidate's `duty_rate` on the goods value (non-EU only);
- every soft field a plan misses is a deviation, with the field's provenance as origin;
- a plan that breaks a hard limit, an escalated call and every offer outside the agent's authority
  go to `needs_decision`, never into the ranking;
- scores and ranking from app/domain/scoring.py with the mandate's priority-scaled weights.

The reasoning LLM (prompts/recommendation.md) gets only numbers code computed, including the
differences between plans; a € amount it writes that is not among them is sent back. If the LLM
fails, a plain code-written text is used instead, so the buyer always gets a recommendation.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic_ai import Agent, ModelRetry
from pydantic_ai.settings import ModelSettings

from app.config import llm_model
from app.contracts import (
    CallResult,
    Candidate,
    Contract,
    Criterion,
    Deviation,
    FactStatus,
    MandateStatus,
    NeedsDecision,
    Origin,
    Plan,
    PlanLine,
    Recommendation,
)
from app.domain.offers import landed_cost
from app.domain.regions import countries, in_eu, region_break
from app.domain.rule_files import load_scoring
from app.domain.scoring import (
    Option,
    line_option,
    meets_preferred_terms,
    mix,
    score_all,
    total_score,
)
from app.infra.events import EventLog, log_messages
from app.infra.observability import span
from app.infra.text import numbers
from app.paths import PROMPTS_DIR

if TYPE_CHECKING:
    from pydantic_ai.models import Model

    from app.contracts import Mandate, Shortlist
    from app.domain.rule_files import ScoringConfig

SETTINGS = ModelSettings(thinking="low", thinking_summary=True)
EXPLAINED_PLANS = 3  # the LLM explains the top plans only
_EURO = re.compile(r"€\s?(\d+(?:,\d{3})*(?:\.\d+)?)")


# --- Building the plans ------------------------------------------------------------------------


@dataclass(frozen=True)
class CallOffer:
    """One usable call with its candidate: what a plan line can be built from."""

    candidate: Candidate
    call: CallResult
    capacity: int  # units deliverable within the hard lead time

    @property
    def name(self) -> str:
        return self.candidate.name


def capacity(call: CallResult, mandate: Mandate) -> int:
    if call.max_qty_in_time is None:
        return mandate.qty
    return min(call.max_qty_in_time, mandate.qty)


def make_line(offer: CallOffer, qty: int, mandate: Mandate) -> PlanLine:
    """A line priced at its quantity: the final price for the full order, else its tier."""
    call = offer.call
    assert call.unit_price_final is not None  # usable offers always have one
    tiers = [t for t in call.price_tiers if t.min_qty <= qty]
    tier = max(tiers, key=lambda t: t.min_qty) if tiers else None
    if qty >= mandate.qty:
        price = call.unit_price_final
        confirmed = tier.confirmed if tier and tier.min_qty == qty else True
    elif tier:
        price, confirmed = tier.unit_price, tier.confirmed
    else:  # no price said for this quantity: the full-order price is a guess
        price, confirmed = call.unit_price_final, False
    goods = qty * price
    duty = offer.candidate.duty_rate
    duties = goods * duty.value / 100 if duty and not in_eu(offer.candidate.country) else 0
    return PlanLine(
        candidate_id=offer.candidate.id,
        qty=qty,
        unit_price=price,
        shipping=call.shipping_cost or 0,
        duties=round(duties, 2),
        price_confirmed=confirmed,
    )


def _option(line: PlanLine, offers: dict[str, CallOffer], mandate: Mandate) -> Option:
    o = offers[line.candidate_id]
    return line_option(line, o.candidate, o.call, mandate)


def line_landed(line: PlanLine) -> float:
    return round(line.qty * line.unit_price + line.shipping + line.duties, 2)


def usable_offers(
    mandate: Mandate, candidates: dict[str, Candidate], calls: list[CallResult]
) -> list[CallOffer]:
    """Calls whose best offer is within the mandate (full or partial), cheapest per unit first."""
    offers = [
        CallOffer(candidates[c.candidate_id], c, capacity(c, mandate))
        for c in calls
        if c.mandate_status is not MandateStatus.ESCALATE and c.unit_price_final is not None
    ]
    offers = [o for o in offers if o.capacity > 0]
    return sorted(offers, key=lambda o: per_unit(o, o.capacity, mandate))


def per_unit(offer: CallOffer, qty: int, mandate: Mandate) -> float:
    return line_landed(make_line(offer, qty, mandate)) / qty


def draft_plans(mandate: Mandate, offers: list[CallOffer]) -> list[tuple[list[PlanLine], str]]:
    """(lines, split_explanation) for every single plan and at most one capacity split."""
    drafts: list[tuple[list[PlanLine], str]] = [
        ([make_line(o, mandate.qty, mandate)], "") for o in offers if o.capacity >= mandate.qty
    ]
    if not offers or not mandate.allow_split or mandate.max_suppliers < 2:
        return drafts
    cheapest = offers[0]
    if cheapest.capacity >= mandate.qty:
        return drafts  # the cheapest can deliver everything: no reason to split
    rest = mandate.qty - cheapest.capacity
    others = [o for o in offers[1:] if o.capacity >= rest]
    if not others:
        return drafts
    second = min(others, key=lambda o: per_unit(o, rest, mandate))
    days = mandate.max_lead_time_days
    within = f" within {days} days" if days else " in time"
    explanation = (
        f"{cheapest.name} is the cheapest but can deliver only {cheapest.capacity} units{within}; "
        f"{second.name} supplies the other {rest}."
    )
    lines = [make_line(cheapest, cheapest.capacity, mandate), make_line(second, rest, mandate)]
    drafts.append((lines, explanation))
    return drafts


# --- Hard limits, deviations, assumptions ------------------------------------------------------


def hard_breaks(
    lines: list[PlanLine], landed: float, lead: int, offers: dict[str, CallOffer], mandate: Mandate
) -> list[str]:
    """Every hard field the plan breaks, in words."""
    m, out = mandate, []
    if m.max_total_incl_shipping is not None and landed > m.max_total_incl_shipping + 0.005:
        out.append(f"€{landed:,.2f} landed is above the €{m.max_total_incl_shipping:,.2f} budget")
    if m.max_lead_time_days is not None and lead > m.max_lead_time_days:
        out.append(f"{lead} days is beyond the {m.max_lead_time_days}-day limit")
    for line in lines:
        o = offers[line.candidate_id]
        c, call = o.candidate, o.call
        if m.max_unit_net is not None and line.unit_price > m.max_unit_net:
            out.append(f"{o.name}: €{line.unit_price:.2f}/unit is above €{m.max_unit_net:.2f}")
        if call.prepayment_required and m.prepayment_allowed is False:
            out.append(f"{o.name} requires prepayment, against company policy")
        terms, floor = call.payment_terms, m.min_payment_terms
        if floor and terms and terms.net_days < floor.net_days:
            out.append(f"{o.name}: net {terms.net_days} is shorter than {floor.text}")
        if broken := region_break(c.country, m.allowed_regions, m.excluded_regions):
            out.append(f"{o.name}: {broken}")
        if c.type in m.excluded_supplier_types:
            out.append(f"{o.name}: {c.type.value} suppliers are excluded")
        offered = {f.value for f in c.certificates}  # an assumed certificate is not missing
        missing = [x for x in m.must_have_certificates if x not in offered]
        if missing:
            out.append(f"{o.name} lacks {', '.join(missing)}")
        if len(lines) == 2 and m.min_split_qty and line.qty < m.min_split_qty:
            out.append(f"{o.name}: {line.qty} units is below the {m.min_split_qty}-unit minimum")
    return out


def _line_text(line: PlanLine, offers: dict[str, CallOffer]) -> str:
    return f"{offers[line.candidate_id].name} {line.qty} × €{line.unit_price:.2f}"


def _names(offers: list[CallOffer]) -> str:
    return " and ".join(o.name for o in offers)


def deviations(
    lines: list[PlanLine], landed: float, lead: int, offers: dict[str, CallOffer], mandate: Mandate
) -> list[Deviation]:
    """Each soft field the plan misses, once per field, with that field's provenance."""
    m = mandate
    in_plan = [offers[ln.candidate_id] for ln in lines]
    found: dict[str, str] = {}
    per_unit_landed = landed / m.qty
    if m.target_unit_net is not None and per_unit_landed > m.target_unit_net + 0.005:
        found["target_unit_net"] = (
            f"Target €{m.target_unit_net:.2f}/unit; this plan lands at €{per_unit_landed:.2f}/unit"
        )
    if m.preferred_lead_time_days is not None and lead > m.preferred_lead_time_days:
        found["preferred_lead_time_days"] = (
            f"Preferred {m.preferred_lead_time_days} days; this plan takes {lead}"
        )
    if pref := m.preferred_payment_terms:
        short = [o for o in in_plan if not meets_preferred_terms(o.call.payment_terms, m)]
        if short:
            offered = "; ".join(
                f"{o.name}: {o.call.payment_terms.text if o.call.payment_terms else 'none stated'}"
                for o in short
            )
            found["preferred_payment_terms"] = f"Preferred {pref.text}; offered {offered}"
    if m.preferred_regions:
        preferred = countries(m.preferred_regions)
        outside = [o for o in in_plan if o.candidate.country not in preferred]
        if outside:
            found["preferred_regions"] = (
                f"Preferred {', '.join(m.preferred_regions)}; "
                + ", ".join(f"{o.name} is in {o.candidate.country}" for o in outside)
            )
    if m.preferred_supplier_types:
        other = [o for o in in_plan if o.candidate.type not in m.preferred_supplier_types]
        if other:
            wanted = " or ".join(t.value for t in m.preferred_supplier_types)
            found["preferred_supplier_types"] = f"Preferred {wanted}; " + ", ".join(
                f"{o.name} is a {o.candidate.type.value}" for o in other
            )
    missing = []
    for cert in m.nice_to_have_certificates:
        lacking = [o for o in in_plan if cert not in {f.value for f in o.candidate.certificates}]
        if lacking:
            missing.append(f"{cert} not offered by {_names(lacking)}")
    if missing:
        found["nice_to_have_certificates"] = "; ".join(missing)
    return [Deviation(field=f, origin=_origin(f, mandate), detail=d) for f, d in found.items()]


def _origin(field: str, mandate: Mandate) -> Origin:
    entry = mandate.provenance.get(field)
    return entry.origin if entry else Origin.STATED


def assumptions(
    lines: list[PlanLine], offers: dict[str, CallOffer], mandate: Mandate
) -> list[str]:
    """What must be confirmed before ordering: estimates, unverified facts, open call questions."""
    out = []
    for line in lines:
        o = offers[line.candidate_id]
        duty = o.candidate.duty_rate
        if not in_eu(o.candidate.country):
            if duty is None:
                out.append(f"No import duty rate known for {o.name}: landed cost excludes duties")
            elif duty.status is FactStatus.ASSUMED:
                out.append(
                    f"Import duty of {duty.value:g}% on {o.name}'s goods value "
                    f"(€{line.duties:,.2f}) is our estimate, not checked in TARIC"
                )
        for cert in o.candidate.certificates:
            if cert.value in mandate.must_have_certificates and cert.status is FactStatus.ASSUMED:
                out.append(f"{o.name}'s {cert.value} is not verified: get it in writing")
        if not line.price_confirmed:
            out.append(
                f"Confirm {o.name}'s price of €{line.unit_price:.2f} at {line.qty} units "
                "before ordering"
            )
        out.extend(f"{o.name}: {q}" for q in o.call.open_questions)
    return list(dict.fromkeys(out))


# --- needs_decision and gaps -------------------------------------------------------------------


def call_decisions(
    mandate: Mandate, candidates: dict[str, Candidate], calls: list[CallResult]
) -> list[NeedsDecision]:
    """Escalated calls and offers outside the agent's authority (framework, annual volume)."""
    out = []
    for call in calls:
        if not call.escalation_reason:
            continue
        name = candidates[call.candidate_id].name
        landed = None
        if call.mandate_status is MandateStatus.ESCALATE and call.unit_price_final:
            duty = candidates[call.candidate_id].duty_rate
            rate = duty.value if duty and not in_eu(candidates[call.candidate_id].country) else 0
            landed = landed_cost(call.unit_price_final, mandate.qty, call.shipping_cost or 0, rate)
            description = f"{name}: best offer breaks a hard limit"
        else:
            description = f"{name}: an offer outside the agent's authority"
        out.append(
            NeedsDecision(
                candidate_ids=[call.candidate_id],
                description=description,
                landed_total=landed,
                reason=call.escalation_reason,
            )
        )
    return out


def gaps(mandate: Mandate, candidates: dict[str, Candidate], calls: list[CallResult]) -> list[str]:
    out = [f"{candidates[c.candidate_id].name}: {q}" for c in calls for q in c.open_questions]
    called = [candidates[c.candidate_id] for c in calls]
    for cert in mandate.nice_to_have_certificates:
        if not any(cert in {f.value for f in c.certificates} for c in called):
            out.append(f"No supplier called offers {cert}")
    return list(dict.fromkeys(out))


# --- The recommendation ------------------------------------------------------------------------


def build_recommendation(
    mandate: Mandate,
    candidates: dict[str, Candidate],
    calls: list[CallResult],
    scoring: ScoringConfig | None = None,
) -> Recommendation:
    """Plans, scores, ranking, needs_decision and gaps, all in code. `reasoning` is left empty."""
    scoring = scoring or load_scoring()
    weights = scoring.plan_weights(mandate)
    offers = usable_offers(mandate, candidates, calls)
    by_id = {o.candidate.id: o for o in offers}
    decisions = call_decisions(mandate, candidates, calls)
    drafts: list[tuple[list[PlanLine], str, Option]] = []
    for lines, split in draft_plans(mandate, offers):
        option = mix([_option(ln, by_id, mandate) for ln in lines])
        landed = round(option.landed_total, 2)
        breaks = hard_breaks(lines, landed, option.lead_time_days, by_id, mandate)
        if not breaks:
            drafts.append((lines, split, option))
            continue
        decisions.append(
            NeedsDecision(
                candidate_ids=[ln.candidate_id for ln in lines],
                description=" + ".join(_line_text(ln, by_id) for ln in lines),
                landed_total=landed,
                reason="Breaks a hard limit: " + "; ".join(breaks),
            )
        )

    plans = []
    all_scores = score_all([o for *_, o in drafts], mandate) if drafts else []
    for (lines, split, option), scores in zip(drafts, all_scores, strict=True):
        landed, lead = round(option.landed_total, 2), option.lead_time_days
        devs = deviations(lines, landed, lead, by_id, mandate)
        origins = [d.origin for d in devs]
        plans.append(
            Plan(
                lines=lines,
                landed_total=landed,
                lead_time_days=lead,
                scores=scores,
                total_score=total_score(scores, weights, origins, len(lines), scoring),
                split_explanation=split,
                deviations=devs,
                assumptions=assumptions(lines, by_id, mandate),
            )
        )
    ranked = sorted(plans, key=lambda p: p.total_score, reverse=True)
    out_gaps = gaps(mandate, candidates, calls)
    if not ranked:
        out_gaps.insert(0, "No plan meets every hard limit: nothing can be recommended")
    return Recommendation(
        plans=ranked,
        weights_used={c: round(w, 4) for c, w in weights.items()},
        recommended_plan_index=0 if ranked else None,
        reasoning="",
        needs_decision=decisions,
        gaps=out_gaps,
    )


# --- The reasoning text ------------------------------------------------------------------------


class Explanation(Contract):
    reasoning: str


def explain_context(
    rec: Recommendation, mandate: Mandate, shortlist: Shortlist | None = None
) -> dict[str, Any]:
    """Everything the LLM may say, with every number it may need already computed."""
    names = {c.id: c.name for c in shortlist.candidates} if shortlist else {}
    best = rec.plans[0].landed_total if rec.plans else None

    def plan_view(i: int, p: Plan) -> dict[str, Any]:
        view = p.model_dump(mode="json", exclude={"scores"})
        for line in view["lines"]:
            line["supplier"] = names.get(line["candidate_id"], line["candidate_id"])
        view["rank"] = i + 1
        view["recommended"] = i == rec.recommended_plan_index
        view["landed_per_unit"] = round(p.landed_total / mandate.qty, 2)
        if best is not None and i:
            view["more_than_recommended"] = round(p.landed_total - best, 2)
        return view

    decisions = []
    for nd in rec.needs_decision:
        view = nd.model_dump(mode="json")
        view["suppliers"] = [names.get(c, c) for c in nd.candidate_ids]
        if best is not None and nd.landed_total is not None:
            view["more_than_recommended"] = round(nd.landed_total - best, 2)
        decisions.append(view)
    selection = shortlist.selection if shortlist else None
    return {
        "request_text": mandate.request_text,
        "priorities": mandate.priorities.model_dump(mode="json"),
        "weights_used_pct": {c.value: round(w * 100) for c, w in rec.weights_used.items()},
        "plans": [plan_view(i, p) for i, p in enumerate(rec.plans[:EXPLAINED_PLANS])],
        "needs_decision": decisions,
        "gaps": rec.gaps,
        "not_called": [
            {"supplier": names.get(n.candidate_id, n.candidate_id), "reason": n.reason}
            for n in (selection.rejected if selection else [])
        ],
    }


def build_explainer(model: Model | str, allowed: set[float]) -> Agent[None, Explanation]:
    agent = Agent(
        model,
        name="recommendation",
        output_type=Explanation,
        instructions=(PROMPTS_DIR / "recommendation.md").read_text(),
        model_settings=SETTINGS,
        retries=2,
    )

    @agent.output_validator
    def _only_computed_amounts(output: Explanation) -> Explanation:
        invented = [m for m in _EURO.findall(output.reasoning) if not _known(m, allowed)]
        if invented:
            raise ModelRetry(
                f"These amounts are not in the input: {', '.join('€' + x for x in invented)}. "
                "Use only the numbers given (differences are in more_than_recommended)."
            )
        return output

    return agent


def _known(amount: str, allowed: set[float]) -> bool:
    value = float(amount.replace(",", ""))
    return any(abs(value - a) < 0.005 for a in allowed)


def explain(
    rec: Recommendation,
    mandate: Mandate,
    shortlist: Shortlist | None = None,
    *,
    model: Model | str | None = None,
    log: EventLog | None = None,
) -> str:
    """The LLM's reasoning text; the code-written text if the LLM fails."""
    context = explain_context(rec, mandate, shortlist)
    text = json.dumps(context, indent=2, ensure_ascii=False)
    try:
        with span("explain recommendation"):
            agent = build_explainer(model or llm_model(), numbers(text))
            run = agent.run_sync(f"# Recommendation (computed by code)\n{text}\n")
    except Exception as e:  # noqa: BLE001 - any LLM failure falls back to the code text
        if log:
            log.emit("plan", "warning", text=f"reasoning LLM failed ({e}): code text used")
        return fallback_reasoning(rec, mandate, shortlist)
    if log:
        log_messages(log, "plan", run.new_messages())
    return run.output.reasoning


def fallback_reasoning(
    rec: Recommendation, mandate: Mandate, shortlist: Shortlist | None = None
) -> str:
    """A plain explanation written by code, from the same numbers the LLM gets."""
    names = {c.id: c.name for c in shortlist.candidates} if shortlist else {}

    def describe(p: Plan) -> str:
        lines = " + ".join(
            f"{ln.qty} from {names.get(ln.candidate_id, ln.candidate_id)}" for ln in p.lines
        )
        return f"{lines}: €{p.landed_total:,.2f} landed, {p.lead_time_days} days"

    top = max(rec.weights_used, key=lambda c: rec.weights_used[c])
    evidence = mandate.priorities.evidence.get(top)
    because = f' because you said "{evidence}"' if evidence else ""
    parts = [f"Weighted towards {_label(top)} ({rec.weights_used[top]:.0%}){because}."]
    if rec.plans:
        best = rec.plans[0]
        parts.append(f"Recommended: {describe(best)}.")
        if best.split_explanation:
            parts.append(best.split_explanation)
        for p in rec.plans[1:EXPLAINED_PLANS]:
            diff = p.landed_total - best.landed_total
            sign = "+" if diff >= 0 else "−"
            parts.append(f"Alternative: {describe(p)} ({sign}€{abs(diff):,.2f}).")
            if p.split_explanation:
                parts.append(p.split_explanation)
        if best.assumptions:
            parts.append("Before ordering: " + "; ".join(best.assumptions) + ".")
    else:
        parts.append("No plan meets every hard limit, so nothing is recommended.")
    for nd in rec.needs_decision:
        parts.append(f"Needs your decision: {nd.description}. {nd.reason}")
    return " ".join(parts)


def _label(criterion: Criterion) -> str:
    return criterion.value.replace("_", " ")


def plan(
    mandate: Mandate,
    shortlist: Shortlist,
    calls: list[CallResult],
    *,
    model: Model | str | None = None,
    log: EventLog | None = None,
) -> Recommendation:
    """The plan stage: build the recommendation in code, then let the LLM explain it."""
    candidates = {c.id: c for c in shortlist.candidates}
    rec = build_recommendation(mandate, candidates, calls)
    reasoning = explain(rec, mandate, shortlist, model=model, log=log)
    return rec.model_copy(update={"reasoning": reasoning})
