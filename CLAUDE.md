# Hackathon: autonomous procurement & supplier voice-negotiation agent

Two-person team, hackathon on 2026-12-07. We build **Supply Chain Challenge 1**: an agent that takes a purchase request, finds suppliers, calls them by voice, negotiates inside a mandate, compares offers and asks a human to approve. Demo case (the challenge's example request, our Run 1): 500 industrial temperature sensors, target €40/unit, max €22,500 incl. shipping, delivery ≤ 14 days. The suppliers in the demo are our own AI voice agents with different pricing/stock behaviour; our demo story (two requests, same supplier pool, different winners) is in `docs/demo-story.md`.

## Conventions

- Commands: `uv run run.py --mandate data/mandate.json` (CLI run; `--yes` answers everything), `uv run python -m app.bot` (Telegram bot), `uv run python -m app.ui --open` (live dashboard, port 8765), `uv run python -m app.calls.agents create --all` (makes the ElevenLabs agents from `data/elevenlabs/*.json`), `uv run pytest`.
- Run the tests after changing any file in `data/` or `prompts/`: `tests/test_content.py` checks that the content files agree with each other and with the contracts.
- Everything category-specific lives in one file per category, `data/categories/<id>.json`; code never branches on a category id.
- Code decides, the LLM writes text: selection, plans, ranking and `mandate_status` are computed in code; LLM steps only fill typed outputs or write reasons, and an invented € amount is sent back.
- Every agent event goes to `runs/<id>/events.jsonl` (`app/infra/events.py`); the dashboard and Logfire read from it. Every repo folder comes from `app/paths.py`.
- Replayed demo data is always labelled (`app/calls/replay.py`); `docs/technical.md` → "What is real, what is replayed" lists what is.
- Future work and pitched-only ideas are in `docs/plan/architecture.md` → Future work.

## Pipeline: three stages

Each stage's output is the next one's input, so they can be built and tested separately.

1. **Find and select suppliers.** The buyer sends a free-text request to the Telegram bot; an LLM turns it into a `Mandate` (hard and soft limits, region limits, priorities, and search queries and soft preferences inferred from them by rules); the buyer confirms it. Web research produces a `Shortlist` (every fact `verified` or `assumed`, with its source). Selection: code drops candidates that fail hard requirements, scores the rest and picks the top 3 + 1–2 reserves; an LLM writes a reason for each.
2. **Call suppliers.** The ElevenLabs buyer agent negotiates with each selected supplier's persona agent, asks for partial-quantity prices, and checks every offer with the `check_offer` code tool. Our own extraction turns each transcript into a `CallResult`.
3. **Plan and approve.** Code builds purchase plans (single-supplier, or a justified split across at most 2), scores them, and an LLM writes the explanation. The bot sends the `Recommendation` with approve/reject buttons; approval is the only path to draft PO(s), one per supplier in the plan.

## Stack

- **Python + uv.** Everything runs locally on one laptop: no hosting, no public webhook URL.
- **LangGraph** as a fixed workflow (no LLM supervisor): its `interrupt` pauses for approval, a checkpointer keeps state. Built from the organiser's multi-agent starter (removed from the repo once our graph replaced it).
- **pydantic-ai** for every LLM step, with `output_type` set to one of our Pydantic models. The model comes from the `MODEL` env var (default OpenAI; Claude is one switch away), so code stays provider-independent.
- **Voice: ElevenLabs Agents**, one buyer + four supplier personas, connected by a local Python audio bridge (ElevenLabs SDK, custom audio interface) and played through the speakers. Each agent's LLM is set in ElevenLabs. English only. Fallback: the same negotiation in text mode with the same prompt files.
- **Research:** pydantic-ai `WebSearchTool` with the OpenAI key. The demo uses a cached `data/cache/shortlist.json`.
- **Telegram bot** for intake, status and approval. Long polling (no webhook, so no public URL); only one process may poll a token at a time, so run the bot on one laptop only. Only `TELEGRAM_BUYER_CHAT_ID` may confirm or approve.

## Hard rules from the challenge and research

- The agent never makes a binding purchase. It collects quotes; a human approves; only then is a PO drafted.
- On every call the voice agent first says it is an AI acting for the company (EU AI Act Art. 50) and asks before recording (§201 StGB).
- Mandate constraints come in fixed hard/soft field pairs (`max_*`/`min_*`/`must_*`/`excluded_*` vs `target_*`/`preferred_*`/`nice_to_have`); a `provenance` map records each value's origin: `stated`, company `default`, or `inferred` by `data/sourcing_rules.json`. Inferred values only go into soft fields and are shown to the buyer for confirmation. Hard breaks exclude or escalate; soft misses cost score and show up as deviations.
- Negotiation stays inside the mandate (target/max price, total budget incl. shipping, lead time, payment terms), enforced in code by `check_offer`. Out-of-mandate offers escalate to the human.
- Results separate **verified** facts (datasheet, written quote, stock checked today) from **assumptions**, and label each. Every `verified` fact carries a source; a partial-quantity price the supplier did not clearly confirm is `assumed`.
- Ranking is code with weights from `data/scoring.json`, on landed total cost, delivery certainty and terms, not unit price alone. The LLM explains the ranking; it does not choose the winner. A plan that breaks a hard limit is listed as "needs your decision", never recommended.
- A split order is built only when the cheapest supplier cannot deliver the full quantity in time, and says so in `split_explanation`. At most 2 suppliers.
- Supplier personas are fictional companies, labelled as demo stand-ins for the shortlisted suppliers. Real companies are never called or imitated.

## Where things are

- `README.md` is for the jury and newcomers: what it solves, what it does not, future work. Technical detail (pipeline, enforced rules, live vs replayed table, stack, layout) is in `docs/technical.md`.
- `docs/plan/architecture.md` — the full design: workflow graph, data contracts, `check_offer`, selection and plan-building rules, config flags, fallbacks. Read it before building any pipeline piece.
- `docs/plan/tasks.md` — the hackathon build plan: who built what, in which order, with milestones.
- `docs/research/procurement-primer.md` — domain research. Reach for it when writing negotiation logic, system prompts, offer scoring or demo data. Relevant parts: §1 (buying process, negotiation, legal rules for AI phone calls), §2.4 (sensor market and prices), §5 (how experts judge), the "Cheat sheet" (mandate JSON, scoring weights, sample supplier quotes, landed-cost formula). §3 and anything labelled "Challenge 2" belong to a different challenge.
- `docs/pitch/Procurement_Agent_Pitch.pptx` — the pitch deck (C10). Keep it in step with the demo story and Future work.
- `.claude/skills/skill-ui/` — organiser's mAIkers design system (vendored from `maikers-community/skill-ui` @ 763c07a, 2026-12-03). Use it for any UI and for the final presentation/results page: read its `SKILL.md`, open `example.html`. Plain CSS + tokens, no Tailwind, DE/EN strings. Pages link its `assets/fonts/fonts.css`, `references/tokens.css`, `starter.css`, `overrides.css` in that order.

Layout: `app/` code: `stages/` (pipeline steps), `calls/` (call jobs, text/voice negotiation, demo replay), `domain/` (rule files, regions, scoring, check_offer), `pipeline/` (graph, stage bundle), `infra/` (event log, Logfire, prompt loading), `paths.py`, `bot.py`, `ui/` (the live dashboard); `prompts/` agent prompts and personas (Markdown), `data/` rule files and demo mandates, `data/examples/` (sample JSON per contract, also test fixtures), `data/cache/` (demo replay of research and calls), `tests/`, `docs/plan/schemas/` (JSON Schemas generated from `app/contracts.py`).

## Team workflow

One teammate works only through browser AI chats (no coding agent, no local repo tooling). They own the content files: mandate, personas, buyer prompt, scoring weights, PO template, example JSON, pitch and demo script. Keep all of these as standalone Markdown/JSON files, loaded by code rather than inlined in it, so they can paste them into a chat, edit them, and hand them back as whole files.
