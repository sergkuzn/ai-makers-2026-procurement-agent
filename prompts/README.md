# Prompts (owned by Content)

The code loads these files at runtime; the ElevenLabs dashboard never holds the only copy. Expected files (see `docs/plan/tasks.md` for what each must contain):

- `buyer.md` (C4): the buyer agent's system prompt.
- `personas/supplier_a.md` … `personas/supplier_d.md` (C5): one per supplier in the demo story.
- `extract.md`, `recommendation.md` (C7): extraction and recommendation-text instructions.
- `po_template.md` (C8): the draft purchase order.
- `telegram_messages.md` (C9): the bot's message texts.

Placeholders are `{{name}}` (ElevenLabs dynamic-variable syntax, also Mustache). `buyer.md` may use any `Mandate` field plus `company_name`, `supplier_name`, `supplier_country`, `supplier_region`; `tests/test_content.py` checks this. Lists in `telegram_messages.md` use Mustache sections: `{{#must_items}}• {{label}}{{/must_items}}`. Persona files have no placeholders.
