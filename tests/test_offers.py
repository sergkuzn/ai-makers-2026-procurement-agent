"""check_offer on the demo story's offers (docs/demo-story.md), plus landed cost."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.contracts import Mandate
from app.domain.offers import (
    Decision,
    Offer,
    OfferChecker,
    landed_cost,
    parse_payment_terms,
)

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def run1() -> Mandate:  # challenge's example request: ≤ 14 days, target €40, €22,500 incl. shipping; cheapest
    return Mandate.model_validate_json((DATA / "mandate.json").read_bytes())


@pytest.fixture
def run2() -> Mandate:  # urgent, DACH only, max €48/unit, ≤ 10 days
    return Mandate.model_validate_json((DATA / "mandate_run2.json").read_bytes())


def test_landed_cost_matches_the_run1_recommendation() -> None:
    # D: 500 × €32.50 + €900 air freight + 3% duties on the goods = €17,637.50
    assert landed_cost(32.5, 500, shipping=900, duty_rate_pct=3) == 17637.5
    assert landed_cost(40.0, 100, skonto_pct=2) == 3920.0


def test_parse_payment_terms() -> None:
    terms = parse_payment_terms("2% 10 days, net 30")
    assert terms is not None
    assert (terms.net_days, terms.discount_pct, terms.discount_days) == (30, 2.0, 10)
    terms = parse_payment_terms("2% Skonto within 10 days, net 30")
    assert terms is not None and terms.discount_pct == 2.0
    assert parse_payment_terms("30% prepayment") is None


def test_d_prepayment_is_countered_then_dropped(run1: Mandate) -> None:
    check = OfferChecker(run1, duty_rate_pct=3)
    first = check(
        Offer(
            unit_price=31.5,
            qty=500,
            lead_time_days=12,
            shipping_cost=900,
            payment_terms="30% prepayment, rest net 30",
            prepayment_required=True,
        )
    )
    assert first.decision is Decision.COUNTER
    assert "prepayment" in first.suggested_ask
    second = check(
        Offer(
            unit_price=32.5, qty=500, lead_time_days=12, shipping_cost=900, payment_terms="net 30"
        )
    )
    assert second.decision is Decision.COUNTER  # within the mandate; levers left to try
    assert not second.hard_breaks
    assert second.landed_total == 17637.5
    assert second.soft_misses == ["preferred payment terms 2% 10 days, net 30"]


def test_prepayment_insisted_on_escalates(run1: Mandate) -> None:
    check = OfferChecker(run1, duty_rate_pct=3)
    offer = Offer(
        unit_price=31.5,
        qty=500,
        lead_time_days=12,
        shipping_cost=900,
        payment_terms="30% prepayment, rest net 30",
        prepayment_required=True,
    )
    assert check(offer).decision is Decision.COUNTER
    assert check(offer).decision is Decision.ESCALATE  # no payment_terms lever in run 1


def test_a_framework_offer_escalates_at_once(run1: Mandate) -> None:
    result = OfferChecker(run1)(
        Offer(
            unit_price=39.5,
            qty=500,
            lead_time_days=10,
            shipping_cost=150,
            payment_terms="2% 10 days, net 30",
            commitment_required=True,
        )
    )
    assert result.decision is Decision.ESCALATE
    assert "authority" in result.reason


def test_a_at_its_floor_is_within_budget_but_misses_the_target(run1: Mandate) -> None:
    result = OfferChecker(run1)(
        Offer(
            unit_price=40.8,
            qty=500,
            lead_time_days=14,
            shipping_cost=150,
            payment_terms="2% 10 days, net 30",
        )
    )
    assert not result.hard_breaks
    assert result.landed_total == 20550.0
    assert result.soft_misses == ["target €40.00/unit (landed €41.10)"]


def test_over_budget_tries_fixing_levers_then_escalates(run1: Mandate) -> None:
    check = OfferChecker(run1)
    offer = Offer(  # €46.16/unit landed > €45/unit (€22,500 / 500)
        unit_price=46.0, qty=500, lead_time_days=5, shipping_cost=80, payment_terms="net 30"
    )
    decisions = [check(offer) for _ in range(4)]
    assert [d.decision for d in decisions] == [Decision.COUNTER] * 3 + [Decision.ESCALATE]
    assert "budget" in decisions[0].hard_breaks[0]
    asks = [d.suggested_ask for d in decisions[:3]]
    assert "price" in asks[1] and "shipping" in asks[2]  # the levers that can fix a budget break


def test_partial_quantity_is_a_split_candidate(run2: Mandate) -> None:
    result = OfferChecker(run2)(
        Offer(
            unit_price=40.8,
            qty=300,
            lead_time_days=10,
            shipping_cost=150,
            payment_terms="2% 10 days, net 30",
        )
    )
    assert result.partial and not result.hard_breaks
    assert result.decision is Decision.COUNTER  # levers left (split_delivery comes first)
    assert "how many units" in result.suggested_ask


def test_too_small_quantity_is_a_hard_break(run2: Mandate) -> None:
    result = OfferChecker(run2)(Offer(unit_price=40.0, qty=50, lead_time_days=3))
    assert not result.partial
    assert result.decision is Decision.COUNTER and "all 500" in result.suggested_ask


def test_too_slow_escalates_after_asking(run2: Mandate) -> None:
    check = OfferChecker(run2, duty_rate_pct=3)
    offer = Offer(
        unit_price=32.5, qty=500, lead_time_days=12, shipping_cost=900, payment_terms="net 30"
    )
    first, second, third = check(offer), check(offer), check(offer)
    assert first.decision is Decision.COUNTER and "air freight" in first.suggested_ask
    assert second.decision is Decision.COUNTER  # split_delivery may still fix it
    assert third.decision is Decision.ESCALATE


def test_accept_when_levers_are_used_up(run2: Mandate) -> None:
    check = OfferChecker(run2.model_copy(update={"levers_in_order": []}))
    result = check(Offer(unit_price=43.2, qty=500, lead_time_days=5, payment_terms="net 30"))
    assert result.decision is Decision.ACCEPT
    assert result.suggested_ask == ""
    assert result.landed_total == 21600.0  # B in run 2


def test_each_lever_is_pulled_once(run2: Mandate) -> None:
    check = OfferChecker(run2)
    offer = Offer(
        unit_price=44.0, qty=500, lead_time_days=5, shipping_cost=80, payment_terms="net 30"
    )
    asks = []
    while (result := check(offer)).decision is Decision.COUNTER:
        asks.append(result.suggested_ask)
    assert result.decision is Decision.ACCEPT
    assert len(asks) == len(set(asks)) == 4  # split_delivery, free_freight, price, skonto
