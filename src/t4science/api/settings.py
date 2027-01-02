"""Preferences and providers."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter

from t4science import __version__, fonts
from t4science.agents.providers import PRESETS
from t4science.api.schemas import CheckProvider, ProviderDraft, SetChoice, SetPreferences
from t4science.places import projects_folder
from t4science.settings import ANSWER_LANGUAGES, Provider, merged_secrets, validated
from t4science.workspace import Workspace


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter()
    store = workspace.settings

    def provider_view(provider: Provider) -> dict[str, Any]:
        """Provider without its secrets: only their presence is told."""
        secrets = store.secrets(provider.id)
        return provider.model_dump() | {
            "has_key": bool(secrets.api_key),
            "env_names": sorted(secrets.env),
            "available": workspace.agent(provider, secrets).available(),
        }

    @routes.get("/settings")
    def settings() -> dict[str, Any]:
        current = store.load()
        usable = any(p.enabled for p in current.providers)
        return current.model_dump() | {
            "provider": store.active().id if usable else "",
            "providers": [provider_view(p) for p in current.providers],
            "presets": PRESETS,
            "answer_languages": list(ANSWER_LANGUAGES),
            "kit_font": fonts.kit(),
            "projects_place": str(projects_folder(current.projects_folder)),
            "version": __version__,
        }

    @routes.put("/settings")
    def set_preferences(body: SetPreferences) -> dict[str, Any]:
        store.set_preferences(body.model_dump(exclude_none=True))
        return settings()

    @routes.put("/settings/choice")
    def choose(body: SetChoice) -> dict[str, Any]:
        """Provider, model and effort of the next message."""
        store.choose(body.provider, body.model, body.effort)
        return settings()

    @routes.post("/providers", status_code=201)
    def add_provider(body: ProviderDraft) -> dict[str, Any]:
        secrets = merged_secrets(store.secrets(""), body.api_key, body.env)
        return provider_view(store.add(body.provider_fields(), secrets))

    @routes.put("/providers/{provider_id}")
    def change_provider(provider_id: str, body: ProviderDraft) -> dict[str, Any]:
        secrets = merged_secrets(store.secrets(provider_id), body.api_key, body.env)
        return provider_view(store.replace(provider_id, body.provider_fields(), secrets))

    @routes.delete("/providers/{provider_id}", status_code=204)
    async def remove_provider(provider_id: str) -> None:
        provider = store.provider(provider_id)
        await workspace.sign_ins.forget(provider, store.secrets(provider_id))
        store.remove(provider_id)

    @routes.get("/providers/{provider_id}/catalog")
    async def catalog(provider_id: str, refresh: bool = False) -> dict[str, Any]:
        """Models offered by a provider, its version and the plan of the account."""
        return asdict(await workspace.catalog(provider_id, refresh=refresh))

    @routes.get("/providers/{provider_id}/versions")
    async def versions(provider_id: str) -> dict[str, Any]:
        """Version of the agent on this machine, and the latest one of its publisher."""
        return asdict(await workspace.agent_versions(provider_id))

    @routes.post("/providers/{provider_id}/update")
    async def update(provider_id: str) -> dict[str, Any]:
        """Let the agent update itself. The answer comes when it has finished."""
        return asdict(await workspace.update_agent(provider_id))

    @routes.post("/providers/check")
    async def check_provider(body: CheckProvider) -> dict[str, Any]:
        """Test the connection with what is typed, before it is saved."""
        secrets = merged_secrets(store.secrets(body.id), body.api_key, body.env)
        fields = body.provider_fields()
        fields.pop("id", None)
        account = store.provider(body.id).account if body.id else ""
        provider = validated(fields | {"id": "draft", "account": account}, complete=False)
        agent = workspace.agent(provider, secrets)
        found = await agent.catalog()
        await agent.check()
        return asdict(found)

    return routes
