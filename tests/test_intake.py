"""Pass 2 rebuilds the Content mandates from their stated fields alone (D8b)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.contracts import Mandate, Origin
from app.paths import DATA_DIR
from app.stages.intake import complete_mandate

MANDATES = [
    DATA_DIR / "mandate.json",
    DATA_DIR / "mandate_run2.json",
    DATA_DIR / "examples" / "mandate_no_priorities.json",
    DATA_DIR / "examples" / "mandate_eu_only.json",
]
PASS_1 = ("request_text", "item_spec", "qty", "priorities", "open_questions")


def stated_only(expected: dict[str, Any]) -> dict[str, Any]:
    prov = {k: v for k, v in expected["provenance"].items() if v["origin"] == Origin.STATED}
    data = {k: expected[k] for k in PASS_1 if k in expected}
    data.update({k: expected[k] for k in prov})
    data["provenance"] = prov
    return data


def normalised(m: dict[str, Any]) -> dict[str, Any]:
    m = dict(m)
    m["confirmed_by_buyer"] = False
    m["conflicts"] = [{**c, "chosen": None} for c in m["conflicts"]]
    for field in ("must_have_certificates", "nice_to_have_certificates"):
        m[field] = sorted(m[field])
    return m


@pytest.mark.parametrize("path", MANDATES, ids=lambda p: p.name)
def test_pass_2_rebuilds_mandate(path: Any) -> None:  # noqa: ANN401
    expected = json.loads(path.read_text())
    rebuilt = complete_mandate(stated_only(expected)).model_dump(mode="json")
    want = Mandate.model_validate(expected).model_dump(mode="json")
    assert normalised(rebuilt) == normalised(want)
