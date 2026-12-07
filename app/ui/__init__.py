"""Live dashboard: the workflow graph as the agent moves through it, and the supplier calls as
text while they happen. Reads only `runs/<id>/**/events.jsonl`, so it runs beside the pipeline
(run.py or the bot) in its own process: `uv run python -m app.ui`."""
