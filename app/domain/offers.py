"""check_offer and landed cost (architecture.md → check_offer). Code, not the LLM, keeps the
buyer agent inside the mandate.

One `OfferChecker` per call: it remembers which hard-limit fixes and which levers the agent has
already asked for, so a break is countered once (and with each lever that could fix it) before it
escalates, and each lever is pulled once.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from app.contracts import Contract, Lever, PaymentTerms

if TYPE_CHECKING:
    from app.contracts import Mandate


class Decision(StrEnum):
    ACCEPT = "accept"  # within the mandate and nothing left to ask
    COUNTER = "counter"  # ask for `suggested_ask`, then check the new offer
    ESCALATE = "escalate"  # a hard limit stays broken: "I need to check with my buyer"


class Offer(BaseModel):
    """What the supplier offered, as the buyer agent passes it to check_offer."""

    model_config = ConfigDict(extra="ignore")  # the voice tool may send more fields

    unit_price: float = Field(gt=0, description="Net EUR per unit, as offered")
    qty: int = Field(gt=0, description="Units this price and lead time are for")
    lead_time_days: int | None = Field(
        default=None, ge=0, description="Days until delivery at our site; null if not said yet"
    )
    shipping_cost: float = Field(default=0, ge=0, description="EUR per order; 0 if free/included")
    payment_terms: str = Field(
        default="", description='As the supplier said them, e.g. "net 30", "2% 10 days, net 30"'
    )
    prepayment_required: bool = False
    commitment_required: bool = Field(
        default=False,
        description="True only if the supplier ties this price to a framework contract or an "
        "annual volume beyond this order. A written purchase order, stock availability or "
        "payment terms are not commitments.",
    )


class OfferCheck(Contract):
    decision: Decision
    partial: bool = Field(description="A usable partial quantity: a split candidate")
    reason: str
    suggested_ask: str = Field(description="What to ask for next; empty on accept")
    landed_total: float
    landed_per_unit: float
    hard_breaks: list[str] = Field(default_factory=list)
    soft_misses: list[str] = Field(default_factory=list)


class CheckedOffer(Contract):
    """One check_offer call: what the buyer agent passed in and what it was told."""

    offer: Offer
    result: OfferCheck


def landed_cost(
    unit_price: float,
    qty: int,
    shipping: float = 0,
    duty_rate_pct: float = 0,
    skonto_pct: float = 0,
) -> float:
    """Primer formula: goods + shipping + duties − Skonto (pass skonto_pct only if it is taken).

    Duties are charged on the goods value, as in the demo examples.
    """
    goods = unit_price * qty
    return round(goods + shipping + goods * duty_rate_pct / 100 - goods * skonto_pct / 100, 2)


_NET = re.compile(r"net\s*(\d+)", re.IGNORECASE)
_DISCOUNT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%\s*(?:[a-z]+\s+){0,3}(\d+)\s*days?", re.IGNORECASE)


def parse_payment_terms(text: str) -> PaymentTerms | None:
    """'2% 10 days, net 30' → PaymentTerms; None when no net days are named."""
    net = _NET.search(text)
    if not net:
        return None
    discount = _DISCOUNT.search(text)
    return PaymentTerms(
        net_days=int(net[1]),
        discount_pct=float(discount[1].replace(",", ".")) if discount else None,
        discount_days=int(discount[2]) if discount else None,
        text=text,
    )


@dataclass(frozen=True)
class _Break:
    kind: str
    text: str
    ask: str


# Levers that can still fix a hard break once its direct fix was asked for.
_FIXED_BY: dict[str, set[Lever]] = {
    "budget": {Lever.PRICE, Lever.FREE_FREIGHT},
    "max_unit_net": {Lever.PRICE},
    "lead_time": {Lever.SPLIT_DELIVERY},
    "quantity": {Lever.SPLIT_DELIVERY},
    "prepayment": {Lever.PAYMENT_TERMS},
    "payment_terms": {Lever.PAYMENT_TERMS},
}


@dataclass
class OfferChecker:
    mandate: Mandate
    duty_rate_pct: float = 0  # non-EU suppliers: from the shortlist's duty_rate fact
    asked: set[str] = field(default_factory=set)  # break kinds and lever names already asked for
    history: list[CheckedOffer] = field(default_factory=list)  # every check, kept with the call

    def __call__(self, offer: Offer) -> OfferCheck:
        result = self._decide(offer)
        self.history.append(CheckedOffer(offer=offer, result=result))
        return result

    def breaks(self, offer: Offer) -> list[str]:
        """The hard limits this offer breaks. Asks nothing and changes no state."""
        _, per_unit, partial, terms = self._measure(offer)
        return [b.text for b in self._hard_breaks(offer, per_unit, terms, partial)]

    def _measure(self, offer: Offer) -> tuple[float, float, bool, PaymentTerms | None]:
        m = self.mandate
        landed = landed_cost(offer.unit_price, offer.qty, offer.shipping_cost, self.duty_rate_pct)
        per_unit = round(landed / offer.qty, 2)
        partial = m.allow_split and offer.qty < m.qty and offer.qty >= (m.min_split_qty or 1)
        return landed, per_unit, partial, parse_payment_terms(offer.payment_terms)

    def _decide(self, offer: Offer) -> OfferCheck:
        landed, per_unit, partial, terms = self._measure(offer)
        breaks = self._hard_breaks(offer, per_unit, terms, partial)
        soft = self._soft_misses(offer, per_unit, terms)

        def result(decision: Decision, reason: str, ask: str = "") -> OfferCheck:
            return OfferCheck(
                decision=decision,
                partial=partial,
                reason=reason,
                suggested_ask=ask,
                landed_total=landed,
                landed_per_unit=per_unit,
                hard_breaks=[b.text for b in breaks],
                soft_misses=soft,
            )

        if offer.commitment_required:
            return result(
                Decision.ESCALATE,
                "The offer needs a commitment beyond this order (framework contract or volume), "
                "which is outside your authority. Say you need to check with your buyer.",
            )
        if breaks:
            for b in breaks:
                if b.kind not in self.asked:
                    self.asked.add(b.kind)
                    return result(Decision.COUNTER, f"Breaks a hard limit: {b.text}.", b.ask)
            for b in breaks:
                lever = self._next_lever(offer, terms, only=_FIXED_BY.get(b.kind, set()))
                if lever:
                    return result(Decision.COUNTER, f"Still breaks: {b.text}.", lever)
            return result(
                Decision.ESCALATE,
                "Still breaks a hard limit after asking: "
                + "; ".join(b.text for b in breaks)
                + ". Say you need to check with your buyer, and close politely.",
            )
        lever = self._next_lever(offer, terms)
        within = "Within the mandate"
        missing = f"; misses: {', '.join(soft)}" if soft else ""
        if lever:
            return result(Decision.COUNTER, f"{within}{missing}. Try the next lever.", lever)
        return result(Decision.ACCEPT, f"{within}{missing}. All levers used: note it as final.")

    def _hard_breaks(
        self, offer: Offer, per_unit: float, terms: PaymentTerms | None, partial: bool
    ) -> list[_Break]:
        m, out = self.mandate, []
        if offer.prepayment_required and m.prepayment_allowed is False:
            need = m.min_payment_terms.text if m.min_payment_terms else "payment after delivery"
            out.append(
                _Break(
                    "prepayment",
                    "prepayment is against company policy",
                    f"Company policy does not allow prepayment: ask them to drop it "
                    f"({need} instead).",
                )
            )
        if m.max_unit_net is not None and offer.unit_price > m.max_unit_net:
            out.append(
                _Break(
                    "max_unit_net",
                    f"€{offer.unit_price:.2f}/unit is above the €{m.max_unit_net:.2f} maximum",
                    f"Ask for a unit price of at most €{m.max_unit_net:.2f}.",
                )
            )
        if m.max_total_incl_shipping is not None:
            limit = m.max_total_incl_shipping / m.qty
            if per_unit > limit:
                out.append(
                    _Break(
                        "budget",
                        f"landed cost €{per_unit:.2f}/unit is above the €{limit:.2f}/unit "
                        "budget incl. shipping and duties",
                        "Ask for a lower unit price or free shipping to fit the budget.",
                    )
                )
        if (
            m.max_lead_time_days is not None
            and offer.lead_time_days is not None
            and offer.lead_time_days > m.max_lead_time_days
        ):
            out.append(
                _Break(
                    "lead_time",
                    f"{offer.lead_time_days} days is beyond the {m.max_lead_time_days}-day limit",
                    f"Ask for faster transport (e.g. air freight), or how many units they "
                    f"can deliver within {m.max_lead_time_days} days.",
                )
            )
        if terms and m.min_payment_terms and terms.net_days < m.min_payment_terms.net_days:
            out.append(
                _Break(
                    "payment_terms",
                    f"net {terms.net_days} is shorter than {m.min_payment_terms.text}",
                    f"Ask for at least {m.min_payment_terms.text}.",
                )
            )
        if offer.qty < m.qty and not partial:
            out.append(
                _Break(
                    "quantity",
                    f"{offer.qty} units is below the {m.min_split_qty or m.qty}-unit minimum",
                    f"Ask whether they can deliver all {m.qty} units.",
                )
            )
        return out

    def _soft_misses(self, offer: Offer, per_unit: float, terms: PaymentTerms | None) -> list[str]:
        m, out = self.mandate, []
        if m.target_unit_net is not None and per_unit > m.target_unit_net:
            out.append(f"target €{m.target_unit_net:.2f}/unit (landed €{per_unit:.2f})")
        if (
            m.preferred_lead_time_days is not None
            and offer.lead_time_days is not None
            and offer.lead_time_days > m.preferred_lead_time_days
        ):
            out.append(f"preferred lead time {m.preferred_lead_time_days} days")
        pref = m.preferred_payment_terms
        if pref and (
            terms is None
            or terms.net_days < pref.net_days
            or (pref.discount_pct and not terms.discount_pct)
        ):
            out.append(f"preferred payment terms {pref.text}")
        return out

    def _next_lever(
        self, offer: Offer, terms: PaymentTerms | None, only: set[Lever] | None = None
    ) -> str:
        """Mark and return the ask for the next unused, useful lever ("" if none is left)."""
        m = self.mandate
        for lever in m.levers_in_order:
            if lever in self.asked or (only is not None and lever not in only):
                continue
            ask = self._lever_ask(lever, offer, terms)
            if ask:
                self.asked.add(lever)
                return ask
        return ""

    def _lever_ask(self, lever: Lever, offer: Offer, terms: PaymentTerms | None) -> str:
        m = self.mandate
        pref = m.preferred_payment_terms
        match lever:
            case Lever.PRICE:
                target = f" (our target is €{m.target_unit_net:.2f})" if m.target_unit_net else ""
                return f"Ask for a better unit price{target}."
            case Lever.FREE_FREIGHT if offer.shipping_cost > 0:
                return "Ask whether they can include shipping free of charge."
            case Lever.SKONTO if not (terms and terms.discount_pct):
                text = pref.text if pref and pref.discount_pct else "2% 10 days, net 30"
                return f"Ask for an early-payment discount ({text})."
            case Lever.PAYMENT_TERMS if pref and (terms is None or terms.net_days < pref.net_days):
                return f"Ask for payment terms of {pref.text}."
            case Lever.SPLIT_DELIVERY if m.allow_split:
                days = f" within {m.max_lead_time_days} days" if m.max_lead_time_days else ""
                return (
                    f"Ask how many units they can deliver{days}, and the price for that "
                    "partial quantity."
                )
            case Lever.FRAMEWORK_VOLUME:
                return (
                    "Mention possible future volume, without any commitment, and ask whether "
                    "that improves the price."
                )
        return ""
