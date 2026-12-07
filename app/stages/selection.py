"""Select (D10): filter, score and pick in code; an LLM only words the reasons.

architecture.md → Selection:
1. Drop candidates that break a hard requirement (spec, must-have certificate, region, price
   hint, lead time without enough stock for a partial delivery). Soft fields never filter.
2. Score the rest with app/domain/scoring.py on research hints; call the top 3, keep 1–2 reserves.
3. One reason per called and reserve candidate (LLM, code text as fallback); rejected
   candidates keep the code's reason, which names the limit they break.
Persona: candidate `cand_X` is played by `supplier_x` (demo stand-in); a candidate without a
persona file cannot be called and becomes a reserve.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from pydantic import Field
from pydantic_ai import Agent

from app.config import llm_model
from app.contracts import (
    CalledSupplier,
    Candidate,
    Contract,
    Criterion,
    Mandate,
    Selection,
    SelectionNote,
    Shortlist,
)
from app.domain.regions import in_eu, region_break
from app.domain.rule_files import load_scoring
from app.domain.scoring import Option, certificates_verified, facts_verified, score_all
from app.infra.observability import span
from app.paths import PROMPTS_DIR

if TYPE_CHECKING:
    from pydantic_ai.models import Model

logger = logging.getLogger(__name__)

CALLS = 3
RESERVES = 2
# A list price may still be negotiated under the cap: drop only hints more than 5% above it.
PRICE_HINT_TOLERANCE = 0.05
UNKNOWN_TERMS = 0.5  # commercial terms count as 6 of 10 when unknown (architecture.md)


def price_cap(mandate: Mandate) -> float | None:
    caps = [mandate.max_unit_net]
    if mandate.max_total_incl_shipping is not None:
        caps.append(mandate.max_total_incl_shipping / mandate.qty)
    known = [c for c in caps if c is not None]
    return min(known) if known else None


def hint_per_unit(c: Candidate) -> float | None:
    if c.unit_price_hint is None:
        return None
    duty = c.duty_rate.value if c.duty_rate and not in_eu(c.country) else 0.0
    return c.unit_price_hint.value * (1 + duty / 100)


def hard_break(c: Candidate, m: Mandate) -> str | None:
    """Why the candidate cannot be called, or None."""
    if c.product.spec_match is False:
        return f"Product does not match the spec ({c.product.spec_notes or c.product.name})."
    if broken := region_break(c.country, m.allowed_regions, m.excluded_regions):
        return f"{broken}."
    if c.type in m.excluded_supplier_types:
        return f"{c.type.value} suppliers are excluded."
    missing = set(m.must_have_certificates) - {f.value for f in c.certificates}
    if missing:  # an assumed certificate is not missing: the call checks it
        return f"Lacks must-have certificates: {', '.join(sorted(missing))}."
    cap, price = price_cap(m), hint_per_unit(c)
    if cap is not None and price is not None and price > cap * (1 + PRICE_HINT_TOLERANCE):
        return f"€{price:.2f}/unit is above the €{cap:.2f}/unit your limits allow."
    lead, stock = c.lead_time_hint, c.stock_hint
    if (
        m.max_lead_time_days is not None
        and lead is not None
        and lead.value > m.max_lead_time_days
        and (stock is None or stock.value < (m.min_split_qty or m.qty))
    ):
        return (
            f"{lead.value} days lead time and no stock for a partial delivery: "
            f"cannot deliver within {m.max_lead_time_days} days."
        )
    return None


def hint_option(c: Candidate, m: Mandate) -> Option:
    lead = c.lead_time_hint.value if c.lead_time_hint else 30
    covered = c.stock_hint and c.stock_hint.value >= (m.min_split_qty or m.qty)
    if m.max_lead_time_days is not None and covered:
        lead = min(lead, m.max_lead_time_days)
    price = hint_per_unit(c) or (price_cap(m) or 0) or 1.0
    return Option(
        qty=m.qty,
        landed_total=price * m.qty,
        lead_time_days=lead,
        certificates_verified=certificates_verified(c, m),
        facts_verified=facts_verified(c),
        preferred_terms=UNKNOWN_TERMS,
    )


def rank(shortlist: Shortlist, mandate: Mandate) -> tuple[list[Candidate], list[SelectionNote]]:
    """Callable candidates best first, and the rejected ones with the code's reason."""
    rejected, ok = [], []
    for c in shortlist.candidates:
        if reason := hard_break(c, mandate):
            rejected.append(SelectionNote(candidate_id=c.id, reason=reason))
        else:
            ok.append(c)
    if not ok:
        return [], rejected
    weights = load_scoring().plan_weights(mandate)
    scores = score_all([hint_option(c, mandate) for c in ok], mandate)
    totals = [sum(weights[k] * s[k] for k in Criterion) for s in scores]
    order = sorted(range(len(ok)), key=lambda i: -totals[i])
    return [ok[i] for i in order], rejected


def persona_for(c: Candidate) -> str | None:
    persona = f"supplier_{c.id.removeprefix('cand_').lower()}"
    return persona if (PROMPTS_DIR / "personas" / f"{persona}.md").exists() else None


def fallback_reason(c: Candidate) -> str:
    bits = [f"{c.type.value} in {c.country}"]
    if c.unit_price_hint:
        bits.append(f"€{c.unit_price_hint.value:.2f} list ({c.unit_price_hint.status.value})")
    if c.stock_hint:
        bits.append(f"{c.stock_hint.value} in stock ({c.stock_hint.status.value})")
    if c.lead_time_hint:
        bits.append(f"{c.lead_time_hint.value} days ({c.lead_time_hint.status.value})")
    return ", ".join(bits) + "."


class Reason(Contract):
    candidate_id: str
    reason: str = Field(description="One sentence, only facts from the input")


class Reasons(Contract):
    reasons: list[Reason]


REASON_INSTRUCTIONS = """\
You write one short sentence per supplier candidate explaining why it is called (or kept as a
reserve) for this purchase request. The choice is already made by code; do not question it.
Use only the facts given, say when a fact is assumed (unverified stock is a reason to call and
check). Mention what matters to the buyer's priorities. No invented numbers.
"""


def write_reasons(
    picked: list[tuple[Candidate, str]], mandate: Mandate, model: Model | str | None = None
) -> dict[str, str]:
    """candidate_id → reason; code text for any the LLM misses or if it fails."""
    reasons = {c.id: fallback_reason(c) for c, _ in picked}
    prompt = (
        f"Request: {mandate.request_text}\n"
        f"Priorities: {mandate.priorities.model_dump_json()}\n"
        + "\n".join(
            f"- [{role}] {c.model_dump_json(exclude={'contact', 'found_by'})}"
            for c, role in picked
        )
    )
    try:
        with span("selection reasons"):
            agent = Agent(
                model or llm_model(), output_type=Reasons, instructions=REASON_INSTRUCTIONS
            )
            for r in agent.run_sync(prompt).output.reasons:
                if r.candidate_id in reasons and r.reason.strip():
                    reasons[r.candidate_id] = r.reason.strip()
    except Exception as e:  # noqa: BLE001 - reasons are cosmetic: code text stays
        logger.warning("selection reasons LLM failed (%s): code-written reasons used", e)
    return reasons


def select(shortlist: Shortlist, mandate: Mandate, *, llm: bool = True) -> Shortlist:
    ranked, rejected = rank(shortlist, mandate)
    callable_ = [c for c in ranked if persona_for(c)]
    called, rest = callable_[:CALLS], [c for c in ranked if c not in callable_[:CALLS]]
    reserves = rest[:RESERVES]
    rejected += [
        SelectionNote(candidate_id=c.id, reason="Ranked below the called and reserve suppliers.")
        for c in rest[RESERVES:]
    ]
    picked = [(c, "call") for c in called] + [(c, "reserve") for c in reserves]
    if llm:
        reasons = write_reasons(picked, mandate)
    else:
        reasons = {c.id: fallback_reason(c) for c, _ in picked}
    if not called:
        raise ValueError("no candidate passes the hard limits: nothing to call")
    selection = Selection(
        called=[
            CalledSupplier(
                candidate_id=c.id, persona_id=persona_for(c) or "", reason=reasons[c.id]
            )
            for c in called
        ],
        reserves=[SelectionNote(candidate_id=c.id, reason=reasons[c.id]) for c in reserves],
        rejected=rejected,
    )
    return shortlist.model_copy(update={"selection": selection})
