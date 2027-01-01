"""The PDF library works in one thread at a time. Two calls at once would stop the application."""

from __future__ import annotations

from threading import Lock
from typing import Final

ALONE: Final = Lock()
