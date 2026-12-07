"""Text-mode negotiation loop, offline: a scripted model plays both sides."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.calls.negotiation import negotiate
from app.contracts import CallMode, Mandate, Shortlist
from app.domain.offers import Decision
from app.infra.events import EventLog

DATA = Path(__file__).resolve().parent.parent / "data"
D_OFFER = {
    "unit_price": 31.5,
    "qty": 500,
    "lead_time_days": 12,
    "shipping_cost": 900,
    "payment_terms": "30% prepayment, rest net 30",
    "prepayment_required": True,
}


def scripted(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """Supplier: one offer. Buyer: check it, react, then hang up."""
    if not any(t.name == "check_offer" for t in info.function_tools):
        return ModelResponse(
            parts=[TextPart("€31.50, 500 units, 12 days by air, 30% prepayment.")]
        )
    last = messages[-1]
    returned = (
        [p for p in last.parts if isinstance(p, ToolReturnPart)]
        if isinstance(last, ModelRequest)
        else []
    )
    if not returned:
        return ModelResponse(
            parts=[
                ThinkingPart("Offer stated: check it first."),
                ToolCallPart("check_offer", D_OFFER),
            ]
        )
    words = "We cannot do prepayment. I'll check with my buyer, goodbye."
    return ModelResponse(
        parts=[ToolCallPart("end_call", {"closing_words": words, "reason": "needs the buyer"})]
    )


def test_negotiate_runs_both_sides_and_logs(tmp_path: Path) -> None:
    mandate = Mandate.model_validate_json((DATA / "mandate.json").read_bytes())
    shortlist = Shortlist.model_validate_json((DATA / "examples/shortlist_run1.json").read_bytes())
    candidate = next(c for c in shortlist.candidates if c.id == "cand_D")
    with EventLog(tmp_path / "events.jsonl", console=None) as log:
        transcript = negotiate(
            mandate,
            candidate,
            "supplier_d",
            log,
            model=FunctionModel(scripted),
            company="Muster GmbH",
        )

    assert transcript.mode is CallMode.TEXT and transcript.conversation_id
    speakers = [t.speaker for t in transcript.turns]
    assert speakers == ["buyer", "supplier", "buyer"]
    assert transcript.turns[0].text.startswith("Hello, I am an AI assistant")

    events = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    kinds = [(e["source"], e["kind"]) for e in events]
    assert ("buyer", "reasoning") in kinds
    result = next(e for e in events if e["kind"] == "tool_result" and e["tool"] == "check_offer")
    assert f'"decision":"{Decision.COUNTER}"' in result["text"].replace(" ", "")
    assert kinds[-1] == ("buyer", "session")  # hung up
