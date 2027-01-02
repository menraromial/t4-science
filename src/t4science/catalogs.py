"""Models of the providers, kept so that the list is shown at once."""

from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Final

from t4science.agents.base import AgentConnector, Catalog, Model
from t4science.errors import InvalidInputError
from t4science.files import write_atomic
from t4science.settings import Provider
from t4science.upgrades import stamp

MAX_AGE_SECONDS: Final = 12 * 3600


class Catalogs:
    """One catalog per provider.

    It is asked again after half a day, a change of its settings or a new version of the agent.
    """

    def __init__(self, file: Path) -> None:
        self._file = file
        try:
            found = json.loads(file.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            found = {}
        self._saved: dict[str, dict[str, Any]] = found if isinstance(found, dict) else {}

    async def get(
        self, provider: Provider, agent: AgentConnector, *, refresh: bool = False
    ) -> Catalog:
        """Saved catalog, or a fresh one. A failure gives the saved one when there is one."""
        settings = f"{provider.kind} {provider.command} {provider.base_url} {provider.account}"
        source = f"{settings} {stamp(agent.program())}"
        saved = self._saved.get(provider.id)
        if saved is not None and saved.get("source") != source:
            saved = None
        if saved is not None and not refresh and time.time() - saved["at"] < MAX_AGE_SECONDS:
            return _catalog(saved)
        try:
            fresh = await agent.catalog()
        except TimeoutError as error:
            if saved is None or refresh:
                raise InvalidInputError("{name} did not answer.", name=provider.name) from error
            return _catalog(saved)
        except InvalidInputError:
            if saved is None or refresh:
                raise
            return _catalog(saved)
        self._saved[provider.id] = {"at": time.time(), "source": source} | asdict(fresh)
        self._file.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(self._file, json.dumps(self._saved, ensure_ascii=False))
        return fresh


def _catalog(saved: dict[str, Any]) -> Catalog:
    models = [Model(**m | {"efforts": tuple(m["efforts"])}) for m in saved["models"]]
    return Catalog(models, saved["version"], saved["account"])
