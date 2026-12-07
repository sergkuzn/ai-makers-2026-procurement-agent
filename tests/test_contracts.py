"""Tests for the data contracts: validators, and every sample file in data/examples/."""

from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from app.contracts import (
    CallMode,
    CallResult,
    Conflict,
    Criterion,
    Fact,
    FactStatus,
    Mandate,
    MandateStatus,
    Origin,
    PaymentTerms,
    Plan,
    PlanLine,
    ProvenanceEntry,
    Recommendation,
    Resolution,
    Shortlist,
)
from app.export_schemas import CONTRACTS, RULE_FILES, export

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
EXAMPLE_FILES = sorted((DATA_DIR / "examples").glob("*.json"))
MANDATE_FILES = sorted(DATA_DIR.glob("mandate*.json"))

SCORES = {c: 0.5 for c in Criterion}


def run1_mandate(**overrides: object) -> Mandate:
    """Build the demo story's Run 1 mandate, with optional field overrides."""
    data: dict[str, object] = {
        "request_text": "Purchase 500 industrial temperature sensors. We need delivery within "
        "two weeks. Target price is €40 per unit, with a maximum budget of €22,500 including "
        "shipping. As cheap as possible.",
        "ship_to": "DAP Stuttgart",
        "item_spec": "Pt100 screw-in probe, class A, G1/2, 4–20 mA",
        "must_have_certificates": ["CE", "RoHS"],
        "qty": 500,
        "min_split_qty": 100,
        "target_unit_net": 40,
        "max_total_incl_shipping": 22500,
        "max_lead_time_days": 14,
        "min_payment_terms": {"net_days": 30},
        "prepayment_allowed": False,
        "preferred_regions": ["Asia", "Eastern Europe"],
        "provenance": {
            "max_total_incl_shipping": {"origin": "stated", "evidence": "budget of €22,500"},
            "max_lead_time_days": {"origin": "stated", "evidence": "within 14 days"},
            "prepayment_allowed": {"origin": "default", "evidence": "policy: no prepayment"},
            "preferred_regions": {"origin": "inferred", "evidence": "rule:cheapest-low-cost"},
        },
        "priorities": {"landed_cost": 3, "evidence": {"landed_cost": "as cheap as possible"}},
    }
    data.update(overrides)
    return Mandate.model_validate(data)


def call_result(**overrides: object) -> CallResult:
    """Build a minimal valid call result, with optional field overrides."""
    data: dict[str, object] = {
        "candidate_id": "d",
        "persona_id": "supplier_d",
        "mode": CallMode.TEXT,
        "transcript_ref": "runs/transcripts/d.json",
        "recording_consent": True,
        "unit_price_final": 32.5,
        "mandate_status": MandateStatus.WITHIN,
        "summary": "Dropped prepayment for +€1/unit.",
    }
    data.update(overrides)
    return CallResult.model_validate(data)


def line(candidate_id: str, qty: int) -> PlanLine:
    return PlanLine(candidate_id=candidate_id, qty=qty, unit_price=40.0, price_confirmed=True)


# --- Fact ---------------------------------------------------------------------------------------


def test_verified_fact_needs_source() -> None:
    with pytest.raises(ValidationError, match="needs a source"):
        Fact[float](value=31.5, status=FactStatus.VERIFIED)


def test_assumed_fact_without_source_is_fine() -> None:
    fact = Fact[float](value=31.5, status=FactStatus.ASSUMED)
    assert fact.source is None, f"got {fact.source}"


# --- Mandate ------------------------------------------------------------------------------------


def test_demo_mandate_is_valid() -> None:
    mandate = run1_mandate()
    assert mandate.priorities.level(Criterion.LANDED_COST) == 3
    assert mandate.priorities.level(Criterion.DELIVERY_CERTAINTY) == 1


def test_inferred_value_in_hard_field_is_rejected() -> None:
    provenance = {"max_lead_time_days": ProvenanceEntry(origin=Origin.INFERRED, evidence="r1")}
    with pytest.raises(ValidationError, match="hard field"):
        run1_mandate(provenance=provenance)


def test_provenance_for_unknown_field_is_rejected() -> None:
    provenance = {"colour": ProvenanceEntry(origin=Origin.STATED, evidence="blue")}
    with pytest.raises(ValidationError, match="unknown constraint field"):
        run1_mandate(provenance=provenance)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"target_unit_net": 46, "max_unit_net": 45}, "target_unit_net is above"),
        ({"preferred_lead_time_days": 20}, "preferred_lead_time_days is above"),
        ({"min_split_qty": 500}, "min_split_qty must be below"),
        ({"excluded_regions": ["Asia"]}, "both excluded and preferred"),
    ],
)
def test_contradicting_pairs_are_rejected(overrides: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        run1_mandate(**overrides)


def test_unknown_key_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        run1_mandate(budget=20000)


def test_payment_discount_needs_both_parts() -> None:
    with pytest.raises(ValidationError, match="go together"):
        PaymentTerms(net_days=30, discount_pct=2)


def test_conflict_choice_must_be_an_option() -> None:
    with pytest.raises(ValidationError, match="not one of the resolutions"):
        Conflict(
            fields=["max_lead_time_days", "preferred_regions"],
            explanation="Sea freight from Asia takes 5+ weeks.",
            resolutions=[
                Resolution(label="Allow air freight"),
                Resolution(label="EU only", set={"allowed_regions": ["EU"]}),
            ],
            chosen="Sea freight",
        )


# --- Shortlist / CallResult / Recommendation ----------------------------------------------------


def test_selection_must_reference_known_candidates() -> None:
    data = {
        "candidates": [
            {
                "id": "a",
                "name": "Südsensor GmbH",
                "type": "manufacturer",
                "country": "DE",
                "product": {"name": "Pt100 probe"},
                "found_by": "query: Pt100 Hersteller",
            }
        ],
        "selection": {"called": [{"candidate_id": "x", "persona_id": "p", "reason": "r"}]},
    }
    with pytest.raises(ValidationError, match="unknown candidates"):
        Shortlist.model_validate(data)


def test_escalated_call_needs_reason() -> None:
    with pytest.raises(ValidationError, match="escalation_reason"):
        call_result(mandate_status=MandateStatus.ESCALATE)


def test_split_plan_needs_explanation() -> None:
    with pytest.raises(ValidationError, match="split_explanation"):
        Plan(
            lines=[line("a", 300), line("b", 200)],
            landed_total=21360,
            lead_time_days=10,
            scores=SCORES,
            total_score=0.7,
        )


def test_justified_split_plan_is_valid() -> None:
    plan = Plan(
        lines=[line("a", 300), line("b", 200)],
        landed_total=21360,
        lead_time_days=10,
        scores=SCORES,
        total_score=0.7,
        split_explanation="A can deliver only 300 units within 10 days.",
    )
    assert plan.split_explanation


def test_recommended_index_must_exist() -> None:
    with pytest.raises(ValidationError, match="out of range"):
        Recommendation(weights_used=SCORES, recommended_plan_index=0, reasoning="none")


# --- Files and schemas --------------------------------------------------------------------------


def model_for(path: Path) -> type[BaseModel]:
    """Pick the contract for a sample file from its name prefix, e.g. call_result_d.json."""
    for prefix, model in sorted(CONTRACTS.items(), key=lambda item: -len(item[0])):
        if path.stem.startswith(prefix):
            return model
    raise AssertionError(f"{path.name}: name must start with one of {sorted(CONTRACTS)}")


@pytest.mark.parametrize("path", EXAMPLE_FILES, ids=lambda p: p.name)
def test_example_file_matches_its_contract(path: Path) -> None:
    model_for(path).model_validate_json(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", MANDATE_FILES, ids=lambda p: p.name)
def test_mandate_file_is_valid(path: Path) -> None:
    Mandate.model_validate_json(path.read_text(encoding="utf-8"))


def test_schemas_export(tmp_path: Path) -> None:
    written = export(tmp_path)
    assert {p.name for p in written} == {f"{name}.schema.json" for name in CONTRACTS | RULE_FILES}


def test_round_trip_keeps_data(roundtrip: Callable[[BaseModel], BaseModel]) -> None:
    mandate = run1_mandate()
    assert roundtrip(mandate) == mandate


@pytest.fixture
def roundtrip() -> Callable[[BaseModel], BaseModel]:
    """Serialise a model to JSON and parse it back."""

    def _roundtrip(model: BaseModel) -> BaseModel:
        return type(model).model_validate_json(model.model_dump_json())

    return _roundtrip
