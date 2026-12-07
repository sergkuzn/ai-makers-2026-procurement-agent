# Task list

Two tracks run in parallel after one short joint step.

- **Dev**: works in the repo with a coding agent and builds all the code.
- **Content**: works only in browser AI chats and owns every prompt, persona, data file and the pitch. Content hands each file back whole; Dev commits it unchanged to the path given below.

The design behind these tasks is in `docs/plan/architecture.md` (Content: paste it into your chat as context). Tick a box when the task is done. Anything under **Stretch** waits until milestone M3.

## Milestones

- **M1 – Skeleton:** the pipeline runs end to end from `data/mandate.json`, using the example JSON as stand-ins for every stage, with approval typed in the terminal.
- **M2 – Real negotiation:** text-mode negotiations against the four personas produce real `CallResult`s; plans and the recommendation are computed from them.
- **M3 – Demo flow:** Telegram intake → research (cached) → selection → voice calls → recommendation → approve → draft PO, all working together.
- **M4 – Demo ready:** rehearsed twice, fallbacks tested (text mode, cached shortlist), pitch done.

## Step 0 – together, first (~30 min)

- [x] Read through the data contracts in `docs/plan/architecture.md` and agree on every field. Agreed 2026-12-07.
- [x] Read the demo story (`docs/demo-story.md`) together and agree on it. Story and numbers agreed 2026-12-07.
- [x] Dev sets up accounts and keys in `.env` (template: `env.example`): OpenAI, ElevenLabs (5 agents: buyer + A–D), Telegram bot token (from @BotFather). All set 2026-12-07.

## Dev track

**Order of work:** D3 → D4 (voice spike, 1.5 h max) → D5 → D6 → D7 → D8 → D8b (needs C1) → D8c (needs C3c; C3c's files are in and the model, loader and provenance check are done) → D10 → D9 → D12 (needs C9) → D11 → D13 → D14 → D15.

### Foundation (→ M1)

- [x] D1 Create the uv project in the repo root (`app/`, `prompts/`, `data/`, `env.example`), with dependencies `langgraph`, `pydantic-ai`, `elevenlabs`, `python-telegram-bot`.
- [x] D2 `app/contracts.py`: Pydantic models `Fact`, `Priorities`, `Conflict`, `Mandate` (hard/soft field pairs + `provenance` map), `Shortlist`, `CallResult`, `Recommendation`, with the validator "inferred values only in soft fields", plus a test that every file in `data/examples/` loads.
- [x] D3 LangGraph skeleton with the fixed edges; each node returns its example JSON; `interrupt` for approval in the CLI; `run.py --mandate`. *Done 2026-12-07: `app/pipeline/graph.py`; stand-in stages in `tests/stubs.py` (each real stage replaces one function there); buyer questions are `interrupt`s answered with a dict (`app/state.py` → `Question`), so the Telegram bot only has to answer the same three questions.*

### Negotiation core (→ M2)

- [x] D4 **Voice bridge spike, time-boxed to 1.5 h:** get two ElevenLabs agents talking to each other locally through custom audio interfaces, audible on the speakers. Decide: go, or text-mode-first for the demo. Do this early, because it is the biggest risk. *Done 2026-12-07: `app/calls/voice.py` (`uv run python -m app.calls.voice --supplier d`). A buyer-vs-D call ran 150 s cleanly: disclosure first, recording consent, stock, partial price, air freight, prepayment, two `check_offer` calls (stub until D5). Each turn takes as long as it is spoken, a few seconds each, with almost no gap between turns. Logs go to `runs/<id>/`: `events.jsonl`, `call.wav`, `transcript.json`, and each side's ElevenLabs record. Result: go. For Content: the opening line reads the whole `item_spec` aloud (~29 s); it should name the item in a few words.*
- [x] D5 `check_offer` and the landed-cost calculation, with unit tests for accept / counter / escalate / partial. *Done 2026-12-07: `app/domain/offers.py` (`OfferChecker`, one per call, remembers what it already asked for; `landed_cost`), `tests/test_offers.py` on the demo story's offers. Each hard break is countered once, then with each lever that could still fix it, then escalated. Each lever is pulled once; when none are left, an offer within the mandate is `accept`. The voice bridge uses it too.*
- [x] D6 Text-mode negotiation: a buyer agent and a supplier agent take turns, using the files in `prompts/`; `check_offer` as a tool; the output is a transcript. *Done 2026-12-07: `app/calls/negotiation.py` (`uv run python -m app.calls.negotiation --supplier d`). The buyer opens with the disclosure line and hangs up through an `end_call` output tool. Runs against D and A gave the demo story's numbers (D €32.50 net 30 after refusing prepayment, €17,637.50 landed; A over budget, framework offer turned down). Logs: `runs/<id>/events.jsonl` plus Logfire (`app/infra/observability.py`). Not yet wired into the graph's `calls` node: do that with D7, when `extract` reads real transcripts.*
- [x] D7 `extract`: transcript → `CallResult`, with validators (a `verified` fact needs a source; an unconfirmed tier stays `assumed`). Wire D6's `negotiate()` into the `calls` node at the same time. *Done 2026-12-07: `app/stages/extract.py` (LLM with `prompts/extract.md`, then code: metadata copied, a tier whose price or quantity is never said stays unconfirmed, one price per tier quantity, `mandate_status` decided by check_offer's hard-limit checks, a framework offer without `escalation_reason` is sent back to the LLM). `app/calls/jobs.py` holds both stages; the graph takes them from `Stages`, and the graph tests use `tests.stubs.STAGES`. Transcripts now carry every `check_offer` call. Demo cache: `data/cache/calls/run{1,2}_<letter>/` holds real text-mode calls for all six demo calls; with `demo_mode` they are replayed (a full run takes ~1 s), other calls run live in text mode. Cache a new call with `uv run python -m app.stages.extract <transcript.json> --cache run1`. Found in the real runs, for Content (C6): the buyer agent sets `commitment_required` for things that are not commitments ("subject to a written PO", "if your planning moves toward 500 units") and then hangs up too early; in Run 2 it asks B, which has all 500 in stock, for a partial quantity.*
- [x] D8 `plan`: single plans plus at most one capacity split (architecture.md → Plan building), deviations, hard limits, `needs_decision`, and the LLM reasoning → `Recommendation`. The criterion formulas and `total_score` already exist in `app/domain/scoring.py` (2026-12-07); D8 builds the plans and deviations around them. *Done 2026-12-07: `app/stages/plan.py`. `build_recommendation()` is all code and rebuilds both example recommendations number for number (`tests/test_plan.py`); the split's second line is the cheapest other supplier with enough capacity (not only full-capacity ones). Assumptions per plan: assumed duty rates, unverified must-have certificates, unconfirmed tiers, the call's open questions; `gaps` = every call's open questions plus nice-to-have certificates no called supplier offers. The LLM (`prompts/recommendation.md`) gets only computed numbers, including each plan's `more_than_recommended`; a € amount not among them is sent back, and if the LLM fails a code-written text is used. The graph takes the stage from `Stages.plan`; it writes `runs/<id>/recommendation.json` and logs to `runs/<id>/events.jsonl`; `tests.stubs.STAGES` runs the real plans with the code text. For Content (C7): extracted open questions are long and many (Run 2 lists five for A), and they all reach the buyer as gaps.*

### Real inputs and the interface (→ M3)

- [x] D8b `intake` pass 2 (code): merge `company_policy.json` defaults, then the category's defaults (stated > default > inferred), apply `sourcing_rules.json` → search queries, inferred soft values, lever order, conflicts, `rules_applied`. Test: it must rebuild `data/mandate.json`, `data/mandate_run2.json` and the two `data/examples/mandate_*.json` from their stated fields. *Done 2026-12-07: `app/stages/intake.py` (`complete_mandate` = pass 2, `read_request` = pass 1 LLM + pass 2; `uv run python -m app.stages.intake "<request>"`); `tests/test_intake.py` rebuilds all four mandates. Live pass 1 on both demo requests gives the same rules and conflict.*
- [x] D8c Category profile, one category only: ~~model and loader~~ (done 2026-12-07); pass 2 merges the only profile's defaults (with D8b), the buyer agent gets `call_questions` as a dynamic variable, research copies `import_data.duty_rate` into non-EU candidates. Skip the category pick and `research_checks` until there is a second profile. No code branches on a category id (architecture.md → Categories). *Done 2026-12-07: `rule_files.only_category()`; `{{call_questions}}` added to `prompts/buyer.md` as question 9 (Content: reword freely, keep the placeholder); `research.add_duty_rates()`.*
- [x] D9 `research`: search per `search_queries` (plus the item spec) inside the mandate's region limits, using pydantic-ai `WebSearchTool` (OpenAI) → `Shortlist`, a source validator, and writing to and reading from `data/cache/shortlist.json`. *Done 2026-12-07: `app/stages/research.py`. Demo mode reads `data/cache/shortlist_<run>.json` (copies of the example shortlists), else `shortlist.json`; live search is written but untested against the real web (`uv run python -m app.stages.research data/mandate.json`).*
- [x] D10 `select`: hard filter (incl. `regions.region_break`), score with `app/domain/scoring.py` on hints, call the top 3 in code; the LLM only writes one reason per candidate. Persona = `cand_X` → `supplier_x` (architecture.md → Selection). *Done 2026-12-07: `app/stages/selection.py`, `tests/test_selection.py` (both demo selections). Decided: a price hint is dropped only when more than 5% above the cap (`PRICE_HINT_TOLERANCE`), so Run 2 still calls C at €49 vs €48 while Run 1 drops it at €49 vs €45. Run 2's call order is by score (B, A, C), not the story's B, C, A.*
- [x] D11 Voice mode (the demo needs only one live call, see C11): plug the bridge into the `calls` node, load prompts via `conversation_config_override`, pass mandate values as dynamic variables, register `check_offer` as a client tool, collect the transcript. *Done 2026-12-07: `app.calls.voice.voice_call()`; `calls.place_call` uses it when `voice_mode` is `voice` and falls back to text mode on any failure. `config.live_calls` lists personas called live even when cached (demo Run 1: `"voice_mode": "voice", "live_calls": ["supplier_d"]`). Not yet run through the pipeline with real audio.*
- [x] D12 Telegram bot: free text → `Mandate` (pass 1 extraction) → message grouped as Must / Prefer / We assumed, plus conflict questions with one answer button per proposed resolution (e.g. **Allow air freight** / **EU only**) → confirm button or a correcting reply; call-list message (wait for approval if `confirm_before_calls`); `/stop`; recommendation message with approve/reject buttons that resume the graph. *Done 2026-12-07: `app/bot.py` (`uv run python -m app.bot`), graph gets an `understand` node (pass 1+2) and `MandateAnswer.correction`; the demo cache is picked by region limit + deadline (`replay.pick_fixtures`). Message texts are in code for now (C9 can replace them). Not yet tried against the real Telegram API. `/stop` cannot abort a step already running.*
- [x] D13 `draft_po`: fill `prompts/po_template.md`, one PO per supplier in the approved plan, and send it via Telegram. *Done 2026-12-07: `app/stages/po.py`; the bot sends each PO as a `.md` file.*

### Demo (→ M4)

- [ ] D14 `data/config.json` switches (`voice_mode`, `demo_mode`, `confirm_before_calls`; file and loader exist since D3, `confirm_before_calls` already works); a one-command demo run; pre-run Run 1's A and B calls and all of Run 2's calls in text mode and cache them; test the text-mode fallback on the demo laptop.
- [ ] D15 Two full rehearsals with Content; fix whatever breaks.

## Content track

Each file goes to the path shown. Write every file so that it works pasted into a chat by itself.

**Order of work:** C6 → C1 (extra requests) → C3c → C9 → C11 → C10 → D15 rehearsals. If you finish early: S6, S5, S3.

### Data (needed for M1)

- [x] C1 `data/mandate.json` and `data/mandate_run2.json`: *(Dev rewrote both on 2026-12-07 for the simplified story below: Run 1 is the challenge's example request, Run 2 is DACH only.)* the mandates the two demo requests should produce (start from the primer's "Cheat sheet → Negotiation mandate"), plus `allow_split: true`, `max_suppliers: 2`, `min_split_qty`. Put each constraint in its hard or soft field (table in `architecture.md` → Mandate) and record in `provenance` where it came from, quoting the request's words. Also write 1–2 more request texts with the mandates you expect from them (e.g. "as cheap as possible", "urgent, reliability matters"): Dev's test cases for intake, as `data/examples/mandate_no_priorities.json` and `data/examples/mandate_eu_only.json`. *Mandates delivered 2026-12-07; the two extra mandates delivered the same day. Dev rebuilt `mandate_eu_only.json`: its request (cheapest, 14 days, EU only) fires the cost rules and the air-freight conflict, pre-answered "EU only".*
- [x] C2 `data/examples/`: one sample `Shortlist` per demo run (about 6 candidates each, mixing verified and assumed facts), one `CallResult` per call in the demo story (Run 1: D, A, B; Run 2: B, C, A), and one `Recommendation` per run matching the expected result. They must follow the contracts exactly, because they are Dev's test data: paste the matching file from `docs/plan/schemas/` into your chat and name each file as `data/examples/README.md` says.
- [x] C3 `data/scoring.json`: `selection` weights, `plan` weights (35 / 25 / 15 / 15 / 10 from the primer), `split_penalty`, `split_saving_threshold`, `priority_multipliers` (priority 0–3 → weight factor), `soft_miss_penalty` (stated vs inferred).
- [x] C3b `data/company_policy.json` (defaults for every request: certificates, no prepayment, minimum payment terms, ship-to) and `data/sourcing_rules.json` (rules `{id, when, then, reason}`: must include the rules the demo story uses: lowest price → also search low-cost regions, with freight and duties counted; urgent or reliability → prefer DE/AT/EU distributors with stock; hard lead time ≤ 14 days + sea-freight region → conflict question "allow air freight or EU only"). Keep it to 6–10 rules a procurement expert would agree with; use the primer for the reasoning.
- [x] C3c `data/categories/industrial_sensors.json`: the sensors category profile (fields in architecture.md → Categories): defaults (move CE and RoHS/REACH here from `company_policy.json`, keep ISO 9001 there), research checks, extra call questions, import data (HS code hint and a duty rate marked as assumed). Hand back `company_policy.json` without CE/RoHS at the same time.

### Prompts (needed for M2)

- [x] C4 `prompts/buyer.md`: the buyer agent's system prompt. Must include: the opening line ("I am an AI assistant calling on behalf of …") and the question about recording; the question list (stock, how many units within the required lead time, price at 500 and at a partial quantity, shipping, transport mode and duties for non-EU suppliers, lead time, payment terms, alternatives); negotiating with the levers in order; calling `check_offer` before reacting to any offer; refusing prepayment by citing company policy; treating any commitment beyond this order (framework contract, annual volume) as outside its authority; the escalation wording ("I need to check with my buyer"); a polite close that commits to nothing.
- [x] C5 `prompts/personas/supplier_a.md` … `supplier_d.md` (the four in the demo story): a fictional company name and region, the product, price tiers, stock, real capacity within 10 and 14 days, freight options, shipping, payment terms, a hidden lowest price, and negotiation behaviour (what they give, what they refuse). Never use a real company's name.
- [ ] C6 **Role-play test in a browser chat:** run the buyer prompt against each persona as text, check that the AI disclosure comes first, that the buyer never goes above the max price, that the partial-quantity question gets asked, that D's prepayment is refused and A's framework offer is escalated, and that each run ends with the expected numbers. Fix the prompts, then hand them over.
- [x] C7 `prompts/extract.md` and `prompts/recommendation.md`: instructions for turning a transcript into a `CallResult`, and the style of the recommendation text (short, plain, always naming the split reason and the assumptions).

### Interface and pitch (needed for M3/M4)

- [x] C8 `prompts/po_template.md`: a draft purchase order, clearly marked "DRAFT – not sent".
- [ ] C9 `prompts/telegram_messages.md`: the texts for mandate confirmation (Must / Prefer / We assumed, and the air-freight conflict question with its buttons), the call list, call progress, the recommendation, the approval and rejection confirmations. *Only the mandate confirmation is written so far (2026-12-07).*
- [x] C10 Pitch: deck in `docs/pitch/Procurement_Agent_Pitch.pptx` (2026-12-07; planned as `docs/pitch/pitch.md`): problem → live demo → why it is safe (mandate in code, human approval, AI disclosure) → business value → future work (list in architecture.md → Future work: more categories as profile files, handover to a human with a spoken briefing, TARIC duties, real phone calls, supplier history, ERP). Use the challenge's business-benefit criteria and the primer §5 (how experts judge).
- [ ] C11 Demo script (`docs/pitch/demo-script.md`) for the two runs (time-boxed: research from cache, **only one live voice call, D**; A and B shown from cached calls): Run 1 live up to and including D's call, Run 2 live up to the selection and then the cached calls; what we say during each step, the punchline ("same suppliers, different priorities, different winner — and the agent explains why"), what to do if a call goes wrong (switch to text mode), and 5 likely jury questions with answers.

## Demo story

Agreed 2026-12-07, simplified the same day: see [docs/demo-story.md](../demo-story.md).

## Stretch (after M3)

- [ ] S1 Voice input to the Telegram bot (Dev)
- [ ] S2 A page-fetch tool for research, so more facts can be marked verified (Dev)
- [x] S3 A live status page with the skill-ui design system (Dev; Content writes the copy) *Done 2026-12-07: `app/ui/` (`uv run python -m app.ui --open`), see architecture.md → Live dashboard.*
- [ ] S4 A second round of calls to confirm split prices (Dev + Content prompt)
- [ ] S5 One supplier call in German (Content persona + Dev config)
- [ ] S6 A second category profile, `data/categories/confectionery.json` (chocolate bars: HACCP, IFS/BRC, shelf life, traceability, import health certificate), shown at intake only, to prove a new category is just a file (Content; Dev checks it loads)
