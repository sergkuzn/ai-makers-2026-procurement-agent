"""Criterion scores (0–10) and total scores (architecture.md → Scoring).

One set of formulas for both uses: `select` scores research hints, `plan` scores call results.
Weights and penalties come from `data/scoring.json`; the formulas are code, so the LLM never
ranks anything.

    landed_cost          10 × (reference − landed/unit) / (reference − cheapest landed/unit)
                         reference = tightest hard price limit per unit, else the dearest option
    delivery_certainty   10 − 5 × lead_time / max_lead_time_days (30 days if none)
    technical_fit        10 × share of must-have certificates that are verified
    supplier_reliability 10 × share of the candidate's research facts that are verified
    commercial_terms     10 if the preferred payment terms are met, else 6
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.contracts import Criterion, FactStatus

if TYPE_CHECKING:
    from collections.abc import Iterable

    from app.contracts import (
        CallResult,
        Candidate,
        Fact,
        Mandate,
        Origin,
        PaymentTerms,
        Plan,
        PlanLine,
    )
    from app.domain.rule_files import ScoringConfig

NO_LEAD_LIMIT_DAYS = 30


@dataclass(frozen=True)
class Option:
    """One supplier's offer (or research hint), or a split's two lines mixed, for the formulas."""

    qty: int
    landed_total: float
    lead_time_days: int
    certificates_verified: float  # 0–1
    facts_verified: float  # 0–1
    preferred_terms: float  # 0–1: 1 = meets the preferred payment terms

    @property
    def landed_per_unit(self) -> float:
        return self.landed_total / self.qty


def certificates_verified(candidate: Candidate, mandate: Mandate) -> float:
    if not mandate.must_have_certificates:
        return 1.0
    verified = {c.value for c in candidate.certificates if c.status is FactStatus.VERIFIED}
    return len(verified & set(mandate.must_have_certificates)) / len(
        mandate.must_have_certificates
    )


def facts_verified(candidate: Candidate) -> float:
    hints: list[Fact[float] | Fact[int] | None] = [
        candidate.unit_price_hint,
        candidate.stock_hint,
        candidate.lead_time_hint,
        candidate.duty_rate,
    ]
    facts = [f for f in (*hints, candidate.transport_mode, *candidate.certificates) if f]
    if not facts:
        return 0.0
    return sum(f.status is FactStatus.VERIFIED for f in facts) / len(facts)


def meets_preferred_terms(terms: PaymentTerms | None, mandate: Mandate) -> bool:
    pref = mandate.preferred_payment_terms
    if pref is None:
        return True
    if terms is None or terms.net_days < pref.net_days:
        return False
    return not pref.discount_pct or (terms.discount_pct or 0) >= pref.discount_pct


def line_option(
    line: PlanLine, candidate: Candidate, call: CallResult, mandate: Mandate
) -> Option:
    """One plan line as an Option. A partial line counts as delivered at the hard lead time."""
    lead = call.lead_time_days or 0
    if mandate.max_lead_time_days is not None and lead > mandate.max_lead_time_days:
        lead = mandate.max_lead_time_days  # its max_qty_in_time arrives within the limit
    return Option(
        qty=line.qty,
        landed_total=line.qty * line.unit_price + line.shipping + line.duties,
        lead_time_days=lead,
        certificates_verified=certificates_verified(candidate, mandate),
        facts_verified=facts_verified(candidate),
        preferred_terms=float(meets_preferred_terms(call.payment_terms, mandate)),
    )


def mix(options: list[Option]) -> Option:
    """A split as one Option: totals add up, the slowest line counts, the rest is qty-weighted."""
    qty = sum(o.qty for o in options)

    def weighted(attr: str) -> float:
        return float(sum(getattr(o, attr) * o.qty for o in options)) / qty

    return Option(
        qty=qty,
        landed_total=sum(o.landed_total for o in options),
        lead_time_days=max(o.lead_time_days for o in options),
        certificates_verified=weighted("certificates_verified"),
        facts_verified=weighted("facts_verified"),
        preferred_terms=weighted("preferred_terms"),
    )


def plan_option(
    plan: Plan, candidates: dict[str, Candidate], calls: dict[str, CallResult], mandate: Mandate
) -> Option:
    return mix(
        [
            line_option(ln, candidates[ln.candidate_id], calls[ln.candidate_id], mandate)
            for ln in plan.lines
        ]
    )


def cost_reference(mandate: Mandate, options: Iterable[Option]) -> float:
    """The landed cost per unit that scores 0 on landed_cost."""
    limits = [mandate.max_unit_net]
    if mandate.max_total_incl_shipping is not None:
        limits.append(mandate.max_total_incl_shipping / mandate.qty)
    known = [x for x in limits if x is not None]
    return min(known) if known else max(o.landed_per_unit for o in options)


def criterion_scores(
    option: Option, mandate: Mandate, cheapest: float, reference: float
) -> dict[Criterion, float]:
    """Scores 0–10, rounded to 2 decimals. `cheapest`: lowest landed/unit among the options."""
    if reference > cheapest:
        cost = 10 * (reference - option.landed_per_unit) / (reference - cheapest)
    else:
        cost = 10.0 if option.landed_per_unit <= cheapest else 0.0
    max_lead = mandate.max_lead_time_days or NO_LEAD_LIMIT_DAYS
    scores = {
        Criterion.LANDED_COST: cost,
        Criterion.DELIVERY_CERTAINTY: 10 - 5 * option.lead_time_days / max_lead,
        Criterion.TECHNICAL_FIT: 10 * option.certificates_verified,
        Criterion.SUPPLIER_RELIABILITY: 10 * option.facts_verified,
        Criterion.COMMERCIAL_TERMS: 6 + 4 * option.preferred_terms,
    }
    return {c: round(min(10.0, max(0.0, s)), 2) for c, s in scores.items()}


def score_all(options: list[Option], mandate: Mandate) -> list[dict[Criterion, float]]:
    """Score options against each other (the cheapest sets the top of the cost scale)."""
    cheapest = min(o.landed_per_unit for o in options)
    reference = cost_reference(mandate, options)
    return [criterion_scores(o, mandate, cheapest, reference) for o in options]


def total_score(
    scores: dict[Criterion, float],
    weights: dict[Criterion, float],
    deviation_origins: Iterable[Origin],
    lines: int,
    scoring: ScoringConfig,
) -> float:
    """Weighted sum minus one penalty per missed soft field and the split penalty."""
    total = sum(weights[c] * s for c, s in scores.items())
    total -= sum(scoring.soft_miss_penalty[o] for o in deviation_origins)
    if lines == 2:
        total -= scoring.split_penalty
    return round(total, 2)
