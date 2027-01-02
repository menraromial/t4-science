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


def _agent(
    name: str, command: str, writable: list[str], variable: str = "", install: str = ""
) -> dict[str, Any]:
    """Command that speaks the protocol. `install` is the line that its publisher gives."""
    return {
        "name": name,
        "kind": "acp",
        "command": command,
        "writable": writable,
        "env_names": [variable] if variable else [],
        "install": install,
    }


def _script(address: str) -> str:
    return f"curl -fsSL {address} | bash"


PRESETS: Final[list[dict[str, Any]]] = [
    {"name": "Claude Code", "kind": "claude", "install": _script("https://claude.ai/install.sh")},
    {
        "name": "Codex",
        "kind": "codex",
        "install": _script("https://chatgpt.com/codex/install.sh"),
    },
    _agent(
        "Antigravity",
        "agy acp",
        ["~/.gemini"],
        "GEMINI_API_KEY",
        _script("https://antigravity.google/cli/install.sh"),
    ),
    _agent(
        "OpenCode",
        "opencode acp",
        ["~/.config/opencode", "~/.local/share/opencode", "~/.local/state/opencode"],
        install=_script("https://opencode.ai/install"),
    ),
    _agent(
        "GitHub Copilot CLI",
        "copilot --acp --stdio",
        ["~/.copilot"],
        "COPILOT_GITHUB_TOKEN",
        _script("https://gh.io/copilot-install"),
    ),
    _agent(
        "Kimi Code",
        "kimi acp",
        ["~/.kimi-code"],
        install=_script("https://code.kimi.ai/kimi-code/install.sh"),
    ),
    _agent(
        "Mistral Vibe",
        "vibe-acp",
        ["~/.vibe"],
        "MISTRAL_API_KEY",
        _script("https://mistral.ai/vibe/install.sh"),
    ),
    _agent("OpenHands", "openhands acp", ["~/.openhands"]),
    _agent(
        "Auggie",
        "auggie --acp",
        ["~/.augment"],
        install="npm install -g @augmentcode/auggie",
    ),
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


# where these commands keep their sign-in and their sessions
STATE_VARIABLES: Final = {"claude": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME"}


def account_folder(account: str, work_dir: Path) -> Path | None:
    """Folder of a sign-in made by the application, next to the working folder of the agents."""
    return work_dir.parent / "accounts" / account if account else None


def provider_environment(provider: Provider, secrets: Secrets, work_dir: Path) -> dict[str, str]:
    """Variables given to the command of a provider."""
    folder = account_folder(provider.account, work_dir)
    if folder is None or provider.kind not in STATE_VARIABLES:
        return secrets.env
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return secrets.env | {STATE_VARIABLES[provider.kind]: str(folder)}


def connector(provider: Provider, secrets: Secrets, work_dir: Path) -> AgentConnector:
    """Build the connector of a provider."""
    # another account does not have the former sessions
    key = ":".join(filter(None, (provider.kind, provider.id, provider.account)))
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
                environment=provider_environment(provider, secrets, work_dir),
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
                account=account_folder(provider.account, work_dir),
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
