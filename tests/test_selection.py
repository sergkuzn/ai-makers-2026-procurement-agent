"""Selection picks the demo story's suppliers in code (D10)."""

from __future__ import annotations

import pytest

from app.contracts import Mandate, Shortlist
from app.paths import DATA_DIR
from app.stages.research import add_duty_rates
from app.stages.selection import select

CASES = [
    ("mandate.json", "run1", ["cand_D", "cand_A", "cand_B"], {"cand_C", "cand_E", "cand_F"}),
    ("mandate_run2.json", "run2", ["cand_B", "cand_C", "cand_A"], {"cand_D", "cand_E", "cand_F"}),
]


@pytest.mark.parametrize(("mandate", "run", "called", "rejected"), CASES)
def test_select_matches_demo_story(
    mandate: str, run: str, called: list[str], rejected: set[str]
) -> None:
    m = Mandate.model_validate_json((DATA_DIR / mandate).read_bytes())
    sl = Shortlist.model_validate_json(
        (DATA_DIR / "examples" / f"shortlist_{run}.json").read_bytes()
    )
    sl = add_duty_rates(sl.model_copy(update={"selection": None}))
    sel = select(sl, m, llm=False).selection
    assert sel is not None
    # Code ranks by score; the story's call order is not part of the contract.
    assert {c.candidate_id for c in sel.called} == set(called)
    assert sel.called[0].candidate_id == called[0]
    assert {c.persona_id for c in sel.called} == {f"supplier_{c[-1].lower()}" for c in called}
    assert {r.candidate_id for r in sel.rejected} == rejected
