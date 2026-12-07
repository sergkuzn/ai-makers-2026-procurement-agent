"""ElevenLabs agents as files: export our configured agents to JSON, create them on any account.

The files in `data/elevenlabs/` hold everything SETUP step 3.2 would otherwise have you click:
LLM, voice, 16 kHz audio formats, call limit, authentication, prompt overrides, reasoning
summaries, the end-call tool and the `check_offer` client tool. Prompts are not in them: the app
sends `prompts/` at the start of every call.

    uv run python -m app.calls.agents export          # agents in .env -> data/elevenlabs/
    uv run python -m app.calls.agents create          # Buyer + Supplier D on this account
    uv run python -m app.calls.agents create --all    # all five agents
    uv run python -m app.calls.agents create buyer supplier_a

`create` prints the `ELEVENLABS_AGENT_*=...` lines to paste into `.env`; it never edits `.env`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from dotenv import load_dotenv
from elevenlabs import ToolRequestModel
from elevenlabs.client import ElevenLabs

from app.paths import DATA_DIR, ROOT, repo_path

AGENTS_DIR = DATA_DIR / "elevenlabs"
AGENTS = ("buyer", "supplier_a", "supplier_b", "supplier_c", "supplier_d")
DEMO_AGENTS = ("buyer", "supplier_d")

# Placeholder prompt stored on the agent: the real one is sent as an override at call start.
PROMPT_PLACEHOLDER = "The app loads this prompt from prompts/ at call start."

# Read-only or account-specific fields in the agent/tool records; dropped on export.
_DROP_PROMPT = ("tools", "tool_ids", "knowledge_base", "mcp_server_ids", "native_mcp_server_ids")
_DROP_TOOL = ("id", "tool_id")
# Platform settings the bridge depends on; the rest (widget, analysis, testing, ...) stay default.
_KEEP_PLATFORM = ("auth", "overrides", "call_limits")


def env_var(name: str) -> str:
    return f"ELEVENLABS_AGENT_{name.upper()}"


def _clean(value: Any) -> Any:  # noqa: ANN401 - arbitrary JSON
    """Drop nulls recursively so the files hold only settings that are actually set."""
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def export_agent(client: ElevenLabs, name: str, agent_id: str) -> dict[str, Any]:
    """The agent's settings, without IDs, prompts or anything tied to our account."""
    agent = client.conversational_ai.agents.get(agent_id=agent_id).model_dump(mode="json")
    config = agent["conversation_config"]
    prompt = config["agent"]["prompt"]
    tools = [
        _clean(
            client.conversational_ai.tools.get(tool_id=tid).model_dump(mode="json")["tool_config"]
        )
        for tid in prompt.get("tool_ids") or []
    ]
    for key in _DROP_PROMPT:
        prompt.pop(key, None)
    prompt["prompt"] = PROMPT_PLACEHOLDER
    config["agent"]["first_message"] = ""  # buyer: opening_line(); suppliers: wait for the buyer
    for tool in tools:
        for key in _DROP_TOOL:
            tool.pop(key, None)
    return {
        "name": agent["name"],
        "env": env_var(name),
        "conversation_config": _clean(config),
        "platform_settings": {
            k: _clean(v) for k, v in agent["platform_settings"].items() if k in _KEEP_PLATFORM
        },
        "tools": tools,
    }


def create_agent(client: ElevenLabs, spec: dict[str, Any], *, keep_voice: bool = True) -> str:
    """Create the spec's client tools, then the agent linked to them. Returns the agent ID."""
    config = json.loads(json.dumps(spec["conversation_config"]))  # deep copy
    if not keep_voice:
        config.get("tts", {}).pop("voice_id", None)
    tool_ids = [
        client.conversational_ai.tools.create(
            request=ToolRequestModel.model_validate({"tool_config": tool})
        ).id
        for tool in spec.get("tools", [])
    ]
    config["agent"]["prompt"]["tool_ids"] = tool_ids
    created = client.conversational_ai.agents.create(
        name=spec["name"],
        conversation_config=config,
        platform_settings=spec.get("platform_settings"),
    )
    return created.agent_id


def _client() -> ElevenLabs:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        sys.exit("ELEVENLABS_API_KEY is not set (see SETUP.md, step 3.1).")
    return ElevenLabs(api_key=key)


def cmd_export(names: list[str]) -> None:
    client = _client()
    AGENTS_DIR.mkdir(parents=True, exist_ok=True)
    for name in names:
        agent_id = os.environ.get(env_var(name))
        if not agent_id:
            print(f"skip {name}: {env_var(name)} is not set")
            continue
        path = AGENTS_DIR / f"{name}.json"
        spec = export_agent(client, name, agent_id)
        path.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{name}: {agent_id} -> {repo_path(path)}")


def cmd_create(names: list[str], *, keep_voice: bool) -> None:
    client = _client()
    lines = []
    for name in names:
        path = AGENTS_DIR / f"{name}.json"
        spec = json.loads(path.read_text(encoding="utf-8"))
        try:
            agent_id = create_agent(client, spec, keep_voice=keep_voice)
        except Exception as e:  # noqa: BLE001 - most likely a voice this account cannot use
            if not keep_voice:
                raise
            print(
                f"{name}: create failed ({e.__class__.__name__}); retrying with the default voice"
            )
            agent_id = create_agent(client, spec, keep_voice=False)
            print(f"{name}: created with the default voice; pick one in the dashboard (Voice tab)")
        print(f"{name}: created {spec['name']!r} = {agent_id}")
        lines.append(f"{spec['env']}={agent_id}")
    print("\nPaste into .env:\n" + "\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("export", "create"):
        p = sub.add_parser(cmd)
        p.add_argument("names", nargs="*", metavar="NAME", help=", ".join(AGENTS))
        p.add_argument("--all", action="store_true", help="all five agents")
    sub.choices["create"].add_argument(
        "--default-voice",
        action="store_true",
        help="ignore the files' voices (use the account default)",
    )
    args = parser.parse_args()
    default = AGENTS if (args.all or args.cmd == "export") else DEMO_AGENTS
    names = list(args.names) or list(default)
    if unknown := set(names) - set(AGENTS):
        parser.error(f"unknown agent(s) {sorted(unknown)}; choose from {', '.join(AGENTS)}")
    if args.cmd == "export":
        cmd_export(names)
    else:
        cmd_create(names, keep_voice=not args.default_voice)


if __name__ == "__main__":
    main()
