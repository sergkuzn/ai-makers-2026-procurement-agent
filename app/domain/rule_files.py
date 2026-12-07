"""Models for the Content-owned rule files: company_policy.json, scoring.json, sourcing_rules.json
and the category profiles in categories/<id>.json.

Design: docs/plan/architecture.md → "Content-owned rule files" and "Plan building". Values that
end up in a Mandate are validated against the Mandate field's own type, so a policy default or an
inferred value that would not fit the mandate fails here, not halfway through a run.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, Literal, Self

from pydantic import Field, RootModel, TypeAdapter, field_validator, model_validator

from app.contracts import (
    HARD_FIELDS,
    SOFT_FIELDS,
    Contract,
    Criterion,
    Fact,
    Lever,
    Mandate,
    Origin,
    Resolution,
)
from app.paths import DATA_DIR

if TYPE_CHECKING:
    from pathlib import Path


def check_mandate_value(field: str, value: object) -> None:
    """Raise ValueError unless `value` is valid for Mandate field `field`."""
    info = Mandate.model_fields.get(field)
    if info is None or info.annotation is None:
        raise ValueError(f"{field!r} is not a Mandate field")
    TypeAdapter(info.annotation).validate_python(value)


# --- company_policy.json -----------------------------------------------------------------------


class PolicyDefault(Contract):
    """One company default merged into every mandate, unless the request states the field."""

    field: str = Field(description="Mandate field it fills")
    value: Any
    strength: Literal["hard", "soft"]
    note: str = ""

    @model_validator(mode="after")
    def _fits_mandate(self) -> Self:
        check_mandate_value(self.field, self.value)
        expected = HARD_FIELDS if self.strength == "hard" else SOFT_FIELDS
        if self.field not in expected:
            raise ValueError(f"{self.field!r} is not a {self.strength} field")
        return self


class LegalAndAuthority(Contract):
    authority: str
    disclosure: str
    allowed_incoterms: list[str]


class CompanyPolicy(Contract):
    company_name: str
    defaults: dict[str, PolicyDefault] = Field(
        description="Key = policy name, cited in provenance as 'company_policy.json: <key>'"
    )
    levers_in_order: list[Lever] = Field(
        min_length=1, description="Used when no sourcing rule sets levers_in_order"
    )
    legal_and_authority: LegalAndAuthority


# --- scoring.json ------------------------------------------------------------------------------


def _check_weights_sum(weights: dict[Any, float]) -> None:
    total = sum(weights.values())
    if abs(total - 1) > 1e-6:
        raise ValueError(f"weights sum to {total}, not 1")


class ScoringConfig(Contract):
    """One set of weights for selection (on research hints) and plans (on call results).

    Criterion scores are 0–10 (app/domain/scoring.py); penalties are in the same points.
    """

    weights: dict[Criterion, float] = Field(
        description="Base weights (primer 35/25/15/15/10); each is scaled by the mandate's "
        "priority for the same criterion, then renormalised → Recommendation.weights_used"
    )
    priority_multipliers: dict[int, float] = Field(description="Priority level 0–3 → factor")
    soft_miss_penalty: dict[Origin, float] = Field(
        description="Per missed soft field, by the provenance of that field"
    )
    split_penalty: float = Field(ge=0, description="Subtracted from every 2-supplier plan")

    @field_validator("weights")
    @classmethod
    def _all_criteria(cls, weights: dict[Criterion, float]) -> dict[Criterion, float]:
        if set(weights) != set(Criterion):
            raise ValueError(f"weights need exactly {[c.value for c in Criterion]}")
        _check_weights_sum(weights)
        return weights

    @model_validator(mode="after")
    def _complete(self) -> Self:
        if set(self.priority_multipliers) != {0, 1, 2, 3}:
            raise ValueError("priority_multipliers need keys 0, 1, 2, 3")
        if set(self.soft_miss_penalty) != set(Origin):
            raise ValueError(f"soft_miss_penalty needs {[o.value for o in Origin]}")
        return self

    def plan_weights(self, mandate: Mandate) -> dict[Criterion, float]:
        """Return the plan weights scaled by the mandate's priorities and renormalised."""
        scaled = {
            c: w * self.priority_multipliers[mandate.priorities.level(c)]
            for c, w in self.weights.items()
        }
        total = sum(scaled.values())
        return {c: w / total for c, w in scaled.items()}


# --- sourcing_rules.json -----------------------------------------------------------------------


class Condition(Contract):
    """A test on one mandate value. All given operators must hold. `is_null` treats an empty
    list as null, so `{"allowed_regions": {"is_null": true}}` means "no region limit stated"."""

    gte: float | None = None
    gt: float | None = None
    lte: float | None = None
    lt: float | None = None
    is_null: bool | None = None


def _check_condition_path(path: str) -> None:
    if path.startswith("priorities."):
        criterion = path.removeprefix("priorities.")
        if criterion not in set(Criterion):
            raise ValueError(f"unknown priority {criterion!r} in {path!r}")
    elif path not in Mandate.model_fields:
        raise ValueError(f"unknown mandate field {path!r}")


class ConflictTemplate(Contract):
    """Becomes a mandate Conflict: a Telegram question with one button per resolution."""

    fields: list[str] = Field(min_length=1)
    explanation: str
    resolutions: list[Resolution] = Field(min_length=2)

    @field_validator("resolutions")
    @classmethod
    def _settable(cls, resolutions: list[Resolution]) -> list[Resolution]:
        for resolution in resolutions:
            for field, value in resolution.set.items():
                check_mandate_value(field, value)
        return resolutions


class RuleOutcome(Contract):
    """What a rule adds. Precedence when merging: stated > default > inferred (a rule never
    overwrites a value the request or a default set); the first rule in file order that sets
    `levers_in_order` wins, else company policy's."""

    search_queries: list[str] = Field(default_factory=list)
    inferred_soft: dict[str, Any] = Field(
        default_factory=dict, description="Soft mandate field → value, provenance 'inferred'"
    )
    levers_in_order: list[Lever] = Field(default_factory=list)
    conflict: ConflictTemplate | None = None

    @field_validator("inferred_soft")
    @classmethod
    def _soft_only(cls, inferred: dict[str, Any]) -> dict[str, Any]:
        for field, value in inferred.items():
            if field not in SOFT_FIELDS:
                raise ValueError(f"{field!r} is not a soft field; rules may only infer soft ones")
            check_mandate_value(field, value)
        return inferred


class SourcingRule(Contract):
    id: str = Field(min_length=1, description="Ends up as provenance evidence")
    when: dict[str, Condition | list[dict[str, Condition]]] = Field(
        description="All entries must hold; key 'any' holds a list of which one must hold"
    )
    then: RuleOutcome
    reason: str

    @field_validator("when")
    @classmethod
    def _known_paths(
        cls, when: dict[str, Condition | list[dict[str, Condition]]]
    ) -> dict[str, Condition | list[dict[str, Condition]]]:
        for key, test in when.items():
            if isinstance(test, list):
                if key != "any":
                    raise ValueError(f"only 'any' takes a list, not {key!r}")
                for alternative in test:
                    for path in alternative:
                        _check_condition_path(path)
            else:
                _check_condition_path(key)
        return when


class SourcingRules(RootModel[list[SourcingRule]]):
    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        ids = [r.id for r in self.root]
        if len(ids) != len(set(ids)):
            raise ValueError("rule ids must be unique")
        return self

    def by_id(self) -> dict[str, SourcingRule]:
        return {r.id: r for r in self.root}


# --- categories/<id>.json ----------------------------------------------------------------------


class ResearchCheck(Contract):
    """A fact research must collect per candidate; `verified` only with a source."""

    key: str = Field(min_length=1)
    description: str


class ImportData(Contract):
    hs_code_hint: str
    hs_code_note: str = ""
    duty_rate: Fact[float] = Field(description="EU import duty in % for non-EU suppliers")
    extra_documents_non_eu: list[str] = Field(default_factory=list)


class CategoryProfile(Contract):
    """Everything category-specific (architecture.md → Categories); code never branches on `id`."""

    id: str = Field(min_length=1, description="Equals the file name without .json")
    name: str
    examples: list[str] = Field(min_length=1, description="Sample request phrases for intake")
    keywords: list[str] = Field(default_factory=list)
    defaults: dict[str, PolicyDefault] = Field(
        default_factory=dict,
        description="Merged after company policy; cited as 'categories/<id>.json: <key>'",
    )
    research_checks: list[ResearchCheck] = Field(default_factory=list)
    call_questions: list[str] = Field(default_factory=list)
    import_data: ImportData
    sourcing_rules: list[SourcingRule] = Field(default_factory=list)


# --- Loaders -----------------------------------------------------------------------------------


def load_company_policy(data_dir: Path = DATA_DIR) -> CompanyPolicy:
    return CompanyPolicy.model_validate_json((data_dir / "company_policy.json").read_bytes())


def load_scoring(data_dir: Path = DATA_DIR) -> ScoringConfig:
    return ScoringConfig.model_validate_json((data_dir / "scoring.json").read_bytes())


def load_sourcing_rules(data_dir: Path = DATA_DIR) -> SourcingRules:
    return SourcingRules.model_validate(
        json.loads((data_dir / "sourcing_rules.json").read_text(encoding="utf-8"))
    )


def load_categories(data_dir: Path = DATA_DIR) -> dict[str, CategoryProfile]:
    """Return every profile in data/categories/, keyed by id."""
    profiles: dict[str, CategoryProfile] = {}
    for path in sorted((data_dir / "categories").glob("*.json")):
        profile = CategoryProfile.model_validate_json(path.read_bytes())
        if profile.id != path.stem:
            raise ValueError(f"{path.name}: id {profile.id!r} differs from the file name")
        profiles[profile.id] = profile
    return profiles


def resolve_default(evidence: str, data_dir: Path = DATA_DIR) -> PolicyDefault:
    """Return the default a provenance reference names.

    Args:
        evidence: 'company_policy.json: <key>' or 'categories/<id>.json: <key>'.
        data_dir: Where the rule files live.
    """
    source, _, key = evidence.partition(": ")
    if source == "company_policy.json":
        defaults = load_company_policy(data_dir).defaults
    elif source.startswith("categories/") and source.endswith(".json"):
        category_id = source.removeprefix("categories/").removesuffix(".json")
        defaults = load_categories(data_dir)[category_id].defaults
    else:
        raise ValueError(f"unknown default source in {evidence!r}")
    return defaults[key]


def only_category(data_dir: Path = DATA_DIR) -> CategoryProfile | None:
    """The demo has one profile, so intake simply uses it (architecture.md → Categories).

    With several, pass 1 would pick one; until then None means "no category".
    """
    profiles = list(load_categories(data_dir).values())
    return profiles[0] if len(profiles) == 1 else None
