"""What a conversation may reach outside its project.

The user decides, never the agent: by writing a path or an address in a message, or by answering a
request shown in the conversation. Nothing is kept on the disk, where a project received from
someone else could bring its own permissions.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final, Literal, get_args
from urllib.parse import urlsplit

from t4science import web

Kind = Literal["read", "document", "folder", "search", "page", "style", "document-style", "model"]
KINDS: Final = frozenset(get_args(Kind))


class Access:
    """Permissions of a conversation, until the application is closed."""

    def __init__(self) -> None:
        self._granted: set[tuple[str, str]] = set()
        self._seen: set[str] = set()

    def see(self, text: str) -> None:
        """Remember the addresses of a page already read: following them sends nothing."""
        self._seen.update(map(web.same, web.addresses(text)))

    def grant(self, kind: str, target: str) -> None:
        """Permission given by the user. That of a page is valid for its whole site."""
        self._granted.add((kind, _scope(kind, target)))

    def allows(self, kind: str, target: str, messages: list[str]) -> bool:
        """Whether the user has already agreed, `messages` being what they wrote."""
        match kind:
            case "folder":
                return False  # it changes the project: always asked
            case "read":
                path = Path(target)
                given = {t for k, t in self._granted if k == kind}
                return any(str(p) in given for p in (path, *path.parents)) or named(path, messages)
            case "page":
                written = {web.same(a) for m in messages for a in web.addresses(m)}
                if web.same(target) in written | self._seen:
                    return True
        return (kind, _scope(kind, target)) in self._granted


def _scope(kind: str, target: str) -> str:
    if kind == "search":
        return ""
    return (urlsplit(target).hostname or "") if kind == "page" else target


def named(path: Path, messages: list[str]) -> bool:
    """True if a message holds this path, or that of a folder around it."""
    home = Path.home()
    for place in (path, *path.parents):
        if home.is_relative_to(place):
            return False  # the home folder and those above are too wide to be meant
        forms = [str(place)]
        if place.is_relative_to(home):
            forms.append(f"~/{place.relative_to(home)}")
        for form in forms:
            exact = re.compile(rf"(?<![\w/.~-]){re.escape(form)}(?=/?(?:[^\w/.-]|\.(?!\w)|$))")
            if any(map(exact.search, messages)):
                return True
    return False
