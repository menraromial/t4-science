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


def _api(name: str, base_url: str, *, key: bool = True) -> dict[str, Any]:
    return {"name": name, "kind": "openai", "base_url": base_url, "needs_key": key}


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
    _api("OpenAI", "https://api.openai.com/v1"),
    _api("Anthropic API", "https://api.anthropic.com/v1"),
    _api("Google Gemini API", "https://generativelanguage.googleapis.com/v1beta/openai"),
    _api("Mistral", "https://api.mistral.ai/v1"),
    _api("DeepSeek", "https://api.deepseek.com"),
    _api("Groq", "https://api.groq.com/openai/v1"),
    _api("OpenRouter", "https://openrouter.ai/api/v1"),
    _api("Ollama", "http://localhost:11434/v1", key=False),
    _api("LM Studio", "http://localhost:1234/v1", key=False),
    _api("vLLM", "http://localhost:8000/v1", key=False),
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
