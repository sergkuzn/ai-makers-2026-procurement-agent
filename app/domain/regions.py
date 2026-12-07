"""Country groups for region limits: "DACH only", "EU only", "Germany only", "not China",
"anything except sanctioned countries".

Every region value in a Mandate is either an ISO 3166 alpha-2 country code ("DE") or the name of
a group in `data/regions.json` ("EU", "DACH", "sanctioned"). Names are normalised on the way in, so
"Germany", "deu" and "de" all become "DE", and an unknown name is an error that lists the groups
(intake's LLM gets that message and retries). Code only ever compares country codes.

    allowed_regions   hard, "only these"     "DACH only"       → ["DACH"]
    excluded_regions  hard, "never these"    "no China"        → ["CN"]   (+ "sanctioned", policy)
    preferred_regions soft, "rather these"   "ideally German"  → ["DE"]
"""

from __future__ import annotations

import json
from functools import cache
from typing import TYPE_CHECKING

import pycountry
from pydantic import BaseModel, ConfigDict, RootModel, field_validator

from app.paths import DATA_DIR

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

REGIONS_FILE = DATA_DIR / "regions.json"


class RegionGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    countries: list[str]
    note: str = ""

    @field_validator("countries")
    @classmethod
    def _iso_codes(cls, codes: list[str]) -> list[str]:
        unknown = [c for c in codes if c != c.upper() or not pycountry.countries.get(alpha_2=c)]
        if unknown:
            raise ValueError(f"not ISO 3166 alpha-2 codes: {unknown}")
        return codes


class RegionGroups(RootModel[dict[str, RegionGroup]]):
    """data/regions.json: group name → its countries."""


@cache
def groups(path: Path = REGIONS_FILE) -> dict[str, frozenset[str]]:
    parsed = RegionGroups.model_validate(json.loads(path.read_text(encoding="utf-8")))
    return {name: frozenset(group.countries) for name, group in parsed.root.items()}


def country_code(name: str) -> str:
    """'Germany' / 'DEU' / 'de' → 'DE'. Raises ValueError for anything that is not a country."""
    try:
        return str(pycountry.countries.lookup(name.strip()).alpha_2)
    except LookupError:
        raise ValueError(f"{name!r} is not a country") from None


def canonical(name: str) -> str:
    """A group name (any case) → its spelling in regions.json; a country → its alpha-2 code."""
    by_lower = {g.lower(): g for g in groups()}
    if name.strip().lower() in by_lower:
        return by_lower[name.strip().lower()]
    try:
        return country_code(name)
    except ValueError:
        raise ValueError(
            f"unknown region {name!r}: use a country (ISO code or name) or one of the groups "
            f"{sorted(groups())}"
        ) from None


def countries(names: Iterable[str]) -> frozenset[str]:
    """Expand region names (groups and country codes) into a set of country codes."""
    out: set[str] = set()
    for name in names:
        out |= groups().get(name, {name})
    return frozenset(out)


def region_break(country: str, allowed: list[str], excluded: list[str]) -> str | None:
    """Why a supplier in `country` breaks the hard region limits, or None if it does not."""
    if country in countries(excluded):
        hit = [n for n in excluded if country in countries([n])]
        return f"{country} is excluded ({', '.join(hit)})"
    if allowed and country not in countries(allowed):
        return f"{country} is outside {', '.join(allowed)}"
    return None


def in_eu(country: str) -> bool:
    """EU suppliers pay no import duty; everyone else does."""
    return country in groups()["EU"]
