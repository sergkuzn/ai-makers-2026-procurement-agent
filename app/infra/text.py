"""Reading numbers out of free text: extract grounds a call's figures in what was said, plan
checks the LLM's explanation only quotes amounts code computed."""

from __future__ import annotations

import re

_NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def numbers(text: str) -> set[float]:
    """Every number in the text: "€22,500" → 22500, "32.50" → 32.5."""
    return {float(m[0].replace(",", "")) for m in _NUMBER.finditer(text)}
