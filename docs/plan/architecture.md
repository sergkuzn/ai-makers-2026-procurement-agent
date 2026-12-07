# Architecture

Agreed by the team on 2026-12-07, simplified the same day (one scoring set, no strategy stances, splits only for capacity, region groups). CLAUDE.md holds the summary and the hard rules; this file holds the detail. The Pydantic models in `app/contracts.py` are the source of truth for the contracts; the field lists below are an overview. JSON Schemas for pasting into a chat: `docs/plan/schemas/` (regenerate with `uv run python -m app.export_schemas`).

## Workflow graph (LangGraph, fixed edges)

```text
understand ─► intake ─► research ─► select ─► [confirm_calls?] ─► calls ─► extract ─► plan ─► approval (interrupt) ─► draft_po ─► END
  ▲              │                               │                                              │
  └─ correction ─┘                          Telegram: call list + reasons;                Telegram: Recommendation,
Telegram: free text → Mandate,              waits for approval only if                     approve / reject buttons
buyer confirms (one tap)                    confirm_before_calls = true
```

- `understand` + `intake`: three passes; `understand` runs passes 1–2, `intake` asks the buyer (pass 3). (1) A pydantic-ai agent extracts what the request **states**: requirements with quoted evidence, hard/soft read from the wording, region limits as countries or group names (see Regions), and priorities. (2) Code merges in `company_policy.json` defaults, then the category profile's defaults, and applies `sourcing_rules.json` plus the profile's own rules → search queries, inferred soft requirements, lever order, conflicts. (3) The bot shows the mandate in three groups (**Must** / **Prefer** / **We assumed**) plus any conflict questions; the buyer confirms or corrects in a reply, which re-runs pass 1. Fallback entry: `uv run run.py --mandate data/mandate.json`.
- `research`: pydantic-ai agent with `WebSearchTool` (OpenAI Responses model), `output_type=Shortlist`. An output validator rejects any `verified` fact without a `source` (raises `ModelRetry`). With `demo_mode` on, it loads `data/cache/shortlist_<run>.json` for a demo run, else `data/cache/shortlist.json` (the last live search), and records the file in `Shortlist.replayed_from` so every screen labels it as replayed (`data/cache/README.md`).
- `select`: code filters, scores and picks; an LLM writes the reasons (see Selection).
- `calls`: one negotiation per selected supplier. Run them one after another in voice mode, because the audio of parallel calls would overlap.
- `extract`: pydantic-ai agent, transcript → `CallResult`.
- `plan`: code builds and scores plans; an LLM writes the reasons → `Recommendation`.
- `approval`: `interrupt`; the Telegram button press resumes the graph with `Command(resume=...)`.
- `draft_po`: fills the PO template, one PO per supplier in the approved plan. Runs only after approval.

## Data contracts

Pydantic models in `app/contracts.py`. The content teammate keeps one or more sample JSON files per model in `data/examples/`, which double as test fixtures.

**Fact** — `{value, status: "verified" | "assumed", source: url | "call:<id>" | null, note}`. Use it for every supplier claim (price, stock, lead time, certificates).

**PaymentTerms** — `{net_days, discount_pct, discount_days, text}`, so "2% 10 days, net 30" can be compared in code.

**Hard vs soft: paired fields, no per-field flag.** Each negotiable dimension has a fixed pair of plain, optional fields: a **hard** one (`max_*` / `min_*` / `must_*` / `excluded_*`) and a **soft** one (`target_*` / `preferred_*` / `nice_to_have`). Whether a constraint is hard is decided by which field it sits in, so code reads plain values (`price > m.max_unit_net` ⇒ escalate) and never checks a strength flag. `null` = the buyer said nothing about it. This is how procurement mandates are usually written (the primer's mandate already uses target/max, preferred/min_acceptable, must_have/nice_to_have). Wording decides the field: "must" / "max" / "no more than" / "at the latest" ⇒ hard field; "should" / "aim for" / "ideally" / "prioritise" ⇒ soft field.

**Provenance** — one map beside the fields instead of a wrapper around each: `provenance: {field_name: {origin: "stated" | "default" | "inferred", evidence}}`. `stated` = said in the request, or chosen by the buyer in a conflict question (`evidence` quotes the words or names the button); `default` = `data/company_policy.json` or the category profile (`evidence` is `company_policy.json: <policy key>` or `categories/<id>.json: <key>`; a list merged from both joins the two references with ` + `); `inferred` = `data/sourcing_rules.json` (`evidence` is the rule id). **Precedence: stated > default > inferred**: a rule never overwrites a value the request or a default set, and a default list (e.g. `excluded_regions: ["sanctioned"]`) is always kept, with the buyer's own entries added. Besides the table's fields, `ship_to`, `allow_split` and `max_suppliers` may carry provenance; they count as hard. **Validator:** an `inferred` entry may only point at a soft field, so only the buyer's words or company policy create a hard limit.

**Priorities** — what the buyer cares about most, read from the wording: one level 0–3 per scoring criterion (`landed_cost`, `delivery_certainty`, `technical_fit`, `supplier_reliability`, `commercial_terms`), with `evidence` per non-default value. "As cheap as possible" ⇒ `landed_cost: 3`; "urgent", "fast" ⇒ `delivery_certainty: 3`; "reliable supplier", "critical part" ⇒ `supplier_reliability: 3`. Default is 1 for everything. Priorities scale the weights in `scoring.json` (see Plan building).

**Search** — `search_queries[]` (what research searches, next to the item spec) and `rules_applied[]` (ids of the sourcing rules that fired, shown with their `reason` under "We assumed"). Both come from `data/sourcing_rules.json`, never invented freely. E.g. `landed_cost: 3` ⇒ also search low-cost manufacturing regions; `delivery_certainty: 3` ⇒ search distributors with stock.

**Conflict** — `{fields: [names], explanation, resolutions: [{label, set}], chosen}`. Each resolution is a Telegram button; `set` holds the mandate fields it changes (`{"allowed_regions": ["EU"]}` for **EU only**, `{}` for **Allow air freight**). The graph applies the chosen one's `set` with origin `stated` and evidence = the label. E.g. "lowest price points to Asian manufacturers, but the hard 14-day lead time rules out sea freight: allow air freight (duties in landed cost), or search the EU only?"

#### Mandate

| Dimension | Hard field (break ⇒ exclude / escalate) | Soft field (miss ⇒ score penalty + deviation) |
|---|---|---|
| Product | `item_spec`, `must_have_certificates` | `nice_to_have_certificates` |
| Quantity | `qty`, `min_split_qty` | — |
| Price | `max_unit_net`, `max_total_incl_shipping` | `target_unit_net` |
| Delivery | `max_lead_time_days` | `preferred_lead_time_days` |
| Payment | `min_payment_terms`, `prepayment_allowed` | `preferred_payment_terms` |
| Region | `allowed_regions` (only these), `excluded_regions` (never these) | `preferred_regions` |
| Supplier | `excluded_supplier_types` | `preferred_supplier_types` |

Plus: `request_text`, `ship_to`, `provenance`, `priorities`, `search_queries[]`, `rules_applied[]`, `conflicts[]`, `open_questions[]`, `levers_in_order` (from the first rule that sets it, else `company_policy.json`), `allow_split` (default true), `max_suppliers` (default 2), `confirmed_by_buyer` (the graph does not leave `intake` until it is true). Add a row only when the demo needs it.

The demo values are in `data/mandate.json` (Run 1 = the challenge's example request) and `data/mandate_run2.json`.

#### Regions

A region value is an ISO country code (`"DE"`) or a group name from `data/regions.json` (Content-owned): `EU`, `EEA`, `DACH`, `Europe`, `Eastern Europe`, `Asia`, `sanctioned`. `app/domain/regions.py` normalises names on the way into a `Mandate` ("Germany", "deu" → `DE`; "dach" → `DACH`; pycountry does the country lookup) and rejects anything else with a message listing the groups, so intake's LLM retries. Code only compares countries: a candidate breaks the limits if its `country` is in `excluded_regions` or, when `allowed_regions` is set, not in it. Company policy always adds `excluded_regions: ["sanctioned"]`.

| Buyer says | Mandate |
|---|---|
| "DACH only" | `allowed_regions: ["DACH"]` |
| "EU only" / "no suppliers outside the EU" | `allowed_regions: ["EU"]` |
| "Germany only" | `allowed_regions: ["DE"]` |
| "no China" | `excluded_regions: ["sanctioned", "CN"]` |
| "anything except sanctioned countries" | nothing to add: policy default |
| "ideally from Germany" | `preferred_regions: ["DE"]` (soft) |

The `sanctioned` group is a demo approximation; a real check screens the supplier company itself (Future work). `regions.in_eu()` also decides whether import duty applies.

#### Shortlist

- `candidates[]`: `id`, `name`, `type` (manufacturer / distributor / catalogue), `country` (ISO code; region groups come from it), `contact` (phone, email, url), `product` (name, part no., spec match), `found_by` (the search query that surfaced it), and facts for `unit_price_hint`, `stock_hint`, `lead_time_hint`, `certificates`, `transport_mode`, `duty_rate` (non-EU only, from the category's `import_data`; usually `assumed`)
- `selection`: `called[]` (`candidate_id`, `persona_id`, `reason`), `reserves[]`, `rejected[]` (`candidate_id`, `reason`)

#### CallResult

- `candidate_id`, `persona_id`, `mode` (voice / text), `conversation_id`, `transcript_ref`, `recording_consent`
- `stock_now`, `max_qty_in_time` (units deliverable within `max_lead_time_days`)
- `unit_price_first`, `unit_price_final`, `price_tiers[]` (`min_qty`, `unit_price`, `confirmed: bool`)
- `shipping_cost` (per order), `incoterm`, `transport_mode`, `lead_time_days`, `payment_terms`, `prepayment_required`. No duties: suppliers rarely know them; plans use the candidate's `duty_rate`.
- `concessions_won[]`, `alternatives_offered[]`
- `mandate_status`: `within` | `partial` | `escalate`, for the best offer that needs no commitment beyond this order. `escalation_reason`: required with `escalate`; also set, with any status, when the supplier offered a deal outside the agent's authority (A's framework price). Every call with an `escalation_reason` becomes a `needs_decision` entry.
- `open_questions[]`, `summary`

#### Recommendation

- `plans[]`, ranked. Each plan has `lines[]` (`candidate_id`, `qty`, `unit_price`, `shipping`, `duties`, `price_confirmed`), `landed_total` (Skonto not deducted; it counts under commercial terms), `lead_time_days`, `scores` (per criterion), `total_score`, `split_explanation` (required when there are 2 lines), `deviations[]` (each soft field it misses, with its provenance, so "misses your stated preference" reads differently from "misses an assumption we made"), `assumptions[]`
- `weights_used`: the final weights after priority scaling, so the explanation can say "weighted towards cost because you asked for the lowest price"
- `recommended_plan_index`, `reasoning` (LLM text)
- `needs_decision[]`: plans or offers that break a hard limit, with the reason
- `gaps[]`: missing or uncertain information

## check_offer (code tool, called by the buyer agent during the call)

Input: `unit_price, qty, lead_time_days, shipping_cost, payment_terms, prepayment_required, commitment_required` (the offer depends on a framework contract or volume beyond this order). It keeps per-call state: which levers and which hard-limit fixes were already asked for.
Output: `{decision: "accept" | "counter" | "escalate", partial: bool, reason, suggested_ask}`.

- Landed cost (primer formula): `qty × price + shipping + duties − Skonto` (Skonto only if it is taken).
- `escalate`: a **hard** field is still broken after the agent asked for the fix and the levers are used up — e.g. prepayment while `prepayment_allowed` is false, `unit_price > max_unit_net`, `lead_time_days > max_lead_time_days` for this quantity, or a landed cost per unit above `max_total_incl_shipping / qty`; or at once when `commitment_required` is true (outside the agent's authority).
- The first time a hard field is broken, the result is `counter`, with `suggested_ask` aimed at the break (drop the prepayment, air freight, a lower price). This is what lets D drop its prepayment and switch to air freight in the demo story.
- `counter`: no hard break, but a lever from `levers_in_order` is still unused: `suggested_ask` is that lever. Missed soft requirements are named in `reason` so the agent can ask about them.
- `accept`: no hard break and every useful lever has been pulled; the offer is final.
- `partial: true` when `min_split_qty ≤ qty < mandate.qty`. A partial offer is a split candidate, not an escalation.

On `escalate`, the agent tells the supplier it has to check with its buyer and ends the call politely.

## Selection (after research)

1. **Filter (code):** drop a candidate that breaks a **hard** requirement: wrong spec, a must-have certificate it lacks (an `assumed` one does not count as missing), a region limit (`regions.region_break`), a price hint above `max_unit_net` or `max_total_incl_shipping / qty` (after duty for non-EU), or a `lead_time_hint` above `max_lead_time_days` with a `stock_hint` below `min_split_qty` (it cannot even deliver part in time). Soft requirements never filter.
2. **Score and pick (code):** the same criterion formulas as plans (see Scoring), on hints: landed/unit ≈ price hint plus duty, lead time = `lead_time_hint` (capped at `max_lead_time_days` if stock covers `min_split_qty`), commercial terms count as 6 (unknown). Call the top 3; the next 1–2 are reserves.
3. **Reasons (LLM):** one sentence per called, reserve and rejected candidate. Unverified stock can be a reason *to* call.
4. **Persona:** in the demo, candidate `cand_X` is played by persona `supplier_x`, clearly labelled as a demo stand-in. Which 3 of the 4 get called depends on the request.

## Content-owned rule files

- `data/company_policy.json`: defaults that apply to every request (ISO 9001, no prepayment, minimum net 30, ship-to address, no sanctioned countries), each with `strength`, plus the default `levers_in_order`. Category-specific defaults (CE, RoHS/REACH) live in `data/categories/<id>.json` (see Categories).
- `data/regions.json`: the region groups (see Regions).
- `data/scoring.json`: weights, priority multipliers, soft-miss penalties, split penalty (see Scoring).
- `data/sourcing_rules.json`: five rules, `{id, when, then, reason}`. `when` maps a mandate field or `priorities.<criterion>` to `{gte, gt, lte, lt, is_null}` (`is_null` is true for an empty list too); key `any` takes a list of alternatives. `then` may hold `search_queries`, `inferred_soft` (soft fields only), `levers_in_order`, `conflict` (`{fields, explanation, resolutions: [{label, set}]}`). Rules are written so no two that fire together infer different values for one field; if they did, the first in file order wins. Readable enough for Content to edit in a chat; the `id` ends up as `evidence`, so every inference can be traced back.

All are validated by the models in `app/domain/rule_files.py` and `app/domain/regions.py`.

## Categories (extension point)

Decided 2026-12-07: the demo builds **one category, industrial temperature sensors**, and builds it fully. The design must still let us add categories later (food, automotive parts, …), where research, compliance and import checks differ a lot. Rule: **everything that depends on the category lives in one Content-owned file per category, `data/categories/<id>.json`; code never branches on a category id.** Adding a category means adding a file, not code.

A category profile holds:

- `id` (equals the file name), `name`, `examples`: sample request phrases, `keywords`: product terms. With one profile, intake simply uses it; once there are several, pass 1 picks one (and `Mandate` gets a `category` field). If nothing fits, the bot asks the buyer.
- `defaults`: same shape as the `company_policy.json` defaults (`field`, `value`, `strength`, `note`), merged after company policy. Provenance: origin `default`, evidence `categories/<id>.json: <key>`. Sensors: CE, RoHS/REACH declaration, datasheet. Food (later): HACCP, IFS/BRC, minimum remaining shelf life, lot traceability.
- `research_checks[]` (`{key, description}`): facts research must collect for each candidate. Each one becomes a `Fact` (`verified` only with a source), e.g. datasheet URL and RoHS declaration; for food, certificate number and expiry date, allergen declaration. Not wired in for the demo: research is cached.
- `call_questions[]`: extra questions passed to the buyer agent as a dynamic variable, so `prompts/buyer.md` stays category-neutral.
- `import_data`: `hs_code_hint`, `hs_code_note`, `duty_rate` as a `Fact` in % (always `assumed` unless checked in the EU TARIC database), and `extra_documents_non_eu`: extra documents for non-EU suppliers (food: health certificate, EU-registered importer). The only source of the duty rate: research copies it into each non-EU candidate's `duty_rate`, and plans charge it on the goods value.
- `sourcing_rules[]` (optional): rules in the `sourcing_rules.json` format, applied together with the general rules.

Model and loader: `CategoryProfile`, `load_categories()` and `resolve_default()` (turns a provenance reference into its default) in `app/domain/rule_files.py`; schema in `docs/plan/schemas/category_profile.schema.json`.

`company_policy.json` keeps only company-wide rules (payment, prepayment, ship-to, split, ISO 9001). CE and RoHS/REACH move to the sensors profile.

**Known limit:** for the demo, product requirements are strings in `must_have_certificates` / `nice_to_have_certificates`. A category with measurable requirements (shelf life ≥ 6 months, storage ≤ 18 °C) would add one generic list, `requirements[]` of `{name, value, unit}`, in a hard and a soft version, checked in code. That is the only contract change we foresee, so we do not build it now.

## Plan building (after calls)

- **Input:** call results with `mandate_status` `within` or `partial`. Escalated calls, and every call with an `escalation_reason`, go into `needs_decision[]`.
- **Single plans:** every supplier with `max_qty_in_time ≥ mandate.qty`.
- **At most one split plan** (when `allow_split`): only if the cheapest supplier per unit is `partial`. It takes its `max_qty_in_time`, the cheapest full-capacity supplier takes the rest, and `split_explanation` says who cannot deliver how much in time. It is ranked with the single plans; the split penalty usually keeps it below them unless no single plan exists.
- **Pricing:** use the price at each line's quantity from `price_tiers`. An unconfirmed tier sets `price_confirmed: false`, which adds an assumption ("confirm A's price at 300 units before ordering"). Duties = candidate's `duty_rate` × goods value (non-EU only).
- **Deviations:** each soft field the plan misses, once per field: landed/unit above `target_unit_net`, lead time above `preferred_lead_time_days`, payment terms short of `preferred_payment_terms`, a country outside `preferred_regions`, a type outside `preferred_supplier_types`, a `nice_to_have_certificates` entry not among the candidate's certificates.
- **Hard limits:** every hard field in the mandate. A plan that breaks one goes to `needs_decision[]` and is never recommended.
- **LLM step:** writes `reasoning` for the top 2–3 plans in plain words, including the split explanation.

## Scoring (selection and plans)

One set of formulas in `app/domain/scoring.py`, used on research hints by `select` and on call results by `plan`; `tests/test_content.py` checks the example recommendations against them. Each criterion scores 0–10:

| Criterion | Formula |
|---|---|
| `landed_cost` | `10 × (reference − landed/unit) / (reference − cheapest landed/unit)`; reference = the tighter of `max_unit_net` and `max_total_incl_shipping / qty`, else the dearest option |
| `delivery_certainty` | `10 − 5 × lead_time / max_lead_time_days` (30 days if none); a partial line counts as arriving at the limit |
| `technical_fit` | `10 ×` share of must-have certificates that are `verified` |
| `supplier_reliability` | `10 ×` share of the candidate's research facts that are `verified` |
| `commercial_terms` | 10 if the preferred payment terms are met, else 6 |

A split mixes its lines: totals add up, the slower lead time counts, the rest is weighted by quantity. The base weights are the primer's (35 / 25 / 15 / 15 / 10) in `scoring.json`; each is multiplied by its priority factor (`priority_multipliers`, 0 → 0.5, 1 → 1, 2 → 1.5, 3 → 2) and renormalised into `weights_used` (`ScoringConfig.plan_weights()`). `total_score` = weighted sum − `soft_miss_penalty` per deviation by its origin (stated 0.3 > default 0.2 > inferred 0.1) − `split_penalty` (0.5) for a split.

## Voice

- Five ElevenLabs Agents: one buyer and personas A–D. Agent IDs are in `.env`.
- The prompt files in `prompts/` are the source of truth. They are loaded at session start through `conversation_config_override` (enable prompt overrides in each agent's security settings), so the ElevenLabs dashboard never holds the only copy.
- Mandate values and supplier context are passed as `dynamic_variables`.
- **Bridge:** two `Conversation` sessions from the ElevenLabs Python SDK, each with a custom audio interface (16 kHz PCM). Each session's output audio feeds the other's input and is also sent to the speakers. The transcript is collected from the SDK callbacks, or fetched by `conversation_id` after the call.
- `check_offer` is registered as a client tool on the buyer session.
- **Text-mode fallback:** a buyer pydantic-ai agent and a supplier pydantic-ai agent take turns, using the same prompt files, with `check_offer` as a normal tool. It produces the same transcript format, so `extract` cannot tell the two modes apart.

## Config (`data/config.json`)

- `voice_mode`: `"voice"` | `"text"`
- `demo_mode`: use the cached shortlist and call results where present (Run 2 of the demo story runs its calls from cache). Cached calls live in `data/cache/calls/<run>_<letter>/` (transcript, call result, event log); calls without a cache run live.
- `confirm_before_calls`: default `false`, meaning report the call list and carry on; `/stop` aborts the run
- `live_calls`: personas called live even when a cached call exists (demo: `["supplier_d"]`)

## Live dashboard (`app/ui/`)

A stdlib HTTP server (`uv run python -m app.ui --open`, port 8765) and one page in the skill-ui design system. It only tails the newest `runs/<id>/events.jsonl` and the per-call logs in `runs/<id>/calls/<persona>/`; graph nodes write `source: "graph", kind: "node"` progress events there, so the page needs no other link to the pipeline.

## Future work (pitch only, not built)

The pitch closes with these. Each one fits the current design.

- **More categories:** a new `data/categories/<id>.json` file per category (see Categories). Food shows why it matters: HACCP, IFS/BRC, shelf life, traceability and import health certificates make research much stricter than for sensors.
- **Handover to a human:** if the supplier does not want to talk to an AI, the agent offers: "Would you like me to put you through to my colleague right now?" On yes, it calls the buyer and first plays a short spoken briefing (supplier, item, quantity, what has been learned so far, the mandate limits), then connects the two (a warm transfer). On no, a human calls back later, with the same briefing sent by Telegram. The briefing is built from the partial transcript and the mandate. Today the buyer agent only skips recording when asked to (§201 StGB); it does not hand over.
- **Duties from the real tariff:** look up the HS code and duty rate in TARIC, so that `duty_rate` becomes `verified`.
- **Written confirmation:** read the quote and datasheet the supplier emails after the call, so assumed facts become verified.
- **Real sanctions screening:** check each supplier company against the EU consolidated sanctions list, instead of the demo's country group.
- **Real phone calls** (Twilio/SIP) instead of our persona agents, and calls in German.
- **Supplier history:** reliability scores from past deliveries instead of research hints.
- **ERP hand-off:** after approval, create the PO in the ERP instead of a Markdown draft.

## Stretch goals (only after the main flow works end to end)

Voice input to the Telegram bot · a page-fetch tool for research (httpx + readability, or Jina/Firecrawl) · browser automation · a second round of calls to confirm split prices · one supplier call in German · one real phone call via Twilio.
