"""Corps des requêtes HTTP."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OpenProject(_Body):
    path: str = Field(min_length=1, max_length=4096)


class SetMode(_Body):
    mode: Literal["protege", "ouvert"]


class SetFormat(_Body):
    template: str
    width: str
    decimal_comma: bool = False


class SaveScript(_Body):
    script: str = Field(max_length=200_000)


class SendMessage(_Body):
    text: str = Field(min_length=1, max_length=50_000)
    figure: str = ""
    attach_image: bool = False
