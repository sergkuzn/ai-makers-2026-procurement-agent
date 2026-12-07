"""Research (D9): the mandate's searches → a Shortlist of candidates, every fact labelled.

Demo mode loads the cached shortlist (`data/cache/shortlist_<fixtures>.json`, else
`data/cache/shortlist.json`); live mode runs an LLM with OpenAI's web search and writes the
result to the cache. Either way code then copies the category's assumed duty rate into every
non-EU candidate (architecture.md → Categories: the only source of duty rates).

    uv run python -m app.stages.research data/mandate.json   # live search, writes the cache
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import TYPE_CHECKING

from dotenv import load_dotenv
from pydantic_ai import Agent, ModelRetry, WebSearchTool
from pydantic_ai.capabilities import NativeTool

from app.config import llm_model
from app.contracts import Mandate, Shortlist
from app.domain.regions import in_eu
from app.domain.rule_files import only_category
from app.infra.observability import setup_logfire, span
from app.paths import CACHE_DIR, repo_path

if TYPE_CHECKING:
    from app.config import AppConfig

INSTRUCTIONS = """\
You research suppliers for an industrial purchase. Search the web with the given queries and
the item spec, and return 4–8 real candidate suppliers (manufacturers, distributors,
catalogue shops) inside the region limits. Every fact is `verified` only if a page you opened
states it, with that page's URL as `source`; anything else is `assumed` with source null.
Ids are cand_A, cand_B, ... in order of relevance. `found_by` is the query that found it.
Never invent a URL. Leave `selection`, `duty_rate` and `replayed_from` null.
"""


def cached(fixtures: str) -> Shortlist | None:
    """The demo run's hand-written shortlist, else the last live search; marked `replayed_from`."""
    for path in (CACHE_DIR / f"shortlist_{fixtures}.json", CACHE_DIR / "shortlist.json"):
        if path.exists():
            shortlist = Shortlist.model_validate_json(path.read_bytes())
            return shortlist.model_copy(update={"replayed_from": repo_path(path)})
    return None


def add_duty_rates(shortlist: Shortlist) -> Shortlist:
    """Every non-EU candidate gets the category's duty rate (assumed); EU ones none."""
    category = only_category()
    if category is None:
        return shortlist
    rate = category.import_data.duty_rate
    candidates = [
        c.model_copy(update={"duty_rate": None if in_eu(c.country) else c.duty_rate or rate})
        for c in shortlist.candidates
    ]
    return shortlist.model_copy(update={"candidates": candidates})


def build_researcher(model: str) -> Agent[None, Shortlist]:
    # OpenAI's web search needs the Responses API.
    model = model.replace("openai:", "openai-responses:", 1)
    agent = Agent(
        model,
        name="research",
        output_type=Shortlist,
        instructions=INSTRUCTIONS,
        capabilities=[NativeTool(WebSearchTool())],
        retries=2,
    )

    @agent.output_validator
    def _sources(output: Shortlist) -> Shortlist:
        # Fact already rejects verified-without-source; also refuse non-URL sources.
        for c in output.candidates:
            facts = [c.unit_price_hint, c.stock_hint, c.lead_time_hint, *c.certificates]
            for f in facts:
                if f and f.source and not f.source.startswith("http"):
                    raise ModelRetry(f"{c.id}: source {f.source!r} is not a URL")
        return output

    return agent


def search(mandate: Mandate, model: str | None = None) -> Shortlist:
    prompt = (
        f"Item: {mandate.qty} × {mandate.item_spec}\n"
        f"Ship to: {mandate.ship_to}\n"
        f"Only these regions: {mandate.allowed_regions or 'any'}; "
        f"never: {mandate.excluded_regions}\n"
        f"Search queries: {mandate.search_queries}"
    )
    with span("research"):
        return build_researcher(model or llm_model()).run_sync(prompt).output


def research(mandate: Mandate, fixtures: str, config: AppConfig) -> Shortlist:
    shortlist = cached(fixtures) if config.demo_mode else None
    if shortlist is None:
        shortlist = search(mandate).model_copy(update={"replayed_from": None})
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        (CACHE_DIR / "shortlist.json").write_text(shortlist.model_dump_json(indent=2) + "\n")
    return add_duty_rates(shortlist.model_copy(update={"selection": None}))


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("mandate", type=Path)
    args = parser.parse_args()
    load_dotenv()
    setup_logfire()
    mandate = Mandate.model_validate_json(args.mandate.read_bytes())
    shortlist = add_duty_rates(search(mandate))
    (CACHE_DIR / "shortlist.json").write_text(shortlist.model_dump_json(indent=2) + "\n")
    print(shortlist.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
