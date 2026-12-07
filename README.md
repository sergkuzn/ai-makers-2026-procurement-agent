# Procurement negotiation agent

**Supply Chain Challenge 1** of the mAIkers hackathon, 2026-12-07.

> **Send one message. Get negotiated quotes back.**
> You tell the agent what you need, in plain words, in Telegram. It finds suppliers, phones them, haggles within your limits and comes back with a ranked recommendation. You tap Approve, and only then does it draft the purchase order.

## One message, start to finish

You send this to the Telegram bot (the challenge's example request, plus "as cheap as possible"):

> Purchase 500 industrial temperature sensors (Pt100, class A, G1/2, 100 mm, 4–20 mA, M12, IP67). We need delivery within two weeks. Target price is €40 per unit, with a maximum budget of €22,500 including shipping. As cheap as possible.

Then you go back to work. Everything below runs on its own:

1. **It reads the request** and asks only what it must, for example: *"The cheapest suppliers ship by sea, which breaks your 14-day limit. Allow air freight?"*
2. **It researches suppliers** and picks three to call, saying why the others were dropped.
3. **It calls them by voice** and negotiates. It refuses a prepayment that company policy forbids, and when one supplier offers a better price tied to a yearly contract, it answers *"I need to check with my buyer."*
4. **A few minutes later, your phone buzzes** with three ranked plans. The winner costs €17,637.50 landed, about €5,000 under budget, plus what still needs checking and the one offer that needs your decision.
5. **You tap Approve.** Only then does it draft the purchase order.

Ask again with *"urgent, DACH suppliers only"*, and a different supplier wins. Both runs: [docs/demo-story.md](docs/demo-story.md).

All suppliers in the demo are our own fictional AI voice agents, each with its own prices and stock. Built for **Supply Chain Challenge 1** of the mAIkers hackathon, 2026-12-07.

## What it solves

- **Saves the buyer hours of phone calls.** It asks every supplier the same questions and brings back comparable answers.
- **Negotiates, but never oversteps.** Code checks every offer against your limits during the call; anything outside them comes back to you.
- **Compares what offers really cost:** landed cost, delivery certainty and terms, not unit price alone.
- **Shows facts and guesses apart.** Each fact is marked verified (with a source) or assumed.
- **Leaves the decision to you.** The ranking is computed in code, and nothing is ordered without your approval.

## A prototype, not yet a product

This is a hackathon prototype. Every supplier in the demo is one of our own AI personas, the research is a prepared shortlist, and most calls are replays of earlier runs, all labelled as such ([details](docs/technical.md#what-is-real-what-is-replayed)). A real product would be much more complex. Where we would take it next:

**Research and decision**

- Deeper supplier research: real company data, contacts, capacity and reviews, beyond a web search.
- Legal checks built in: company-level sanctions screening, required certifications and import rules per industry (critical for food and pharma: HACCP, GMP, shelf life, health certificates).
- Supplier risk assessment: financial health, country and logistics risk, single-source dependency.
- Better price estimates: market benchmarks, raw-material indices, real duty rates from the customs tariff (TARIC) and the company's own past prices.
- An internal knowledge base: past orders, supplier history and delivery reliability feed into research and scoring.

**Calls**

- Real phone calls (Twilio/SIP), in several languages.
- Calls that learn from each other: what one supplier offered informs the next call in the same round.
- Handover to a human buyer when a supplier will not talk to an AI: the agent first briefs the buyer on what it has learned so far and the limits that apply, so they can take over the negotiation prepared.
- Written confirmation: what a supplier says on the phone is only a claim. After the call, the agent reads the written quote and datasheet the supplier emails and checks them against what was said, so prices and certificates become verified facts.

**After approval**

- Today approval produces a draft purchase order as a document. Next: create the order directly in the company's purchasing system (ERP, e.g. SAP), ready to send.
- More product categories than industrial sensors.

## Run it

**New here? Follow [SETUP.md](SETUP.md)**: step by step from a fresh laptop to the full demo, or an offline replay with no keys at all.

```bash
cp env.example .env        # add API keys
uv sync
uv run pytest                                          # no keys needed
uv run run.py --mandate data/mandate.json --yes        # whole pipeline in the terminal (Run 1)
uv run python -m app.bot                               # Telegram bot: send a request, confirm, approve
uv run python -m app.ui --open                         # live dashboard on :8765
```

## More

- [docs/technical.md](docs/technical.md): how the pipeline works, rules the code enforces, live vs replayed, stack, switches, repo layout
- [docs/plan/architecture.md](docs/plan/architecture.md): the full design
- [GLOSSARY.md](GLOSSARY.md): terms
- [CLAUDE.md](CLAUDE.md): team notes, status and decisions
