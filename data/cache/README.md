# Demo cache: what is replayed, and where it came from

With `demo_mode` on (`data/config.json`), the pipeline replays these files instead of searching the web or calling a supplier. Every replay is labelled on every screen: the terminal, the Telegram bot and the dashboard say `replayed from data/cache/…` for research and `replayed` for each call, and `live voice` / `live text` for what really ran. A shortlist carries the file it came from in `replayed_from`.

| File | What it is | How it was made |
|---|---|---|
| `shortlist_run1.json`, `shortlist_run2.json` | Research result for the two demo requests | **Hand-written, fictional.** Six made-up suppliers; their `verified` facts point to `*.example.de/.at/.pl` pages, which do not exist. They stand in for a real search so the demo can show verified vs. assumed facts. |
| `shortlist.json` | Fallback research result for any other request in demo mode | **Real output** of the last live web search (`uv run python -m app.stages.research data/mandate.json`): real company names, almost no facts. |
| `calls/<run>_<letter>/` | One supplier call: `transcript.json`, `call_result.json`, `events.jsonl` | **Recorded from real runs** in text mode: our buyer LLM negotiating with our fictional persona LLM (`prompts/personas/`), then our real extraction (`app.stages.extract --cache`). Nothing in them is typed by hand. |

Which run's cache is used is decided by `app.calls.replay.pick_fixtures`: a mandate with the same region limit and deadline as `data/mandate.json` (Run 1) or `data/mandate_run2.json` (Run 2) replays that run; any other mandate runs its calls live. Personas in `live_calls` are always called live, even when a recording exists.

Not the same as `data/examples/`: those are hand-written test fixtures, loaded only by the tests (`tests/stubs.py`), never by the app.
