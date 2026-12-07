"""Graph state and the pipeline-internal models that never leave the code.

The contracts shared with Content live in `app/contracts.py`; these are internal: the call
transcript (D6 extends it), the buyer's answers to the graph's questions, and the draft POs.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal, TypedDict

from pydantic import Field

from app.contracts import (
    CallMode,
    CallResult,
    Contract,
    Mandate,
    Recommendation,
    Shortlist,
)
from app.domain.offers import CheckedOffer


class Turn(Contract):
    speaker: Literal["buyer", "supplier"]
    text: str


class Transcript(Contract):
    """One supplier call, the same format in voice and text mode (architecture.md → Voice)."""

    candidate_id: str
    persona_id: str
    mode: CallMode
    conversation_id: str | None = None
    turns: list[Turn] = Field(default_factory=list)
    offer_checks: list[CheckedOffer] = Field(
        default_factory=list, description="Every check_offer call the buyer agent made"
    )
    ref: str = Field(default="", description="Where this transcript is stored")


# --- Questions the graph asks the buyer (interrupt payloads) and the answers ------------------


class Question(StrEnum):
    CONFIRM_MANDATE = "confirm_mandate"
    CONFIRM_CALLS = "confirm_calls"
    APPROVE = "approve"


class MandateAnswer(Contract):
    """Answer to CONFIRM_MANDATE: one chosen resolution per conflict, in order."""

    confirmed: bool
    conflict_choices: list[str] = Field(default_factory=list)
    correction: str | None = Field(
        default=None, description="The buyer's correcting reply: pass 1 re-reads the request"
    )


class CallsAnswer(Contract):
    """Answer to CONFIRM_CALLS."""

    go: bool


class ApprovalAnswer(Contract):
    """Answer to APPROVE. `plan_index` None = the recommended plan."""

    approved: bool
    plan_index: int | None = None
    approved_by: str = "cli"


class DraftPO(Contract):
    candidate_id: str
    qty: int
    markdown: str


class PipelineState(TypedDict, total=False):
    request_text: str  # the buyer's free text; `understand` turns it into the mandate
    needs_reading: bool  # True = (re-)run pass 1 + 2 on request_text
    fixtures: str  # demo cache to replay in demo_mode: "run1" | "run2" | "live" (no cache)
    run_dir: str  # runs/<id>/: the calls write their logs, transcripts and results here
    mandate: Mandate
    shortlist: Shortlist
    transcripts: list[Transcript]
    call_results: list[CallResult]
    recommendation: Recommendation
    approval: ApprovalAnswer
    purchase_orders: list[DraftPO]
    stopped: str  # set when the buyer stops the run; the graph then ends
