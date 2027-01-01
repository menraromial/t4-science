"""From the settings to an agent: presets offered to the user, and construction of connectors."""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any, Final

from t4science.agents.acp import AcpConnector
from t4science.agents.base import AgentConnector
from t4science.agents.claude import ClaudeConnector
from t4science.agents.codex import CodexConnector
from t4science.agents.openai_api import OpenAIConnector
from t4science.settings import Provider, Secrets


def _api(name: str, base_url: str, keys: str = "", model: str = "") -> dict[str, Any]:
    """Server that answers over HTTP. `keys` is the page where the user creates a key."""
    return {
        "name": name,
        "kind": "openai",
        "base_url": base_url,
        "needs_key": bool(keys),
        "key_page": keys,
        "model": model,
    }


def _agent(name: str, command: str, writable: list[str], variable: str = "") -> dict[str, Any]:
    return {
        "name": name,
        "kind": "acp",
        "command": command,
        "writable": writable,
        "env_names": [variable] if variable else [],
    }


PRESETS: Final[list[dict[str, Any]]] = [
    {"name": "Claude Code", "kind": "claude"},
    {"name": "Codex", "kind": "codex"},
    _agent("Gemini CLI", "gemini --acp", ["~/.gemini"], "GEMINI_API_KEY"),
    _agent(
        "OpenCode",
        "opencode acp",
        ["~/.config/opencode", "~/.local/share/opencode", "~/.local/state/opencode"],
    ),
    _agent("GitHub Copilot CLI", "copilot --acp --stdio", ["~/.copilot"], "COPILOT_GITHUB_TOKEN"),
    _agent("Kimi CLI", "kimi acp", ["~/.kimi"]),
    _agent("Mistral Vibe", "vibe-acp", ["~/.vibe"], "MISTRAL_API_KEY"),
    _agent("OpenHands", "openhands acp", ["~/.openhands"]),
    _agent("Auggie", "auggie --acp", ["~/.augment"]),
    _api("OpenAI", "https://api.openai.com/v1", "https://platform.openai.com/api-keys"),
    _api(
        "Anthropic API", "https://api.anthropic.com/v1", "https://platform.claude.com/settings/keys"
    ),
    _api(
        "Google Gemini API",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "https://aistudio.google.com/apikey",
    ),
    _api("Mistral", "https://api.mistral.ai/v1", "https://console.mistral.ai/api-keys"),
    _api("DeepSeek", "https://api.deepseek.com", "https://platform.deepseek.com/api_keys"),
    _api("Groq", "https://api.groq.com/openai/v1", "https://console.groq.com/keys"),
    _api(
        "OpenRouter",
        "https://openrouter.ai/api/v1",
        "https://openrouter.ai/settings/keys",
        "openrouter/auto",
    ),
    _api("Ollama", "http://localhost:11434/v1"),
    _api("LM Studio", "http://localhost:1234/v1"),
    _api("vLLM", "http://localhost:8000/v1"),
]


def connector(provider: Provider, secrets: Secrets, work_dir: Path) -> AgentConnector:
    """Build the connector of a provider."""
    key = f"{provider.kind}:{provider.id}"
    match provider.kind:
        case "claude" | "codex":
            kind = ClaudeConnector if provider.kind == "claude" else CodexConnector
            return kind(
                work_dir,
                key=key,
                name=provider.name,
                program=_program(provider.command) or provider.kind,
                model=provider.model,
                effort=provider.effort,
                environment=secrets.env,
            )
        case "acp":
            return AcpConnector(
                work_dir,
                key=key,
                name=provider.name,
                command=provider.command,
                model=provider.model,
                effort=provider.effort,
                writable=provider.writable,
                environment=secrets.env,
            )
        case "openai":
            return OpenAIConnector(
                work_dir,
                key=key,
                name=provider.name,
                base_url=provider.base_url,
                model=provider.model,
                effort=provider.effort,
                api_key=secrets.api_key,
                images=provider.images,
            )


def _program(command: str) -> str:
    """Path of the program, for a command installed outside the PATH."""
    try:
        words = shlex.split(command)
    except ValueError:
        return ""
    return words[0] if words else ""
