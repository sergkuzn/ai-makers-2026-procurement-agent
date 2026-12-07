"""Where things live in the repo: every module takes its folders from here."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"  # Content's rule files, demo mandates, examples
CACHE_DIR = DATA_DIR / "cache"  # demo replay: shortlists and calls
CALL_CACHE = CACHE_DIR / "calls"
PROMPTS_DIR = ROOT / "prompts"  # Content's agent prompts and personas
RUNS_DIR = ROOT / "runs"  # one folder per run: events.jsonl, calls, recommendation, POs


def repo_path(path: Path) -> str:
    """The path as written into refs: relative to the repo root when inside it."""
    path = path.resolve()
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
