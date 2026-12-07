# ElevenLabs agent settings

One file per agent: `buyer.json` and `supplier_a.json` to `supplier_d.json`. Each file holds the agent's ElevenLabs settings, so the agents can be recreated on any account without clicking through the dashboard:

```bash
uv run python -m app.calls.agents create          # Buyer + Supplier D
uv run python -m app.calls.agents create --all    # all five
```

The command prints the `ELEVENLABS_AGENT_*` lines for `.env` (see SETUP.md, step 3.2).

What is in a file:

- `name`: the agent's name in the dashboard.
- `env`: the `.env` variable that holds the agent's ID.
- `conversation_config`: LLM, voice, audio formats (must stay `pcm_16000`), language, call limit, reasoning summaries, the built-in `end_call` tool.
- `platform_settings`: authentication on, and the overrides that let the app send the prompt and first message.
- `tools`: client tools to create and link to the agent. Only the buyer has one: `check_offer`, whose parameters must match `Offer` in `app/domain/offers.py`.

What is not in a file: the prompts. The app sends `prompts/buyer.md` and `prompts/personas/*.md` at the start of every call, so the prompt stored on the agent is only a placeholder.

`uv run python -m app.calls.agents export` rewrites these files from the agents set up in `.env`. `tests/test_agent_files.py` checks the settings the voice bridge needs.
