"""Cross-file checks on the Content-owned files: rule files, demo data and prompts agree."""

import re
from pathlib import Path

import pytest

from app.contracts import (
    SOFT_FIELDS,
    CallResult,
    Candidate,
    Mandate,
    MandateStatus,
    Origin,
    Recommendation,
    Shortlist,
)
from app.domain.regions import region_break
from app.domain.rule_files import (
    load_categories,
    load_company_policy,
    load_scoring,
    load_sourcing_rules,
    resolve_default,
)
from app.domain.scoring import plan_option, score_all

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
EXAMPLES = DATA / "examples"
PROMPTS = ROOT / "prompts"

RUNS = {"run1": "mandate.json", "run2": "mandate_run2.json"}
PROMPT_FILES = [
    "buyer.md",
    "extract.md",
    "recommendation.md",
    "po_template.md",
    "telegram_messages.md",
    *(f"personas/supplier_{x}.md" for x in "abcd"),
]
# Dynamic variables the buyer prompt may use besides Mandate fields.
BUYER_EXTRA_VARS = {
    "company_name",
    "supplier_name",
    "supplier_country",
    "supplier_region",
    "call_questions",
}


def mandate(run: str) -> Mandate:
    return Mandate.model_validate_json((DATA / RUNS[run]).read_bytes())


def shortlist(run: str) -> Shortlist:
    return Shortlist.model_validate_json((EXAMPLES / f"shortlist_{run}.json").read_bytes())


def calls(run: str) -> dict[str, CallResult]:
    paths = EXAMPLES.glob(f"call_result_{run}_*.json")
    results = [CallResult.model_validate_json(p.read_bytes()) for p in paths]
    return {c.candidate_id: c for c in results}


def recommendation(run: str) -> Recommendation:
    path = EXAMPLES / f"recommendation_{run}.json"
    return Recommendation.model_validate_json(path.read_bytes())


# --- Rule files ---------------------------------------------------------------------------------


def test_rule_files_load() -> None:
    load_company_policy()
    load_scoring()
    load_sourcing_rules()


# Demo mandates plus the intake test cases in data/examples/.
MANDATE_FILES = [DATA / f for f in RUNS.values()] + sorted(EXAMPLES.glob("mandate_*.json"))


def test_categories_load() -> None:
    assert "industrial_sensors" in load_categories()


def _same_value(m: Mandate, field: str, expected: object) -> bool:
    """Return whether `expected` (as a Mandate value) equals m's; lists compare as sets."""
    expected = getattr(Mandate.model_validate({**m.model_dump(), field: expected}), field)
    actual = getattr(m, field)
    if isinstance(actual, list) and isinstance(expected, list):
        return set(actual) == set(expected)
    return bool(actual == expected)


@pytest.mark.parametrize("path", MANDATE_FILES, ids=lambda p: p.name)
def test_mandate_provenance_traces_back(path: Path) -> None:
    """Defaults name the policy or category defaults that set the value (list defaults from several
    sources are joined with ' + ' and merged); inferences name a rule that fired and infers it."""
    m = Mandate.model_validate_json(path.read_bytes())
    rules = load_sourcing_rules().by_id()
    for field, entry in m.provenance.items():
        if entry.origin is Origin.DEFAULT:
            defaults = [resolve_default(ref) for ref in entry.evidence.split(" + ")]
            for default in defaults:
                assert default.field == field, f"{field}: {entry.evidence} sets {default.field}"
            if len(defaults) == 1:
                expected = defaults[0].value
            else:
                expected = [v for d in defaults for v in d.value]
            assert _same_value(m, field, expected), f"{field}: differs from {entry.evidence}"
        elif entry.origin is Origin.INFERRED:
            assert entry.evidence in rules, f"{field}: unknown rule {entry.evidence!r}"
            assert entry.evidence in m.rules_applied, f"{field}: {entry.evidence} did not fire"
            inferred = rules[entry.evidence].then.inferred_soft
            assert field in inferred, f"{field}: rule {entry.evidence} does not infer it"
            expected = inferred[field]
            assert _same_value(m, field, expected), (
                f"{field}: {getattr(m, field)!r} != rule's {expected!r}"
            )


@pytest.mark.parametrize("path", MANDATE_FILES, ids=lambda p: p.name)
def test_rule_outputs_are_in_the_mandate(path: Path) -> None:
    """Every applied rule exists, and its levers, queries and conflict are in the mandate."""
    rules = load_sourcing_rules().by_id()
    m = Mandate.model_validate_json(path.read_bytes())
    applied = [rules[rule_id] for rule_id in m.rules_applied]  # KeyError = unknown rule
    lever_rules = [r for r in applied if r.then.levers_in_order]
    levers = lever_rules[0].then.levers_in_order if lever_rules else None
    assert m.levers_in_order == (levers or load_company_policy().levers_in_order)
    for rule in applied:
        assert set(rule.then.search_queries) <= set(m.search_queries), rule.id
        if rule.then.conflict:
            assert rule.then.conflict.explanation in [c.explanation for c in m.conflicts], rule.id


# --- Demo data chain: shortlist → calls → recommendation ---------------------------------------


@pytest.mark.parametrize("run", RUNS)
def test_calls_match_selection(run: str) -> None:
    selection = shortlist(run).selection
    assert selection is not None
    called = {c.candidate_id: c.persona_id for c in selection.called}
    results = calls(run)
    assert set(results) == set(called), f"calls {sorted(results)} != selection {sorted(called)}"
    for candidate_id, result in results.items():
        assert result.persona_id == called[candidate_id], candidate_id


@pytest.mark.parametrize("run", RUNS)
def test_called_suppliers_pass_the_region_limits(run: str) -> None:
    m, sl = mandate(run), shortlist(run)
    assert sl.selection is not None
    by_id = {c.id: c for c in sl.candidates}
    for called in sl.selection.called:
        country = by_id[called.candidate_id].country
        assert region_break(country, m.allowed_regions, m.excluded_regions) is None, country


@pytest.mark.parametrize("run", RUNS)
def test_personas_have_prompts(run: str) -> None:
    selection = shortlist(run).selection
    assert selection is not None
    for called in selection.called:
        path = PROMPTS / "personas" / f"{called.persona_id}.md"
        assert path.is_file(), f"missing persona prompt {path}"


@pytest.mark.parametrize("run", RUNS)
def test_recommendation_uses_call_results(run: str) -> None:
    rec = recommendation(run)
    results = calls(run)
    for plan in rec.plans:
        for line in plan.lines:
            result = results[line.candidate_id]
            assert result.mandate_status is not MandateStatus.ESCALATE, line.candidate_id
    escalated = {c for c, r in results.items() if r.escalation_reason}
    listed = {c for nd in rec.needs_decision for c in nd.candidate_ids}
    assert escalated <= listed, f"escalated {sorted(escalated - listed)} not in needs_decision"


@pytest.mark.parametrize("run", RUNS)
def test_plan_scores_follow_the_formulas(run: str) -> None:
    m, rec = mandate(run), recommendation(run)
    candidates: dict[str, Candidate] = {c.id: c for c in shortlist(run).candidates}
    options = [plan_option(p, candidates, calls(run), m) for p in rec.plans]
    for plan, option, scores in zip(rec.plans, options, score_all(options, m), strict=True):
        assert plan.landed_total == pytest.approx(option.landed_total, abs=0.01)
        assert plan.lead_time_days == option.lead_time_days
        assert plan.scores == pytest.approx(scores, abs=0.01)
    totals = [p.total_score for p in rec.plans]
    assert totals == sorted(totals, reverse=True), "plans must be ranked best first"


@pytest.mark.parametrize("run", RUNS)
def test_weights_used_follow_priorities(run: str) -> None:
    expected = load_scoring().plan_weights(mandate(run))
    for criterion, weight in recommendation(run).weights_used.items():
        assert weight == pytest.approx(expected[criterion], abs=0.01), criterion


@pytest.mark.parametrize("run", RUNS)
def test_total_score_follows_scoring(run: str) -> None:
    scoring = load_scoring()
    weights = scoring.plan_weights(mandate(run))
    for plan in recommendation(run).plans:
        total = sum(weights[c] * s for c, s in plan.scores.items())
        total -= sum(scoring.soft_miss_penalty[d.origin] for d in plan.deviations)
        if len(plan.lines) == 2:
            total -= scoring.split_penalty
        assert plan.total_score == pytest.approx(total, abs=0.01)


@pytest.mark.parametrize("run", RUNS)
def test_deviations_match_mandate(run: str) -> None:
    m = mandate(run)
    for plan in recommendation(run).plans:
        for d in plan.deviations:
            assert d.field in SOFT_FIELDS, f"{d.field} is not a soft field"
            assert d.field in m.provenance, f"{d.field} has no provenance in the mandate"
            assert d.origin is m.provenance[d.field].origin, f"{d.field}: origin differs"


# --- Prompts ------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", PROMPT_FILES)
def test_prompt_file_exists(name: str) -> None:
    assert (PROMPTS / name).is_file()


def test_buyer_prompt_variables_are_known() -> None:
    used = set(re.findall(r"\{\{\s*(\w+)\s*\}\}", (PROMPTS / "buyer.md").read_text()))
    unknown = used - set(Mandate.model_fields) - BUYER_EXTRA_VARS
    assert not unknown, f"buyer.md uses unknown variables {sorted(unknown)}"
