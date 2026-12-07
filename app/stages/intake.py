"""Intake (D8b/D8c): the buyer's free text → a Mandate the buyer can confirm.

Pass 1 (LLM, `read_request`): only what the request *states*, each value with quoted evidence,
plus priorities. Pass 2 (code, `complete_mandate`): company policy defaults, then the category
profile's defaults (stated > default > inferred; a default list is kept and the buyer's own
entries added), then the sourcing rules: search queries, inferred soft values, lever order,
conflicts and `rules_applied` (architecture.md → Workflow graph, Content-owned rule files).

    uv run python -m app.stages.intake "Need 500 Pt100 sensors ... DACH only, max €48 per unit"
"""

from __future__ import annotations

import argparse
from typing import TYPE_CHECKING, Any

from dotenv import load_dotenv
from pydantic import Field
from pydantic_ai import Agent
from pydantic_ai.settings import ModelSettings

from app.config import llm_model
from app.contracts import (
    HARD_FIELDS,
    SOFT_FIELDS,
    Contract,
    Criterion,
    Mandate,
    Origin,
    PaymentTerms,
    Priorities,
    SupplierType,
)
from app.domain.rule_files import (
    CategoryProfile,
    Condition,
    SourcingRule,
    load_company_policy,
    load_sourcing_rules,
    only_category,
)
from app.infra.observability import setup_logfire, span
from app.paths import DATA_DIR

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic_ai.models import Model

CONSTRAINT_FIELDS = HARD_FIELDS | SOFT_FIELDS


# --- Pass 2: defaults and rules (code) ---------------------------------------------------------


def _merge_list(old: list[Any], new: list[Any]) -> list[Any]:
    return [*old, *(v for v in new if v not in old)]


def apply_defaults(data: dict[str, Any], category: CategoryProfile | None, data_dir: Path) -> None:
    """Company policy first, then the category; a stated value wins, default lists are merged."""
    sources = [("company_policy.json", load_company_policy(data_dir).defaults)]
    if category is not None:
        sources.append((f"categories/{category.id}.json", category.defaults))
    prov: dict[str, dict[str, str]] = data.setdefault("provenance", {})
    for source, defaults in sources:
        for key, default in defaults.items():
            field, ref = default.field, f"{source}: {key}"
            entry = prov.get(field)
            if entry is None:
                data[field] = default.value
                prov[field] = {"origin": Origin.DEFAULT.value, "evidence": ref}
            elif isinstance(default.value, list):
                # A default list is always kept; stated or earlier-default entries are added.
                data[field] = _merge_list(data.get(field) or [], default.value)
                if entry["origin"] == Origin.DEFAULT.value:
                    entry["evidence"] += f" + {ref}"


def _value(data: dict[str, Any], path: str) -> Any:  # noqa: ANN401 - any mandate value
    if path.startswith("priorities."):
        priorities = Priorities.model_validate(data.get("priorities") or {})
        return priorities.level(Criterion(path.removeprefix("priorities.")))
    return data.get(path)


def _holds(cond: Condition, value: Any) -> bool:  # noqa: ANN401
    empty = value is None or value == []
    if cond.is_null is not None and cond.is_null != empty:
        return False
    tests = [(cond.gte, float.__ge__), (cond.gt, float.__gt__)]
    tests += [(cond.lte, float.__le__), (cond.lt, float.__lt__)]
    for bound, op in tests:
        if bound is None:
            continue
        if empty or not isinstance(value, int | float) or not op(float(value), bound):
            return False
    return True


def fires(rule: SourcingRule, data: dict[str, Any]) -> bool:
    for key, test in rule.when.items():
        if isinstance(test, list):
            if not any(all(_holds(c, _value(data, p)) for p, c in alt.items()) for alt in test):
                return False
        elif not _holds(test, _value(data, key)):
            return False
    return True


def apply_rules(data: dict[str, Any], rules: list[SourcingRule], data_dir: Path) -> None:
    """Rules see the mandate after the defaults, in file order; they never overwrite a value."""
    prov: dict[str, dict[str, str]] = data.setdefault("provenance", {})
    data.setdefault("search_queries", [])
    applied, conflicts, levers = [], list(data.get("conflicts") or []), None
    for rule in rules:
        if not fires(rule, data):
            continue
        applied.append(rule.id)
        then = rule.then
        data["search_queries"] = _merge_list(data["search_queries"], then.search_queries)
        for field, value in then.inferred_soft.items():
            if field not in prov:
                data[field] = value
                prov[field] = {"origin": Origin.INFERRED.value, "evidence": rule.id}
        if then.levers_in_order and levers is None:
            levers = [lv.value for lv in then.levers_in_order]
        if then.conflict:
            conflicts.append(then.conflict.model_dump(mode="json"))
    data["rules_applied"] = applied
    data["conflicts"] = conflicts
    data["levers_in_order"] = levers or [
        lv.value for lv in load_company_policy(data_dir).levers_in_order
    ]


def complete_mandate(stated: dict[str, Any], data_dir: Path = DATA_DIR) -> Mandate:
    """Pass 2: stated fields (with `provenance` all 'stated') → full, unconfirmed Mandate."""
    data = {k: v for k, v in stated.items() if v is not None}
    data["provenance"] = dict(data.get("provenance") or {})
    category = only_category(data_dir)
    apply_defaults(data, category, data_dir)
    rules = list(load_sourcing_rules(data_dir).root)
    if category is not None:
        rules += category.sourcing_rules
    apply_rules(data, rules, data_dir)
    data["confirmed_by_buyer"] = False
    return Mandate.model_validate(data)


# --- Pass 1: what the request states (LLM) -----------------------------------------------------


class StatedValue(Contract):
    field: str = Field(description="Mandate field name, e.g. max_unit_net")
    evidence: str = Field(description="The buyer's exact words that state it")


class StatedRequest(Contract):
    """Only what the buyer's words state. Leave a field null when the request says nothing."""

    item_spec: str = Field(description="The product as specified, compact, all technical data")
    qty: int = Field(gt=0)
    ship_to: str | None = None
    must_have_certificates: list[str] = Field(default_factory=list)
    nice_to_have_certificates: list[str] = Field(default_factory=list)
    max_unit_net: float | None = Field(default=None, description='"max €48 per unit"')
    max_total_incl_shipping: float | None = Field(
        default=None, description='"budget of €22,500 including shipping"'
    )
    target_unit_net: float | None = Field(default=None, description='"target price €40"')
    max_lead_time_days: int | None = Field(
        default=None, description='"within two weeks" ⇒ 14, "within 10 days" ⇒ 10'
    )
    preferred_lead_time_days: int | None = None
    min_payment_terms: PaymentTerms | None = None
    preferred_payment_terms: PaymentTerms | None = None
    allowed_regions: list[str] = Field(
        default_factory=list,
        description="ISO codes or groups EU, EEA, DACH, Europe, Eastern Europe, Asia",
    )
    excluded_regions: list[str] = Field(default_factory=list)
    preferred_regions: list[str] = Field(default_factory=list)
    excluded_supplier_types: list[SupplierType] = Field(default_factory=list)
    preferred_supplier_types: list[SupplierType] = Field(default_factory=list)
    priorities: Priorities = Field(default_factory=Priorities)
    evidence: list[StatedValue] = Field(description="One entry per field you filled")
    open_questions: list[str] = Field(
        default_factory=list, description="Only what is unclear and matters for buying"
    )


INSTRUCTIONS = """\
You read a buyer's purchase request and fill in only what it STATES. Never add company
defaults, certificates or limits the buyer did not say: code adds those later.
Hard vs soft is decided by the wording: "must", "max", "no more than", "within", "at the
latest", "only" ⇒ the hard field (max_*, must_*, allowed_regions, excluded_*);
"should", "aim for", "ideally", "target", "prefer" ⇒ the soft field (target_*, preferred_*,
nice_to_have_*). Two weeks = 14 days. Money is EUR net.
Priorities 0–3 (default 1), each non-default one with the quoted words in priorities.evidence:
"as cheap as possible"/"lowest price" ⇒ landed_cost 3; "urgent"/"fast"/"asap" ⇒
delivery_certainty 3; "critical"/"reliable supplier" ⇒ supplier_reliability 3.
For every field you fill, add an evidence entry quoting the buyer's exact words.
"""


def build_reader(model: Model | str) -> Agent[None, StatedRequest]:
    return Agent(
        model,
        name="intake",
        output_type=StatedRequest,
        instructions=INSTRUCTIONS,
        model_settings=ModelSettings(thinking="low"),
        retries=2,
    )


def stated_fields(request_text: str, read: StatedRequest) -> dict[str, Any]:
    """Pass 1's output as Mandate data with 'stated' provenance (only constraint fields)."""
    data = read.model_dump(mode="json", exclude={"evidence"})
    data = {k: v for k, v in data.items() if v not in (None, [])}
    data["request_text"] = request_text
    quotes = {e.field: e.evidence for e in read.evidence}
    data["provenance"] = {
        f: {"origin": Origin.STATED.value, "evidence": quotes.get(f) or request_text[:80]}
        for f in data
        if f in CONSTRAINT_FIELDS
    }
    return data


def read_request(request_text: str, model: Model | str | None = None) -> Mandate:
    """Pass 1 + pass 2: free text → unconfirmed Mandate."""
    with span("intake"):
        read = build_reader(model or llm_model()).run_sync(request_text).output
        return complete_mandate(stated_fields(request_text, read))


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("request", help="the buyer's request text")
    args = parser.parse_args()
    load_dotenv()
    setup_logfire()
    print(read_request(args.request).model_dump_json(indent=2, exclude_defaults=True))


if __name__ == "__main__":
    main()
