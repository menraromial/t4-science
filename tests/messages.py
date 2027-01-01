"""Extracts from the code the messages that the server can show to the user."""

from __future__ import annotations

import ast
from pathlib import Path

import t4science
from t4science.figures.models import diagrams
from t4science.figures.report import MESSAGES, ROLES
from t4science.latex import draft, log

PACKAGE = Path(t4science.__file__).parent
CALLS = {
    "T4Error",
    "NotFoundError",
    "InvalidInputError",
    "BusyError",
    "LiveError",
    "AgentFailed",
    "translate",
    "self._error",
    "super().__init__",
}


def _constants(node: ast.expr) -> list[str]:
    """Texts of an argument, including both sides of `a or b`."""
    return [
        n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]


def user_messages() -> set[str]:
    """Every English message that needs a translation."""
    headings = set(draft.HEADINGS.values())
    found = {"unknown defect", *MESSAGES.values(), *ROLES, *headings, *log.MESSAGES.values()}
    found |= set(diagrams().values())
    for path in PACKAGE.rglob("*.py"):
        if path.parent.name in {"kit", "gallery"}:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and node.args and ast.unparse(node.func) in CALLS:
                argument = node.args[0]
                if isinstance(argument, ast.Constant | ast.BoolOp):
                    found.update(_constants(argument))
    return {m for m in found if " " in m or m in ROLES or m in headings}
