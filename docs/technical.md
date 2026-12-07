# Technical overview

The short version for developers: how the pipeline works, which rules the code enforces, what the demo replays, the stack and the repo layout. The full design is in [plan/architecture.md](plan/architecture.md); terms are in [GLOSSARY.md](../GLOSSARY.md); setup is in [SETUP.md](../SETUP.md).

## How it works

A fixed LangGraph workflow (no LLM supervisor) in three stages; each stage's output is the next one's input.

1. **Find and select suppliers.** The buyer writes to a Telegram bot. An LLM turns the request into a `Mandate`: hard and soft limits, region limits, priorities, plus search queries and soft preferences inferred by rules in `data/sourcing_rules.json`. The buyer confirms it. Research produces a `Shortlist` in which every fact is `verified` (with its source) or `assumed`. Code drops candidates that break hard limits, scores the rest and picks the top 3 plus reserves; an LLM only writes the reasons.
2. **Call suppliers.** An ElevenLabs buyer agent negotiates with each supplier's persona agent through a local audio bridge, asks for partial-quantity prices and checks every offer with the `check_offer` code tool. Our extraction step turns each transcript into a `CallResult`.
3. **Plan and approve.** Code builds purchase plans (one supplier, or a split across at most two) and ranks them with the weights in `data/scoring.json`. An LLM writes the explanation. The bot sends the recommendation with approve/reject buttons. Approval is the only way to get draft POs.

## Rules the code enforces

- The voice agent first says it is an AI acting for the company (EU AI Act Art. 50) and asks before recording (§201 StGB).
- Every mandate value records where it came from:
  - `stated`: the buyer wrote it in the request ("max €22,500 incl. shipping").
  - `default`: company policy or the product category fills it in when the request is silent (ISO 9001 from policy, CE/RoHS for industrial sensors, sanctioned countries always excluded).
  - `inferred`: a rule in `data/sourcing_rules.json` derived it from what the buyer said ("urgent" → prefer suppliers with stock on hand).

  Inferred values are guesses, so they only go into soft fields (preferences that cost score, never exclude a supplier), and the bot shows them under **We assumed** for the buyer to confirm.
- Offers outside the mandate are escalated to the human, never accepted.
- The ranking is computed in code on landed total cost, delivery certainty and terms. The LLM explains it but does not pick the winner. A plan that breaks a hard limit is shown as "needs your decision", never recommended.
- Supplier personas are fictional demo stand-ins. No real company is called or imitated.

## What is real, what is replayed

Every stage is built and runs for real. To keep the demo short and repeatable, `demo_mode` replays recorded research and calls from [data/cache/](../data/cache/README.md). Each replay is labelled where it shows up: in the terminal, the bot and the dashboard (`replayed from data/cache/…`, or `replayed` / `live voice` / `live text` per call).

| Stage | Always real | Replayed or simulated in the demo |
|---|---|---|
| Request → mandate | LLM read plus rule-based completion (`app/stages/intake.py`) | `run.py --mandate` skips the read and loads a ready mandate file |
| Research | Live web search (`app/stages/research.py`) | **Replayed**: a hand-written, fictional shortlist per demo run (`data/cache/shortlist_run*.json`; its "verified" sources are `*.example.*` pages) |
| Selection | Filtering, scoring and picking in code | If the LLM fails, code writes the reasons (logged as a warning) |
| Calls | Buyer agent, `check_offer`, voice bridge, text fallback | Suppliers are **always our fictional AI personas** (`prompts/personas/`). Run 1: D is called live by voice, A and B are **replayed recordings**. Run 2: all **replayed** |
| Extraction | LLM plus code checks (`app/stages/extract.py`) | Replayed calls reuse the CallResult extracted when they were recorded |
| Plans and ranking | All code (`app/stages/plan.py`, `app/domain/scoring.py`) | If the LLM fails, code writes the explanation (logged as a warning) |
| Approval, PO | Human approval, then a draft PO | The PO is a draft and is never sent |

`tests/stubs.py` holds offline stand-ins that load `data/examples/`. Only the tests use them, never the app.

## Stack

Python 3.12 + uv, LangGraph (`interrupt` for approval, checkpointer), pydantic-ai for every LLM step (typed outputs; provider set by the `MODEL` env var), ElevenLabs Agents for voice (one buyer, four supplier personas), python-telegram-bot (long polling, no public URL), Logfire for tracing. The live dashboard uses the mAIkers design system (vendored skill in `.claude/skills/skill-ui/`, MIT).

## Switches

In `data/config.json`: `voice_mode` (`voice` or `text`), `demo_mode` (research and calls are replayed from `data/cache/`), and `live_calls` (personas that are always called live, e.g. `supplier_d`). If voice fails, the same negotiation runs in text mode with the same prompts. Every agent event goes to `runs/<id>/events.jsonl`.

## Layout

| Path | What |
|---|---|
| `app/contracts.py` | Pydantic data contracts (source of truth); JSON Schemas in `docs/plan/schemas/` |
| `app/stages/` | Pipeline steps in order: `intake`, `research`, `selection`, `extract`, `plan`, `po` |
| `app/calls/` | Supplier calls: `jobs` (place / replay a call), `negotiation` (text), `voice` (ElevenLabs bridge), `replay` (demo cache) |
| `app/domain/` | Code without LLMs: `rule_files`, `regions`, `scoring`, `offers` (`check_offer`) |
| `app/pipeline/` | `graph` (LangGraph workflow), `stages` (the stage bundle tests swap out) |
| `app/infra/` | `events` (run log), `observability` (Logfire), `prompts` (prompt files), `text` |
| `app/bot.py`, `app/ui/` | Telegram bot, live dashboard; `app/paths.py` holds every repo folder |
| `prompts/` | Buyer prompt, supplier personas, extraction, recommendation, PO template, bot messages |
| `data/` | Mandates (`mandate.json` = Run 1, `mandate_run2.json`), company policy, scoring weights, sourcing rules, regions, category profile (`categories/`), demo cache of research and calls (`cache/`), example contracts that double as test fixtures (`examples/`) |
| `tests/` | Unit and cross-file consistency tests |
| `docs/` | Demo story, design and task plan (`plan/`), domain research (`research/`), pitch deck (`pitch/Procurement_Agent_Pitch.pptx`) |

Conventions for coding agents are in [CLAUDE.md](../CLAUDE.md).
