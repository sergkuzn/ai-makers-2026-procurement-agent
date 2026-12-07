"""Draft POs (D13): `prompts/po_template.md` filled in, one per supplier in the approved plan.

Runs only after the buyer approved a plan; every PO says "DRAFT – not sent".
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from app.domain.regions import in_eu
from app.domain.rule_files import load_company_policy
from app.infra.prompts import render, spoken
from app.paths import PROMPTS_DIR
from app.state import DraftPO

if TYPE_CHECKING:
    from app.contracts import CallResult, Candidate, Mandate, Plan, PlanLine
    from app.state import ApprovalAnswer


def _eur(x: float) -> str:
    return f"{x:,.2f}"


def draft_po(
    line: PlanLine,
    plan: Plan,
    candidate: Candidate,
    call: CallResult | None,
    mandate: Mandate,
    approval: ApprovalAnswer,
    run_dir: str,
    number: int,
) -> DraftPO:
    now = datetime.now(UTC)
    goods = line.qty * line.unit_price
    gross = goods + line.shipping + line.duties
    terms = call.payment_terms if call else None
    skonto = (terms.discount_pct or 0) / 100 * goods if terms else 0
    lead = call.lead_time_days if call and call.lead_time_days is not None else plan.lead_time_days
    open_items = [*plan.assumptions, *(call.open_questions if call else [])]
    run_id = Path(run_dir).name
    values = {
        "po_number": f"{run_id}-{number}",
        "date": now.date().isoformat(),
        "run_id": run_id,
        "approved_by": approval.approved_by,
        "approval_timestamp": now.strftime("%Y-%m-%d %H:%M UTC"),
        "conversation_id": (call.conversation_id or call.transcript_ref) if call else "n/a",
        "company_name": load_company_policy().company_name,
        "ship_to": mandate.ship_to,
        "incoterm": (call.incoterm if call else None) or mandate.ship_to,
        "transport_mode": spoken(
            call.transport_mode.value if call and call.transport_mode else None
        ),
        "supplier_name": candidate.name,
        "candidate_id": candidate.id,
        "supplier_country": candidate.country,
        "supplier_region": "EU" if in_eu(candidate.country) else "non-EU",
        "supplier_email": candidate.contact.email or "n/a",
        "supplier_phone": candidate.contact.phone or "n/a",
        "part_no": candidate.product.part_no or "n/a",
        "item_spec": mandate.item_spec,
        "qty": line.qty,
        "unit_price": _eur(line.unit_price),
        "price_confirmed_label": "confirmed on call"
        if line.price_confirmed
        else "ASSUMED – confirm",
        "items_subtotal": _eur(goods),
        "shipping": _eur(line.shipping),
        "duties": _eur(line.duties) + (" (assumed rate)" if line.duties else ""),
        "gross_landed_total": _eur(gross),
        "net_landed_total": _eur(gross - skonto),
        "lead_time_days": lead,
        "delivery_date": (now + timedelta(days=lead)).date().isoformat(),
        "payment_terms": terms.text
        if terms and terms.text
        else spoken(terms and terms.model_dump()),
        "must_have_certificates": spoken(mandate.must_have_certificates),
        "nice_to_have_certificates": spoken(mandate.nice_to_have_certificates),
        "split_explanation_or_none": plan.split_explanation or "none (single supplier)",
        "assumptions_and_open_questions": "\n".join(f"- [ ] {x}" for x in open_items)
        or "- [ ] (no open items)",
    }
    markdown = render((PROMPTS_DIR / "po_template.md").read_text(), values)
    return DraftPO(candidate_id=line.candidate_id, qty=line.qty, markdown=markdown)


def draft_pos(
    plan: Plan,
    candidates: dict[str, Candidate],
    calls: dict[str, CallResult],
    mandate: Mandate,
    approval: ApprovalAnswer,
    run_dir: str,
) -> list[DraftPO]:
    return [
        draft_po(
            ln,
            plan,
            candidates[ln.candidate_id],
            calls.get(ln.candidate_id),
            mandate,
            approval,
            run_dir,
            i,
        )
        for i, ln in enumerate(plan.lines, 1)
    ]
