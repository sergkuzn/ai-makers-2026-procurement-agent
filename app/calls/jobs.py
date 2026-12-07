"""The calls and extract stages: one call per selected supplier, then its CallResult.

In demo mode a call cached in `data/cache/calls/<fixtures>_<letter>/` is replayed instead of made
(architecture.md → Config; the cache itself is app.calls.replay): its transcript, and its
CallResult when one was cached with it. Every other call runs live and writes
`runs/<id>/calls/<persona_id>/`: events.jsonl, transcript.json, call_result.json.

The graph takes both stages from `app.pipeline.stages.Stages`, so tests can swap in stand-ins.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.calls.negotiation import negotiate
from app.calls.replay import cache_dir
from app.contracts import CallMode, CallResult, Candidate, Mandate
from app.infra.events import EventLog, append_event
from app.paths import repo_path
from app.stages.extract import extract
from app.state import Transcript

if TYPE_CHECKING:
    from pathlib import Path

    from app.config import AppConfig


@dataclass(frozen=True)
class CallJob:
    """Everything one call and its extraction need."""

    mandate: Mandate
    candidate: Candidate
    persona_id: str
    fixtures: str  # demo run whose cached calls may be replayed: "run1" | "run2"
    run_dir: Path

    @property
    def cache_dir(self) -> Path:
        return cache_dir(self.fixtures, self.persona_id)

    @property
    def out_dir(self) -> Path:
        return self.run_dir / "calls" / self.persona_id


def place_call(job: CallJob, config: AppConfig) -> Transcript:
    """Replay the cached call in demo mode, else call the supplier."""
    cached = job.cache_dir / "transcript.json"
    live = job.persona_id in config.live_calls
    if config.demo_mode and not live and cached.exists():
        replay = Transcript.model_validate_json(cached.read_bytes())
        if (replay.candidate_id, replay.persona_id) != (job.candidate.id, job.persona_id):
            raise ValueError(f"{cached} is not a call to {job.persona_id}")
        _replay_events(job, replay)
        return replay.model_copy(update={"ref": repo_path(cached)})

    with EventLog(job.out_dir / "events.jsonl") as log:
        transcript: Transcript | None = None
        if CallMode(config.voice_mode) is CallMode.VOICE:
            try:
                from app.calls.voice import voice_call  # noqa: PLC0415 - audio deps, voice only

                transcript = voice_call(
                    job.mandate, job.candidate, job.persona_id, job.out_dir, log
                )
            except Exception as e:  # noqa: BLE001 - any voice failure falls back to text
                log.emit("bridge", "warning", text=f"voice call failed ({e}): text mode")
        if transcript is None or not transcript.turns:
            log.emit("bridge", "session", text=f"buyer → {job.candidate.name} ({job.persona_id})")
            transcript = negotiate(job.mandate, job.candidate, job.persona_id, log)
    path = job.out_dir / "transcript.json"
    transcript = transcript.model_copy(update={"ref": repo_path(path)})
    path.write_text(transcript.model_dump_json(indent=2) + "\n")
    return transcript


def _replay_events(job: CallJob, replay: Transcript) -> None:
    """Copy a cached call's events into this run, so the live UI (app.ui) can show it too."""
    out = job.out_dir / "events.jsonl"
    append_event(
        out,
        "bridge",
        "session",
        replay=True,
        persona_id=job.persona_id,
        text=f"buyer → {job.candidate.name} ({job.persona_id}), replayed from cache",
    )
    source = job.cache_dir / "events.jsonl"
    if source.exists():
        with out.open("a", encoding="utf-8") as f:
            f.write(source.read_text(encoding="utf-8"))
    else:  # no event log cached: the turns are enough for the UI
        for turn in replay.turns:
            append_event(out, turn.speaker, "said", text=turn.text)


def extract_call(transcript: Transcript, job: CallJob, config: AppConfig) -> CallResult:
    """The cached CallResult of a replayed call in demo mode, else extract it now."""
    cached = job.cache_dir / "call_result.json"
    replayed = transcript.ref == repo_path(job.cache_dir / "transcript.json")
    if config.demo_mode and replayed and cached.exists():
        return CallResult.model_validate_json(cached.read_bytes())

    with EventLog(job.out_dir / "events.jsonl") as log:
        result = extract(transcript, job.mandate, job.candidate, log=log)
    (job.out_dir / "call_result.json").write_text(result.model_dump_json(indent=2) + "\n")
    return result
