"""Bodies of the HTTP requests."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import Base64Bytes, BaseModel, ConfigDict, Field

from t4science.chat import Choice
from t4science.figures.tikz import Edit
from t4science.i18n import Language
from t4science.latex.draft import Kind as DocumentKind
from t4science.latex.toolchain import Engine
from t4science.project import Mode
from t4science.settings import Kind, Latex, VariableName, Voice


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateProject(_Body):
    """The first folder receives the figures, the others are only read.

    Without any, the project gets a folder of its own.
    """

    folders: list[Path] = Field(default_factory=list, max_length=21)
    name: str = Field(default="", max_length=120)


class ChangeProject(_Body):
    """A missing field is left as it is."""

    name: str | None = Field(default=None, max_length=120)
    folders: list[Path] | None = Field(default=None, max_length=20)
    mode: Mode | None = None
    template: str | None = None
    width: str | None = None
    instructions: str | None = Field(default=None, max_length=4000)


class SetFormat(_Body):
    template: str
    width: str
    decimal_comma: bool = False


class NewDiagram(_Body):
    name: str = Field(max_length=200)
    model: str


class EditDiagram(_Body):
    source: str = Field(max_length=200_000)
    edits: list[Edit] = Field(min_length=1, max_length=50)


class KeepDiagram(_Body):
    """Diagram of a project to keep as a model."""

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)


class SaveScript(_Body):
    script: str = Field(max_length=200_000)
    by_hand: bool = False


class GivenFile(_Body):
    name: str = Field(min_length=1, max_length=300)
    data: Base64Bytes


class SendMessage(_Body):
    text: str = Field(min_length=1, max_length=50_000)
    provider: str
    model: str = Field(default="", max_length=200)
    effort: str = Field(default="", max_length=40)
    figure: str = ""
    document: str = ""
    attach_image: bool = False
    files: list[GivenFile] = Field(default_factory=list, max_length=100)

    def choice(self) -> Choice:
        return Choice(self.provider, self.model, self.effort)


class Decide(_Body):
    allow: bool


class RenameConversation(_Body):
    title: str = Field(max_length=200)


class SetPreferences(_Body):
    """A missing field is left as it is."""

    language: Language | None = None
    answer_language: str | None = None
    theme: Literal["system", "light", "dark"] | None = None
    send_key: Literal["enter", "ctrl-enter"] | None = None
    instructions: str | None = Field(default=None, max_length=4000)
    voice: Voice | None = None
    latex: Latex | None = None
    projects_folder: str | None = Field(default=None, max_length=1000)


class SetChoice(_Body):
    provider: str
    model: str = Field(default="", max_length=200)
    effort: str = Field(default="", max_length=40)


class ProviderDraft(_Body):
    """Provider typed by the user.

    A secret left to None keeps its saved value, since the interface never receives it.
    """

    name: str = Field(min_length=1, max_length=80)
    kind: Kind
    model: str = Field(default="", max_length=200)
    effort: str = Field(default="", max_length=40)
    enabled: bool = True
    command: str = Field(default="", max_length=1000)
    base_url: str = Field(default="", max_length=500)
    images: bool = True
    writable: list[str] = Field(default_factory=list, max_length=20)
    api_key: str | None = Field(default=None, max_length=5000)
    env: dict[VariableName, str | None] = Field(default_factory=dict, max_length=50)

    def provider_fields(self) -> dict[str, Any]:
        return self.model_dump(exclude={"api_key", "env"})


class CheckProvider(ProviderDraft):
    """Draft to test. `id` designates the saved provider whose secrets complete it."""

    id: str = ""


class StartSignIn(_Body):
    """Sign-in to a saved provider, or to a preset that is saved afterwards."""

    provider: str = ""
    preset: str = ""
    way: str = Field(min_length=1, max_length=200)


class SendCode(_Body):
    code: str = Field(min_length=1, max_length=4000, pattern=r"^[!-~ ]+$")


class CreateDocument(_Body):
    title: str = Field(min_length=1, max_length=300)
    author: str = Field(default="", max_length=500)
    style: str = Field(max_length=80)
    figures: list[str] = Field(default_factory=list, max_length=100)
    language: Language = "en"


class BringDocument(_Body):
    """Document written elsewhere."""

    title: str = Field(default="", max_length=300)
    files: list[GivenFile] = Field(min_length=1, max_length=200)


class GiveFiles(_Body):
    files: list[GivenFile] = Field(min_length=1, max_length=200)


class ChangeDocument(_Body):
    """A missing field is left as it is."""

    title: str | None = Field(default=None, min_length=1, max_length=300)
    engine: Engine | Literal[""] | None = None
    figure_style: str | None = Field(default=None, max_length=80)
    language: Language | None = None


class SaveSource(_Body):
    """`known` is the mark of the text before the changes."""

    text: str = Field(max_length=2_000_000)
    known: str | None = Field(default=None, max_length=40)


class CreateDocumentStyle(_Body):
    """Style made from files, or from the look of a document of a project."""

    name: str = Field(min_length=1, max_length=80)
    kind: DocumentKind = "report"
    notes: str = Field(default="", max_length=4000)
    figure_style: str = Field(default="", max_length=80)
    files: list[GivenFile] = Field(default_factory=list, max_length=200)
    project: str = ""
    document: str = ""


class ChangeDocumentStyle(_Body):
    """A missing field is left as it is."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    notes: str | None = Field(default=None, max_length=4000)
    figure_style: str | None = Field(default=None, max_length=80)


class DownloadModel(_Body):
    model: str
