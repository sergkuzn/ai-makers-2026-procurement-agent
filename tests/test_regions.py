"""Region limits as a buyer says them: "DACH only", "EU only", "Germany only", "no sanctioned"."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.contracts import Mandate
from app.domain.regions import canonical, countries, groups, in_eu, region_break
from tests.test_contracts import run1_mandate


@pytest.mark.parametrize(
    ("said", "stored"),
    [("Germany", "DE"), ("deu", "DE"), ("at", "AT"), ("dach", "DACH"), ("EU", "EU")],
)
def test_names_are_normalised(said: str, stored: str) -> None:
    assert canonical(said) == stored


def test_unknown_region_lists_the_groups() -> None:
    with pytest.raises(ValueError, match="DACH"):
        canonical("Nordics")


def test_mandate_stores_canonical_names_and_rejects_unknown_ones() -> None:
    m = run1_mandate(allowed_regions=["Germany", "austria"])
    assert m.allowed_regions == ["DE", "AT"]
    with pytest.raises(ValidationError, match="unknown region"):
        run1_mandate(allowed_regions=["Mars"])


@pytest.mark.parametrize(
    ("allowed", "excluded", "country", "ok"),
    [
        (["DACH"], ["sanctioned"], "AT", True),  # DACH only
        (["DACH"], ["sanctioned"], "PL", False),
        (["EU"], ["sanctioned"], "PL", True),  # EU only
        (["EU"], ["sanctioned"], "CN", False),
        (["DE"], [], "AT", False),  # Germany only
        ([], ["sanctioned"], "CN", True),  # anywhere except sanctioned countries
        ([], ["sanctioned"], "RU", False),
        (["Europe"], ["sanctioned"], "RU", False),  # an exclusion beats an allowed group
        (["EU"], ["PL"], "PL", False),  # EU except Poland
    ],
)
def test_region_break(allowed: list[str], excluded: list[str], country: str, ok: bool) -> None:
    assert (region_break(country, allowed, excluded) is None) is ok


def test_groups_hold_known_codes() -> None:
    assert len(groups()["EU"]) == 27
    assert countries(["DACH"]) == {"DE", "AT", "CH"}
    assert in_eu("AT") and not in_eu("CH")


def test_demo_mandates_use_the_policy_exclusion() -> None:
    path = Path(__file__).resolve().parent.parent / "data" / "mandate_run2.json"
    m = Mandate.model_validate_json(path.read_bytes())
    assert m.allowed_regions == ["DACH"] and m.excluded_regions == ["sanctioned"]
