"""Expected errors, turned into HTTP responses by the api layer."""

from __future__ import annotations

from typing import Any

from t4science.i18n import Language, translate


class T4Error(Exception):
    """Expected error whose message can be shown to the user.

    `message` is an English template. Its French version is in locales/fr.json.
    """

    def __init__(self, message: str, **values: Any) -> None:
        self.message = message
        self.values = values
        super().__init__(translate(message, "en", **values))

    def localized(self, language: Language) -> str:
        """Message in the language of the user."""
        return translate(self.message, language, **self.values)


class NotFoundError(T4Error):
    """Missing file, figure or project."""


class InvalidInputError(T4Error):
    """Request that cannot be satisfied as it is."""


class BusyError(T4Error):
    """An operation of the same kind is already running."""
