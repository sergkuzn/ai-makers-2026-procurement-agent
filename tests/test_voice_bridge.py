"""Offline parts of the voice bridge: audio plumbing, prompt variables, transcript cleanup."""

from __future__ import annotations

import re
from array import array

from app.calls.voice import CHUNK_BYTES, SILENCE, Endpoint, _clean, mix
from app.contracts import Mandate
from app.infra.prompts import buyer_variables, opening_line, render
from app.paths import DATA_DIR, PROMPTS_DIR


def test_endpoint_pads_last_chunk_and_interrupt_drops_speech() -> None:
    end = Endpoint()
    assert end.take() is None
    end.output(b"\x01\x00" * 10)
    chunk = end.take()
    assert chunk is not None and len(chunk) == CHUNK_BYTES and chunk[:2] == b"\x01\x00"
    end.output(bytes(CHUNK_BYTES * 3))
    end.interrupt()
    assert end.pending == 0


def test_mix_clips_and_passes_single_side() -> None:
    loud = array("h", [30000] * (CHUNK_BYTES // 2)).tobytes()
    assert mix(None, None) == SILENCE
    assert mix(loud, None) == loud
    assert set(array("h", mix(loud, loud))) == {32767}


def test_buyer_prompt_renders_without_placeholders() -> None:
    mandate = Mandate.model_validate_json((DATA_DIR / "mandate.json").read_bytes())
    supplier = {
        "supplier_name": "X",
        "supplier_country": "CN",
        "supplier_region": "outside the EU",
    }
    variables = buyer_variables(mandate, "Muster GmbH", supplier)
    prompt = render((PROMPTS_DIR / "buyer.md").read_text(), variables)
    assert not re.findall(r"\{\{.*?\}\}", prompt)
    first = opening_line(prompt)
    assert first is not None and first.startswith("Hello, I am an AI assistant")


def test_clean_drops_expression_tags() -> None:
    assert _clean("Thank you. [happy] To start?") == "Thank you. To start?"
