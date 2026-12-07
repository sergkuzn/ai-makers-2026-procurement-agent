"""The ElevenLabs agent files in data/elevenlabs/ carry the settings the voice bridge relies on."""

import json

import pytest

from app.calls.agents import AGENTS, AGENTS_DIR, env_var
from app.calls.voice import EXPECTED_FORMAT
from app.domain.offers import Offer


def spec(name: str) -> dict:
    return json.loads((AGENTS_DIR / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", AGENTS)
def test_agent_file_fits_the_bridge(name: str) -> None:
    s = spec(name)
    cc = s["conversation_config"]
    assert s["env"] == env_var(name)
    assert cc["tts"]["agent_output_audio_format"] == EXPECTED_FORMAT
    assert cc["asr"]["user_input_audio_format"] == EXPECTED_FORMAT
    assert cc["agent"]["language"] == "en"
    assert s["platform_settings"]["auth"]["enable_auth"] is True
    allowed = s["platform_settings"]["overrides"]["conversation_config_override"]["agent"]
    assert allowed["prompt"]["prompt"] is True  # prompts/ is sent at call start
    assert allowed["first_message"] is True
    assert "tool_ids" not in cc["agent"]["prompt"]  # account-specific; create() links new tools


def test_buyer_check_offer_tool_matches_offer() -> None:
    tools = {t["name"]: t for t in spec("buyer")["tools"]}
    tool = tools["check_offer"]
    assert tool["type"] == "client"
    assert tool["expects_response"] is True
    params = tool["parameters"]
    assert set(params["properties"]) == set(Offer.model_fields)
    assert set(params["required"]) == {"unit_price", "qty", "lead_time_days"}
    builtin = spec("buyer")["conversation_config"]["agent"]["prompt"]["built_in_tools"]
    assert "end_call" in builtin
