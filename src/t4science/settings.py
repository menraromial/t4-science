"""Settings of the application: language, AI providers, and the secrets that go with them."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any, Final, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from t4science.errors import InvalidInputError, NotFoundError
from t4science.files import write_atomic
from t4science.i18n import DEFAULT_LANGUAGE, Language
from t4science.latex.toolchain import Engine
from t4science.project import slug

Kind = Literal["claude", "codex", "acp", "openai"]
VariableName = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,99}$")]
MAX_PROVIDERS: Final = 50

# names given to the agent, which writes in many more languages than the interface
ANSWER_LANGUAGES: Final = {
    "en": "English",
    "fr": "French",
    "es": "Spanish",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "pl": "Polish",
    "ru": "Russian",
    "tr": "Turkish",
    "ar": "Arabic",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
}


class Provider(BaseModel):
    """An AI agent or model. Secrets are never part of it.

    claude, codex: command line tool already installed and signed in. acp: any agent that speaks the
    Agent Client Protocol. openai: any HTTP API compatible with OpenAI chat completions.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,59}$")
    name: str = Field(min_length=1, max_length=80)
    kind: Kind
    model: str = Field(default="", max_length=200)
    effort: str = Field(default="", max_length=40)
    enabled: bool = True
    command: str = Field(default="", max_length=1000)
    base_url: str = Field(default="", max_length=500)
    images: bool = True
    writable: list[str] = Field(default_factory=list, max_length=20)
    # folder of a sign-in made here. Without it, the sign-in is the one of the machine.
    account: str = Field(default="", pattern=r"^[a-z0-9]{0,32}$")

    @field_validator("base_url")
    @classmethod
    def _http_only(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        parts = urlsplit(value)
        if value and (parts.scheme not in {"http", "https"} or not parts.hostname):
            raise ValueError("not an http address")
        if parts.username or parts.password:
            raise ValueError("credentials do not belong in the address")
        return value


class Secrets(BaseModel):
    """API key and environment variables of a provider."""

    api_key: str = ""
    env: dict[VariableName, str] = Field(default_factory=dict)


class Voice(BaseModel):
    """Who turns speech into text: a model of this machine, or a provider with an API."""

    model_config = ConfigDict(extra="ignore")

    provider: str = ""
    model: str = Field(default="small", max_length=200)
    language: str = Field(default="auto", pattern=r"^(auto|[a-z]{2})$")


class Latex(BaseModel):
    """Who compiles the documents, and with what."""

    model_config = ConfigDict(extra="ignore")

    by: Literal["application", "agent"] = "application"
    engine: Engine | Literal[""] = ""  # "" takes the one that suits each document
    folder: str = Field(default="", max_length=1000)  # "" looks in the usual places


class Preferences(BaseModel):
    """What the user chooses for the whole application."""

    model_config = ConfigDict(extra="ignore")

    language: Language = DEFAULT_LANGUAGE
    answer_language: str = Field(default="auto", pattern=r"^(auto|[a-z]{2})$")
    theme: Literal["system", "light", "dark"] = "system"
    send_key: Literal["enter", "ctrl-enter"] = "enter"
    instructions: str = Field(default="", max_length=4000)
    voice: Voice = Field(default_factory=Voice)
    latex: Latex = Field(default_factory=Latex)
    projects_folder: str = Field(default="", max_length=1000)  # "" takes one in the documents

    @field_validator("projects_folder")
    @classmethod
    def _whole_path(cls, value: str) -> str:
        value = value.strip()
        if value and not Path(value).expanduser().is_absolute():
            raise ValueError("not a full path")
        return value


class Settings(Preferences):
    """Content of settings.json."""

    provider: str = "claude"
    providers: list[Provider] = Field(
        default_factory=lambda: [
            Provider(id="claude", name="Claude Code", kind="claude"),
            Provider(id="codex", name="Codex", kind="codex"),
        ]
    )


class SettingsStore:
    """Reads and writes the settings. Secrets have their own file, readable by the user only."""

    def __init__(self, directory: Path) -> None:
        self._file = directory / "settings.json"
        self._secrets_file = directory / "secrets.json"

    def load(self) -> Settings:
        try:
            return Settings.model_validate_json(self._file.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValidationError):
            return Settings()

    def _save(self, settings: Settings) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(self._file, settings.model_dump_json(indent=1))

    # --- preferences and active provider ------------------------------------

    def set_preferences(self, changes: dict[str, Any]) -> None:
        """Change some preferences. The others stay as they are."""
        try:
            Preferences.model_validate(changes)
            self._save(Settings.model_validate(self.load().model_dump() | changes))
        except ValidationError as error:
            raise _invalid(error) from error

    def choose(self, provider_id: str, model: str, effort: str) -> None:
        """Remember the last choice: new conversations start with it."""
        chosen = self.provider(provider_id).model_copy(update={"model": model, "effort": effort})
        settings = self.load()
        providers = [chosen if p.id == provider_id else p for p in settings.providers]
        self._save(settings.model_copy(update={"provider": provider_id, "providers": providers}))

    def provider(self, provider_id: str) -> Provider:
        found = next((p for p in self.load().providers if p.id == provider_id), None)
        if found is None:
            raise NotFoundError("This provider does not exist.")
        return found

    def active(self) -> Provider:
        """Provider of new conversations, or the first one if it has been removed."""
        settings = self.load()
        usable = [p for p in settings.providers if p.enabled]
        chosen = (p for p in usable if p.id == settings.provider)
        found = next(chosen, None) or next(iter(usable), None)
        if found is None:
            raise InvalidInputError("No provider is configured. Add one in the settings.")
        return found

    # --- providers ----------------------------------------------------------

    def add(self, draft: dict[str, Any], secrets: Secrets) -> Provider:
        """Add a provider; its identifier comes from its name."""
        settings = self.load()
        if len(settings.providers) >= MAX_PROVIDERS:
            raise InvalidInputError("There are too many providers.")
        taken = {p.id for p in settings.providers}
        provider = validated(draft | {"id": slug(str(draft.get("name", "")), taken, "provider")})
        self._write_secrets(provider.id, secrets)
        self._save(settings.model_copy(update={"providers": [*settings.providers, provider]}))
        return provider

    def replace(self, provider_id: str, draft: dict[str, Any], secrets: Secrets) -> Provider:
        """Change a provider. A secret given as an empty value is removed."""
        account = self.provider(provider_id).account
        provider = validated({"account": account} | draft | {"id": provider_id})
        self._write_secrets(provider_id, secrets)
        settings = self.load()
        providers = [provider if p.id == provider_id else p for p in settings.providers]
        self._save(settings.model_copy(update={"providers": providers}))
        return provider

    def remove(self, provider_id: str) -> None:
        """Delete a provider and its secrets."""
        self.provider(provider_id)
        settings = self.load()
        providers = [p for p in settings.providers if p.id != provider_id]
        self._save(settings.model_copy(update={"providers": providers}))
        self._write_secrets(provider_id, Secrets())

    # --- secrets ------------------------------------------------------------

    def secrets(self, provider_id: str) -> Secrets:
        try:
            return Secrets.model_validate(self._all_secrets().get(provider_id, {}))
        except ValidationError:
            return Secrets()

    def _all_secrets(self) -> dict[str, Any]:
        try:
            found = json.loads(self._secrets_file.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
        return found if isinstance(found, dict) else {}

    def _write_secrets(self, provider_id: str, secrets: Secrets) -> None:
        everything = self._all_secrets()
        everything.pop(provider_id, None)
        if secrets.api_key or secrets.env:
            everything[provider_id] = secrets.model_dump()
        elif not self._secrets_file.exists():
            return
        self._secrets_file.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(self._secrets_file, json.dumps(everything, indent=1), mode=0o600)


def merged_secrets(saved: Secrets, api_key: str | None, env: dict[str, str | None]) -> Secrets:
    """Typed secrets, completed by the saved ones where the user has left None."""
    known = {name: saved.env.get(name, "") if v is None else v for name, v in env.items()}
    return Secrets(
        api_key=saved.api_key if api_key is None else api_key.strip(),
        env={name: value for name, value in known.items() if value},
    )


def validated(draft: dict[str, Any], *, complete: bool = True) -> Provider:
    """Provider built from typed fields. A connection test does not need a complete one."""
    try:
        provider = Provider.model_validate(draft)
    except ValidationError as error:
        raise _invalid(error) from error
    if provider.kind == "openai" and not provider.base_url:
        raise InvalidInputError("This provider needs an address.")
    if provider.kind == "openai" and complete and not provider.model:
        raise InvalidInputError("This provider needs a model.")
    if provider.kind == "acp" and not provider.command.strip():
        raise InvalidInputError("This provider needs a command.")
    return provider


def _invalid(error: ValidationError) -> InvalidInputError:
    fields = ", ".join(str(e["loc"][0]) for e in error.errors())
    return InvalidInputError("Invalid value: {fields}.", fields=fields)
