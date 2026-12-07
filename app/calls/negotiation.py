"""Text-mode negotiation (D6): a buyer agent and a supplier agent take turns in writing.

Same prompt files and the same check_offer as a voice call, and the same `Transcript` out, so
`extract` cannot tell the modes apart (architecture.md → Voice). Every utterance, tool call and
reasoning summary goes to `runs/<id>/events.jsonl` and, once set up, to Logfire.

    uv run python -m app.calls.negotiation --supplier d                       # Run 1 mandate
    uv run python -m app.calls.negotiation --supplier b --mandate data/mandate_run2.json \
        --shortlist data/examples/shortlist_run2.json
"""

from __future__ import annotations

import argparse
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from dotenv import load_dotenv
from pydantic_ai import Agent, RunContext, ToolOutput
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.settings import ModelSettings

from app.config import llm_model
from app.contracts import CallMode, Candidate, Mandate, Shortlist
from app.domain.offers import Offer, OfferCheck, OfferChecker
from app.domain.rule_files import load_company_policy
from app.infra.events import EventLog, log_messages
from app.infra.observability import setup_logfire, span
from app.infra.prompts import (
    buyer_prompt,
    buyer_variables,
    opening_line,
    persona_prompt,
    supplier_context,
)
from app.paths import DATA_DIR, ROOT, RUNS_DIR
from app.state import Transcript, Turn

if TYPE_CHECKING:
    from pydantic_ai.messages import ModelMessage
    from pydantic_ai.models import Model

# Readable reasoning from any provider that supports it, so we can see why an agent did something.
# The buyer thinks a little (gpt-5.4-mini does not reason by default); the personas just act.
BUYER_SETTINGS = ModelSettings(thinking="low", thinking_summary=True)
SUPPLIER_SETTINGS = ModelSettings(thinking_summary=True)
# Text-mode framing only; what to say and how to negotiate stays in Content's prompt files.
CHANNEL_NOTE = (
    "\n\n---\nThis phone call runs as text. Reply with only the words you say aloud, "
    "1–2 sentences, no markdown."
)
BUYER_END_NOTE = (
    " Only when the whole conversation is finished, give your closing words through end_call "
    "instead of a normal reply."
)
PICKUP = "(The supplier picks up the phone.)"


@dataclass
class CallDeps:
    role: str
    log: EventLog
    checker: OfferChecker | None = None
    ended: bool = False
    end_reason: str = ""


def end_call(ctx: RunContext[CallDeps], closing_words: str, reason: str) -> str:
    """Say your closing words and hang up. Use it only when the conversation is finished.

    Args:
        closing_words: Your last sentence to the supplier, e.g. a polite goodbye.
        reason: Why the call is over, e.g. "quote collected" or "needs the buyer's decision".
    """
    ctx.deps.ended, ctx.deps.end_reason = True, reason
    return closing_words


def check_offer(ctx: RunContext[CallDeps], offer: Offer) -> OfferCheck:
    """Check the supplier's latest offer against the mandate before reacting to it.

    Call it whenever the supplier states or changes a price, quantity, lead time, shipping cost
    or payment terms. Follow `decision` and `suggested_ask`.
    """
    assert ctx.deps.checker is not None
    return ctx.deps.checker(offer)  # the checker keeps its history for the transcript


def build_agents(
    model: Model | str, buyer_instructions: str, persona: str
) -> tuple[Agent[CallDeps, str], Agent[CallDeps, str]]:
    buyer = Agent(
        model,
        name="buyer",
        deps_type=CallDeps,
        instructions=buyer_instructions + CHANNEL_NOTE + BUYER_END_NOTE,
        model_settings=BUYER_SETTINGS,
        tools=[check_offer],
        output_type=[str, ToolOutput(end_call, name="end_call")],  # ends the run
    )
    supplier = Agent(
        model,
        name="supplier",
        deps_type=CallDeps,
        instructions=persona + CHANNEL_NOTE,
        model_settings=SUPPLIER_SETTINGS,
    )  # the buyer ends the call, as in voice mode
    return buyer, supplier


def negotiate(
    mandate: Mandate,
    candidate: Candidate,
    persona_id: str,
    log: EventLog,
    *,
    model: Model | str | None = None,
    company: str | None = None,
    max_turns: int = 30,
) -> Transcript:
    """Run one text-mode call; the buyer opens with the disclosure line, as in voice mode."""
    variables = buyer_variables(
        mandate, company or load_company_policy().company_name, supplier_context(candidate)
    )
    instructions = buyer_prompt(variables)
    opening = opening_line(instructions)
    if not opening:
        raise ValueError("buyer.md has no quoted opening line in §1")
    buyer, supplier = build_agents(model or llm_model(), instructions, persona_prompt(persona_id))
    duty = candidate.duty_rate.value if candidate.duty_rate else 0.0
    buyer_deps = CallDeps("buyer", log, OfferChecker(mandate, duty_rate_pct=duty))
    supplier_deps = CallDeps("supplier", log)
    conversation_id = f"text-{uuid.uuid4().hex[:12]}"

    turns = [Turn(speaker="buyer", text=opening)]
    log.emit("buyer", "said", text=opening)
    buyer_history: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart(PICKUP)]),
        ModelResponse(parts=[TextPart(opening)]),
    ]
    supplier_history: list[ModelMessage] = []
    last = opening
    with span(
        "negotiate {persona_id}",
        persona_id=persona_id,
        candidate_id=candidate.id,
        conversation_id=conversation_id,
    ):
        sides = [(supplier, supplier_deps, supplier_history), (buyer, buyer_deps, buyer_history)]
        for i in range(2 * max_turns):  # the supplier answers the opening line first
            agent, deps, history = sides[i % 2]
            result = agent.run_sync(last, message_history=history, deps=deps)
            history[:] = result.all_messages()
            log_messages(log, deps.role, result.new_messages())
            if text := result.output.strip():
                log.emit(deps.role, "said", text=text)
                turns.append(Turn(speaker=deps.role, text=text))
                last = text
            if deps.ended:
                log.emit(deps.role, "session", text=f"hung up: {deps.end_reason}")
                break
        else:
            log.emit("bridge", "warning", text=f"stopped after {max_turns} rounds")
    return Transcript(
        candidate_id=candidate.id,
        persona_id=persona_id,
        mode=CallMode.TEXT,
        conversation_id=conversation_id,
        turns=turns,
        offer_checks=buyer_deps.checker.history if buyer_deps.checker else [],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--supplier", choices="abcd", default="d", help="persona to call")
    parser.add_argument("--mandate", type=Path, default=DATA_DIR / "mandate.json")
    parser.add_argument(
        "--shortlist", type=Path, default=DATA_DIR / "examples/shortlist_run1.json"
    )
    parser.add_argument("--max-turns", type=int, default=30)
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    setup_logfire()

    persona_id, candidate_id = f"supplier_{args.supplier}", f"cand_{args.supplier.upper()}"
    mandate = Mandate.model_validate_json(args.mandate.read_bytes())
    shortlist = Shortlist.model_validate_json(args.shortlist.read_bytes())
    candidate = next(c for c in shortlist.candidates if c.id == candidate_id)
    run_dir = RUNS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-text-{persona_id}"
    with EventLog(run_dir / "events.jsonl") as log:
        log.emit("bridge", "session", text=f"buyer → {candidate.name} ({persona_id}), text mode")
        transcript = negotiate(mandate, candidate, persona_id, log, max_turns=args.max_turns)
        (run_dir / "transcript.json").write_text(transcript.model_dump_json(indent=2))
        log.emit("bridge", "session", text=f"{len(transcript.turns)} turns, files in {run_dir}")


if __name__ == "__main__":
    main()
