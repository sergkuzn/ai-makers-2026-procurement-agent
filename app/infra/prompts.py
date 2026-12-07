"""Load Content's prompt files and fill their `{{name}}` placeholders (prompts/README.md).

Voice and text mode use the same functions, so both modes see the same prompt text.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

from app.domain.regions import in_eu
from app.domain.rule_files import only_category
from app.paths import PROMPTS_DIR

if TYPE_CHECKING:
    from collections.abc import Mapping

    from app.contracts import Candidate, Mandate

_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def spoken(value: Any) -> str | int | float:  # noqa: ANN401
    """A mandate value as the agent should read it."""
    if value is None:
        return "not specified"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, int | float | str):
        return value
    if isinstance(value, dict):
        return str(value.get("text") or json.dumps(value))
    if isinstance(value, list):
        return ", ".join(str(spoken(v)).replace("_", " ") for v in value) or "none"
    return str(value)


def supplier_context(candidate: Candidate) -> dict[str, str]:
    return {
        "supplier_name": candidate.name,
        "supplier_country": candidate.country,
        "supplier_region": "EU" if in_eu(candidate.country) else "outside the EU",
    }


def buyer_variables(mandate: Mandate, company: str, supplier: dict[str, str]) -> dict[str, Any]:
    """Every `{{name}}` in buyer.md: Mandate fields plus company and supplier context."""
    used = set(_PLACEHOLDER.findall((PROMPTS_DIR / "buyer.md").read_text()))
    category = only_category()
    values = {
        **mandate.model_dump(mode="json"),
        "company_name": company,
        "call_questions": " ".join(category.call_questions) if category else "none",
        **supplier,
    }
    return {name: spoken(values.get(name)) for name in sorted(used)}


def render(template: str, variables: Mapping[str, Any]) -> str:
    return _PLACEHOLDER.sub(lambda m: str(variables.get(m[1], m[0])), template)


def buyer_prompt(variables: Mapping[str, Any]) -> str:
    return render((PROMPTS_DIR / "buyer.md").read_text(), variables)


def persona_prompt(persona_id: str) -> str:
    return (PROMPTS_DIR / "personas" / f"{persona_id}.md").read_text()


def opening_line(prompt: str) -> str | None:
    """The quoted disclosure line in buyer.md §1, used as the buyer's first message."""
    match = re.search(r'^>\s*"(.+?)"\s*$', prompt, flags=re.MULTILINE)
    return match[1] if match else None
