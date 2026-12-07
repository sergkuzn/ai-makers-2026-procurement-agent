"""Voice bridge (D4 spike, reused by D11): two ElevenLabs agents talk to each other locally.

    buyer session    ──speech──►  pacer  ──►  supplier session (as its "microphone")
    supplier session ──speech──►  pacer  ──►  buyer session
                                    └──────►  speakers + call.wav (both voices mixed)

ElevenLabs streams an agent's speech faster than real time, but turn-taking needs to hear the
silence after it, so the pacer feeds each side one continuous 16 kHz stream (speech, else silence)
at real-time speed. Both agents' audio formats must be PCM 16000 Hz (agent → Advanced settings).

Everything the agents say, hear, interrupt and call goes to `runs/<id>/events.jsonl`
(app.infra.events).
After the call the full ElevenLabs conversation records (tool calls, latency, and per-turn
reasoning summaries if enabled on the agent) are saved next to it.

    uv run python -m app.calls.voice --supplier d            # live call, buyer vs persona D
    uv run python -m app.calls.voice --supplier a --mute     # no speakers, still writes call.wav
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import threading
import time
import wave
from array import array
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs
from elevenlabs.conversational_ai.conversation import (
    AudioInterface,
    ClientTools,
    Conversation,
    ConversationInitiationData,
    DisconnectionDetails,
)

from app.contracts import CallMode, Candidate, Mandate, Shortlist
from app.domain.offers import Offer, OfferChecker
from app.domain.rule_files import load_company_policy
from app.infra.events import EventLog
from app.infra.observability import setup_logfire
from app.infra.prompts import (
    buyer_prompt,
    buyer_variables,
    opening_line,
    persona_prompt,
    supplier_context,
)
from app.paths import DATA_DIR, ROOT, RUNS_DIR
from app.state import Transcript, Turn

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

SAMPLE_RATE = 16_000
TICK_S = 0.1
CHUNK_BYTES = int(SAMPLE_RATE * TICK_S) * 2  # 16-bit mono
SILENCE = bytes(CHUNK_BYTES)
EXPECTED_FORMAT = "pcm_16000"

type ToolFn = Callable[[dict[str, Any]], Any]

# --- Audio ---------------------------------------------------------------------------------------


class Endpoint(AudioInterface):
    """One agent's side of the bridge: buffers what it says, hands it what the other side says."""

    def __init__(self) -> None:
        self._buf = bytearray()
        self._lock = threading.Lock()
        self._input: Callable[[bytes], None] | None = None

    # AudioInterface, called by the SDK
    def start(self, input_callback: Callable[[bytes], None]) -> None:
        self._input = input_callback

    def stop(self) -> None:
        self._input = None

    def output(self, audio: bytes) -> None:
        with self._lock:
            self._buf += audio

    def interrupt(self) -> None:  # the other side talked over this agent: drop unplayed speech
        with self._lock:
            self._buf.clear()

    # used by the pacer
    def take(self) -> bytes | None:
        with self._lock:
            if not self._buf:
                return None
            chunk = bytes(self._buf[:CHUNK_BYTES])
            del self._buf[:CHUNK_BYTES]
        return chunk.ljust(CHUNK_BYTES, b"\0")

    def hear(self, chunk: bytes) -> None:
        if (callback := self._input) is not None:
            callback(chunk)

    @property
    def pending(self) -> int:
        with self._lock:
            return len(self._buf)


class Speaker:
    """Plays raw 16 kHz PCM: sounddevice if it loads, else `aplay` (Linux) or `ffplay`."""

    def __init__(self, enabled: bool, log: EventLog) -> None:
        self._stream: Any = None
        self._proc: subprocess.Popen[bytes] | None = None
        self.backend = "off"
        if not enabled:
            return
        try:
            import sounddevice  # type: ignore[import-untyped]  # needs PortAudio on Linux

            self._stream = sounddevice.RawOutputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="int16"
            )
            self._stream.start()
            self.backend = "sounddevice"
            return
        except (ImportError, OSError):
            pass
        players = {
            "aplay": [
                "aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(SAMPLE_RATE), "-c", "1",
            ],
            "ffplay": [
                "ffplay", "-nodisp", "-loglevel", "quiet", "-f", "s16le",
                "-ar", str(SAMPLE_RATE), "-ch_layout", "mono", "-",
            ],
        }  # fmt: skip
        for name, cmd in players.items():
            if shutil.which(name):
                self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)  # noqa: S603
                self.backend = name
                return
        log.emit("bridge", "warning", text="no audio output found; the call is only in call.wav")

    def write(self, chunk: bytes) -> None:
        if self._stream is not None:
            self._stream.write(chunk)
        elif self._proc is not None and self._proc.stdin is not None:
            self._proc.stdin.write(chunk)
            self._proc.stdin.flush()

    def close(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
        if self._proc is not None and self._proc.stdin is not None:
            self._proc.stdin.close()
            self._proc.wait(timeout=5)


def mix(a: bytes | None, b: bytes | None) -> bytes:
    if a is None:
        return b or SILENCE
    if b is None:
        return a
    pairs = zip(array("h", a), array("h", b), strict=True)
    return array("h", (max(-32768, min(32767, p + q)) for p, q in pairs)).tobytes()


class Pacer(threading.Thread):
    """Every tick, moves one chunk each way at real-time speed and plays the mix."""

    def __init__(
        self, buyer: Endpoint, supplier: Endpoint, speaker: Speaker, wav_path: Path
    ) -> None:
        super().__init__(name="voice-pacer", daemon=True)
        self.buyer, self.supplier, self.speaker = buyer, supplier, speaker
        self._wav = wave.open(str(wav_path), "wb")  # noqa: SIM115  (closed in run)
        self._wav.setnchannels(1)
        self._wav.setsampwidth(2)
        self._wav.setframerate(SAMPLE_RATE)
        self._stop_event = threading.Event()
        self.last_voice = time.monotonic()

    def run(self) -> None:
        next_tick = time.monotonic()
        try:
            while not self._stop_event.is_set():
                b, s = self.buyer.take(), self.supplier.take()
                self.supplier.hear(b or SILENCE)
                self.buyer.hear(s or SILENCE)
                out = mix(b, s)
                self.speaker.write(out)
                self._wav.writeframes(out)
                if b or s:
                    self.last_voice = time.monotonic()
                next_tick += TICK_S
                time.sleep(max(0.0, next_tick - time.monotonic()))
        finally:
            self._wav.close()

    def stop(self) -> None:
        self._stop_event.set()
        self.join(timeout=2)


# --- Sessions ------------------------------------------------------------------------------------

_NOISY = {"audio", "ping", "vad_score", "agent_chat_response_part"}
_NOISY |= {"internal_tentative_agent_response"}
_TEXT = {"agent_response", "agent_response_correction", "user_transcript"}  # logged via callbacks


@dataclass
class CallState:
    """Shared by both sessions of one call; their callbacks run on separate threads."""

    log: EventLog
    turns: list[Turn] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)
    done: threading.Event = field(default_factory=threading.Event)  # either side hung up


class LoggedConversation(Conversation):
    """SDK conversation that logs every server event and keeps this side's turns."""

    def __init__(
        self,
        client: ElevenLabs,
        agent_id: str,
        *,
        role: str,
        call: CallState,
        config: ConversationInitiationData,
        tools: Mapping[str, ToolFn],
        audio: Endpoint,
    ) -> None:
        self.role, self.call, self.log = role, call, call.log
        log = call.log
        self.ready = threading.Event()
        self.audio_format: str | None = None
        super().__init__(
            client,
            agent_id,
            requires_auth=True,
            audio_interface=audio,
            config=config,
            client_tools=_client_tools(tools, role, log),
            callback_agent_response=self._on_said,
            callback_agent_response_correction=self._on_corrected,
            callback_user_transcript=lambda text: log.emit(role, "heard", text=text),
            callback_disconnect=self._on_disconnect,
            callback_unhandled_client_tool_call=lambda call: log.emit(
                role,
                "warning",
                text=f"unregistered client tool {call.get('tool_name')}",
                call=call,
            ),
        )

    def _handle_message(self, message: dict[str, Any], ws: Any) -> None:  # noqa: ANN401
        kind = message.get("type", "?")
        if kind == "conversation_initiation_metadata":
            meta = message["conversation_initiation_metadata_event"]
            self.audio_format = meta.get("agent_output_audio_format")
            self.log.emit(
                self.role,
                "session",
                text=f"connected {meta.get('conversation_id')} "
                f"(out {self.audio_format}, in {meta.get('user_input_audio_format')})",
                **meta,
            )
            for key in ("agent_output_audio_format", "user_input_audio_format"):
                if meta.get(key) not in (None, EXPECTED_FORMAT):
                    self.log.emit(
                        self.role,
                        "warning",
                        text=f"{key} is {meta[key]}, set it to {EXPECTED_FORMAT}",
                    )
        elif kind == "interruption":
            self.log.emit(self.role, "interrupted", text="was talked over, stops speaking")
        elif kind == "client_tool_call":
            call = message.get("client_tool_call", {})
            self.log.emit(
                self.role,
                "tool_call",
                text=f"{call.get('tool_name')}({json.dumps(call.get('parameters', {}))})",
                **call,
            )
        elif kind == "agent_tool_response":  # server-side and system tools, e.g. end_call
            event = message.get("agent_tool_response", {})
            self.log.emit(
                self.role, "tool_result", text=f"{event.get('tool_name')} (server)", **event
            )
        elif kind not in _TEXT | _NOISY:
            self.log.emit(self.role, kind, raw=message)  # file only: unknown events, errors
        super()._handle_message(message, ws)  # type: ignore[no-untyped-call]
        if kind == "conversation_initiation_metadata":
            self.ready.set()

    def _on_said(self, text: str) -> None:
        self.log.emit(self.role, "said", text=text)
        with self.call.lock:
            self.call.turns.append(Turn(speaker=self.role, text=_clean(text)))

    def _on_corrected(self, original: str, corrected: str) -> None:
        # The agent was interrupted: keep only what was actually spoken.
        self.log.emit(self.role, "corrected", text=corrected, original=original)
        turns = self.call.turns
        with self.call.lock:
            for i in range(len(turns) - 1, -1, -1):
                if turns[i].speaker == self.role and turns[i].text == _clean(original):
                    turns[i] = Turn(speaker=turns[i].speaker, text=_clean(corrected))
                    break

    def _on_disconnect(self, details: DisconnectionDetails) -> None:
        self.log.emit(
            self.role,
            "session",
            text=f"ended ({details.reason})",
            reason=details.reason,
            close_code=getattr(details, "close_code", None),
            message=getattr(details, "message", None),
        )
        self.call.done.set()


def _clean(text: str) -> str:
    """Drop the TTS expression tags (e.g. "[happy]") from the transcript text."""
    return re.sub(r"\s*\[[a-z ]+\]\s*", " ", text).strip()


def _client_tools(tools: Mapping[str, ToolFn], role: str, log: EventLog) -> ClientTools:
    client_tools = ClientTools()
    for name, fn in tools.items():

        def handler(params: dict[str, Any], name: str = name, fn: ToolFn = fn) -> str:
            args = {k: v for k, v in params.items() if k != "tool_call_id"}
            result = fn(args)
            text = result if isinstance(result, str) else json.dumps(result, default=str)
            log.emit(role, "tool_result", text=f"{name} → {text}", tool=name, args=args)
            return text

        client_tools.register(name, handler)
    return client_tools


def run_call(
    *,
    client: ElevenLabs,
    log: EventLog,
    run_dir: Path,
    buyer_agent_id: str,
    supplier_agent_id: str,
    buyer_config: ConversationInitiationData,
    supplier_config: ConversationInitiationData,
    buyer_tools: Mapping[str, ToolFn],
    speakers: bool = True,
    max_seconds: float = 300,
    idle_seconds: float = 25,
) -> tuple[list[Turn], dict[str, str | None]]:
    """One bridged call. Returns the turns and each side's ElevenLabs conversation id."""
    call = CallState(log)
    done = call.done
    buyer_audio, supplier_audio = Endpoint(), Endpoint()
    supplier = LoggedConversation(
        client,
        supplier_agent_id,
        role="supplier",
        config=supplier_config,
        tools={},
        audio=supplier_audio,
        call=call,
    )
    buyer = LoggedConversation(
        client,
        buyer_agent_id,
        role="buyer",
        config=buyer_config,
        tools=buyer_tools,
        audio=buyer_audio,
        call=call,
    )
    speaker = Speaker(speakers, log)
    pacer = Pacer(buyer_audio, supplier_audio, speaker, run_dir / "call.wav")
    log.emit("bridge", "session", text=f"audio out: {speaker.backend}")
    pacer.start()
    try:
        # The supplier "picks up" first so it hears the buyer's opening line.
        for conv in (supplier, buyer):
            conv.start_session()  # type: ignore[no-untyped-call]
            if not conv.ready.wait(timeout=20) and not done.is_set():
                raise TimeoutError(f"{conv.role} session did not connect")
            if done.is_set():
                raise RuntimeError(f"{conv.role} session closed at start, see events.jsonl")
        start = time.monotonic()
        while not done.wait(timeout=0.5):
            now = time.monotonic()
            if now - start > max_seconds:
                log.emit("bridge", "warning", text=f"max call length {max_seconds:.0f}s reached")
                break
            if now - pacer.last_voice > idle_seconds:
                log.emit("bridge", "warning", text=f"{idle_seconds:.0f}s of silence, hanging up")
                break
    except KeyboardInterrupt:
        log.emit("bridge", "warning", text="stopped with Ctrl+C")
    finally:
        # Let the last words play out (one side may have hung up mid-sentence), then hang up.
        deadline = time.monotonic() + 10
        while (buyer_audio.pending or supplier_audio.pending) and time.monotonic() < deadline:
            time.sleep(0.2)
        for conv in (buyer, supplier):
            conv.end_session()  # type: ignore[no-untyped-call]
        ids = {
            conv.role: conv.wait_for_session_end() if conv._started else None
            for conv in (buyer, supplier)
        }
        pacer.stop()
        speaker.close()
    return call.turns, ids


# --- Post-call records ---------------------------------------------------------------------------


def save_conversation(
    client: ElevenLabs,
    role: str,
    conversation_id: str,
    run_dir: Path,
    log: EventLog,
    timeout: float = 60,
) -> None:
    """Fetch the server-side record: tool calls, LLM usage, and reasoning summaries if enabled."""
    deadline = time.monotonic() + timeout
    try:
        while True:
            conv = client.conversational_ai.conversations.get(conversation_id)
            if conv.status in ("done", "failed") or time.monotonic() > deadline:
                break
            time.sleep(3)
    except Exception as exc:  # noqa: BLE001  (a missing record must not lose the call)
        log.emit(
            role,
            "warning",
            text=f"could not fetch conversation {conversation_id}: {exc} "
            "(if 401/403: widen the ElevenLabs key scope)",
        )
        return
    (run_dir / f"conversation_{role}.json").write_text(conv.model_dump_json(indent=2))
    for turn in conv.transcript:
        for item in turn.reasoning or []:
            if item.summary:
                log.emit(role, "reasoning", text=item.summary, said=turn.message)
    log.emit(role, "session", text=f"record saved, status {conv.status}")


# --- One call for the pipeline ------------------------------------------------------------------


def voice_call(
    mandate: Mandate,
    cand: Candidate,
    persona_id: str,
    run_dir: Path,
    log: EventLog,
    *,
    speakers: bool = True,
    overrides: bool = True,
    fetch: bool = True,
    max_seconds: float = 180,
    idle_seconds: float = 10,
) -> Transcript:
    """Buyer agent vs. the persona agent, prompts loaded from prompts/; writes transcript.json."""
    variables = buyer_variables(
        mandate, load_company_policy().company_name, supplier_context(cand)
    )
    instructions = buyer_prompt(variables)
    first = opening_line(instructions)
    duty = cand.duty_rate.value if cand.duty_rate else 0.0
    checker = OfferChecker(mandate, duty_rate_pct=duty)

    buyer_override: dict[str, Any] = {}
    supplier_override: dict[str, Any] = {}
    if overrides:
        buyer_override = {"agent": {"prompt": {"prompt": instructions}, "first_message": first}}
        persona = persona_prompt(persona_id)
        # Empty first message: the supplier waits for the buyer to speak.
        supplier_override = {"agent": {"prompt": {"prompt": persona}, "first_message": ""}}

    log.emit(
        "bridge",
        "session",
        text=f"buyer → {cand.name} ({persona_id}), logs in {run_dir}",
        variables=variables,
    )
    client = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
    turns, ids = run_call(
        client=client,
        log=log,
        run_dir=run_dir,
        buyer_agent_id=os.environ["ELEVENLABS_AGENT_BUYER"],
        supplier_agent_id=os.environ[f"ELEVENLABS_AGENT_{persona_id.upper()}"],
        buyer_config=ConversationInitiationData(
            conversation_config_override=buyer_override, dynamic_variables=variables
        ),
        supplier_config=ConversationInitiationData(conversation_config_override=supplier_override),
        buyer_tools={
            "check_offer": lambda args: checker(
                Offer.model_validate({k: v for k, v in args.items() if v is not None})
            ).model_dump(mode="json")
        },
        speakers=speakers,
        max_seconds=max_seconds,
        idle_seconds=idle_seconds,
    )
    transcript = Transcript(
        candidate_id=cand.id,
        persona_id=persona_id,
        mode=CallMode.VOICE,
        conversation_id=ids.get("buyer"),
        turns=turns,
        offer_checks=checker.history,
    )
    (run_dir / "transcript.json").write_text(transcript.model_dump_json(indent=2))
    if fetch:
        for role, conversation_id in ids.items():
            if conversation_id:
                save_conversation(client, role, conversation_id, run_dir, log)
    log.emit("bridge", "session", text=f"{len(turns)} turns, files in {run_dir}")
    return transcript


# --- CLI -----------------------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--supplier", choices="abcd", default="d", help="persona to call")
    parser.add_argument("--mandate", type=Path, default=DATA_DIR / "mandate.json")
    parser.add_argument(
        "--shortlist", type=Path, default=DATA_DIR / "examples/shortlist_run1.json"
    )
    parser.add_argument(
        "--mute", action="store_true", help="no speakers (call.wav is still written)"
    )
    parser.add_argument("--max-seconds", type=float, default=300)
    parser.add_argument("--idle-seconds", type=float, default=25)
    parser.add_argument(
        "--no-overrides",
        action="store_true",
        help="use the prompts stored in the ElevenLabs dashboard",
    )
    parser.add_argument("--no-fetch", action="store_true", help="skip fetching the call records")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    setup_logfire()

    persona_id = f"supplier_{args.supplier}"
    candidate_id = f"cand_{args.supplier.upper()}"
    mandate = Mandate.model_validate_json(args.mandate.read_bytes())
    shortlist = Shortlist.model_validate_json(args.shortlist.read_bytes())
    cand = next(c for c in shortlist.candidates if c.id == candidate_id)
    run_dir = RUNS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-voice-{persona_id}"
    with EventLog(run_dir / "events.jsonl") as log:
        voice_call(
            mandate,
            cand,
            persona_id,
            run_dir,
            log,
            speakers=not args.mute,
            overrides=not args.no_overrides,
            fetch=not args.no_fetch,
            max_seconds=args.max_seconds,
            idle_seconds=args.idle_seconds,
        )


if __name__ == "__main__":
    main()
