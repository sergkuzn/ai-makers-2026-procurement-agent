"""Write JSON Schemas of the contracts to docs/plan/schemas/ for the content teammate.

Run: uv run python -m app.export_schemas
"""

import json
from pathlib import Path

from pydantic import BaseModel

from app.contracts import CallResult, Mandate, Recommendation, Shortlist
from app.domain.regions import RegionGroups
from app.domain.rule_files import CategoryProfile, CompanyPolicy, ScoringConfig, SourcingRules
from app.paths import ROOT

SCHEMA_DIR = ROOT / "docs" / "plan" / "schemas"

# File prefix in data/examples/ → model. Shared with the tests.
CONTRACTS: dict[str, type[BaseModel]] = {
    "mandate": Mandate,
    "shortlist": Shortlist,
    "call_result": CallResult,
    "recommendation": Recommendation,
}
# Content-owned rule files in data/ (category_profile: data/categories/*.json) → model.
RULE_FILES: dict[str, type[BaseModel]] = {
    "company_policy": CompanyPolicy,
    "scoring": ScoringConfig,
    "sourcing_rules": SourcingRules,
    "category_profile": CategoryProfile,
    "regions": RegionGroups,
}


def export(target: Path = SCHEMA_DIR) -> list[Path]:
    """Write one `<name>.schema.json` per contract and rule file.

    Args:
        target: Directory to write into; created if missing.

    Returns:
        The written file paths.
    """
    target.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, model in {**CONTRACTS, **RULE_FILES}.items():
        path = target / f"{name}.schema.json"
        schema = model.model_json_schema()
        path.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(path)
    return written


if __name__ == "__main__":
    for written_path in export():
        print(written_path)
