"""The projects of the user, and what is running in each of them."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import shutil
import time
from collections.abc import AsyncIterator, Callable
from contextlib import suppress
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from t4science.agents.base import AgentConnector, Catalog
from t4science.agents.providers import connector
from t4science.catalogs import Catalogs
from t4science.chat import Choice, Conversations, first_words
from t4science.errors import BusyError, InvalidInputError, NotFoundError, T4Error
from t4science.figures.live import LiveFigures
from t4science.figures.models import ModelLibrary
from t4science.figures.store import FigureStore
from t4science.figures.templates import Template
from t4science.files import write_atomic
from t4science.i18n import translate
from t4science.latex.store import DocumentStore
from t4science.latex.styles import DocumentStyle, DocumentStyles
from t4science.latex.tectonic import Tectonic
from t4science.latex.toolchain import Setup
from t4science.places import projects_folder
from t4science.project import Project, checked_folder, named_folders, slug
from t4science.settings import Provider, Secrets, SettingsStore
from t4science.signin import SignIns
from t4science.styles import StyleLibrary
from t4science.upgrades import Upgrades, Versions
from t4science.voice import Transcriber

logger = logging.getLogger(__name__)

COALESCE_SECONDS: Final = 0.1
KEEPALIVE_SECONDS: Final = 15
FOLDER_WORDS: Final = 5
Connect = Callable[[Provider, Secrets, Path], AgentConnector]


class Entry(BaseModel):
    """A project in the list of the application."""

    model_config = ConfigDict(extra="ignore")

    id: str
    name: str = Field(min_length=1, max_length=120)
    root: Path
    folders: dict[str, Path] = Field(default_factory=dict)
    opened: float = 0
    own: bool = False  # the application made its folder, the user gave none
    untitled: bool = False  # the name is provisional: the agent may choose a better one


class _Registry(BaseModel):
    projects: list[Entry] = Field(default_factory=list)


def project_id(root: Path) -> str:
    """Identifier of a project, always the same for a folder."""
    return hashlib.sha256(str(root).encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Session:
    """A project in use."""

    project: Project
    figures: FigureStore
    documents: DocumentStore
    conversations: Conversations


class Workspace:
    """List of the projects. Several can work at the same time."""

    def __init__(self, config_dir: Path, data_dir: Path, connect: Connect = connector) -> None:
        self.settings = SettingsStore(config_dir)
        self.styles = StyleLibrary(config_dir)
        self.document_styles = DocumentStyles(config_dir)
        self.models = ModelLibrary(config_dir)
        self._config_dir = config_dir
        self.live = LiveFigures()
        self.voice = Transcriber(data_dir / "voice")
        self.tectonic = Tectonic(data_dir / "latex")
        self.catalogs = Catalogs(data_dir / "catalogs.json")
        self._upgrades = Upgrades(data_dir / "agent")
        self._file = config_dir / "projects.json"
        self._former_file = config_dir / "recents.json"
        self._agent_dir = data_dir / "agent"
        self._connect = connect
        self.sign_ins = SignIns(self._agent_dir, self.settings, self.agent)
        self._sessions: dict[str, Session] = {}
        self._entries = {e.id: e for e in self._load()}
        self._changed = asyncio.Event()
        self.closing = asyncio.Event()  # ends the updates sent to the browser

    # --- list of projects ---------------------------------------------------

    def _load(self) -> list[Entry]:
        try:
            return _Registry.model_validate_json(self._file.read_text(encoding="utf-8")).projects
        except FileNotFoundError:
            return self._former()
        except ValidationError:
            logger.warning("Unreadable list of projects, ignored: %s", self._file)
            return []

    def _former(self) -> list[Entry]:
        """Recent folders of the versions that opened a single project."""
        try:
            paths = json.loads(self._former_file.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return []
        roots = [Path(p) for p in paths if isinstance(p, str)]
        now = time.time()
        return [
            Entry(id=project_id(r), name=r.name or str(r), root=r, opened=now - i)
            for i, r in enumerate(roots)
        ]

    def _save(self) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        registry = _Registry(projects=list(self._entries.values()))
        write_atomic(self._file, registry.model_dump_json(indent=1))
        self.notify()

    def entry(self, identifier: str) -> Entry:
        found = self._entries.get(identifier)
        if found is None:
            raise NotFoundError("This project is not in the list.")
        return found

    def session(self, identifier: str) -> Session:
        """Project ready to use. It is prepared the first time."""
        if identifier not in self._sessions:
            entry = self.entry(identifier)
            project = Project.open(entry.root, entry.folders, self.styles.own())
            figures = FigureStore(project, self.live, self.latex)
            self._sessions[identifier] = Session(
                project,
                figures,
                DocumentStore(project, figures, self.latex),
                Conversations(
                    project,
                    self._agent,
                    lambda: self.settings.load().language,
                    self.notify,
                    partial(self._perform, identifier),
                ),
            )
        return self._sessions[identifier]

    def add(self, folders: list[Path], name: str = "") -> Entry:
        """Create a project. The first folder receives the figures, the others are only read.

        Without any folder, the project gets one of its own.
        """
        if not folders:
            return self.begin(name)
        root = checked_folder(folders[0])
        known = self._entries.get(project_id(root))
        if known is not None and not name and len(folders) == 1:
            return known
        if known is not None:
            raise InvalidInputError("This folder already has a project: {name}", name=known.name)
        entry = Entry(
            id=project_id(root),
            name=" ".join(name.split()) or root.name,
            root=root,
            folders=named_folders(root, folders[1:]),
            opened=time.time(),
        )
        self._register(entry)
        return entry

    def _register(self, entry: Entry) -> None:
        self._entries[entry.id] = entry
        try:
            self.session(entry.id)
        except (T4Error, OSError):
            del self._entries[entry.id]
            raise
        self._save()

    def begin(self, name: str = "", request: str = "") -> Entry:
        """Create a project in a folder of its own. Others can be added later.

        Without a name, it takes the first words of the request until the agent names it.
        """
        settings = self.settings.load()
        name = " ".join(name.split())
        shown = name or first_words(request) or translate("New project", settings.language)
        place = projects_folder(settings.projects_folder)
        try:
            place.mkdir(parents=True, exist_ok=True)
            taken = {p.name for p in place.iterdir()}
            short = name or " ".join(shown.split()[:FOLDER_WORDS])
            folder = place / slug(short, taken, "project")
            folder.mkdir()
        except OSError as error:
            raise InvalidInputError(
                "The folder of the new projects cannot be used: {path}. Choose another one in the "
                "settings.",
                path=place,
            ) from error
        root = checked_folder(folder)
        entry = Entry(
            id=project_id(root),
            name=shown,
            root=root,
            opened=time.time(),
            own=True,
            untitled=not name,
        )
        try:
            self._register(entry)
        except (T4Error, OSError):
            shutil.rmtree(root, ignore_errors=True)
            raise
        return entry

    async def give_up(self, identifier: str) -> None:
        """Undo `begin`, when the first message could not be sent."""
        entry = self.entry(identifier)
        await self.remove(identifier)
        if entry.own:
            shutil.rmtree(entry.root, ignore_errors=True)

    def give_title(self, identifier: str, title: str) -> str:
        """Name chosen by the agent, unless the user has given one."""
        if not self.entry(identifier).untitled:
            raise InvalidInputError("This project already has its name. Keep it.")
        if not title.strip():
            raise InvalidInputError("The title is empty.")
        self.change(identifier, name=title[:120])
        return self.entry(identifier).name

    def touch(self, identifier: str) -> None:
        """The user has opened this project."""
        entry = self.entry(identifier)
        self._entries[identifier] = entry.model_copy(update={"opened": time.time()})
        self._save()

    def change(
        self, identifier: str, *, name: str | None = None, folders: list[Path] | None = None
    ) -> None:
        """Rename a project or replace its other folders."""
        entry = self.entry(identifier)
        if name is not None:
            given = " ".join(name.split()) or entry.root.name
            if given != entry.name:
                entry = entry.model_copy(update={"name": given, "untitled": False})
        if folders is not None:
            kept = {path: alias for alias, path in entry.folders.items()}
            found = named_folders(entry.root, folders)
            # an alias is written in the scripts: it stays the same when another folder leaves
            entry = entry.model_copy(update={"folders": _stable(found, kept)})
            self.session(identifier).project.set_folders(entry.folders)
        self._entries[identifier] = entry
        self._save()

    def latex(self) -> Setup:
        """LaTeX programs to use, as the user has chosen."""
        chosen = self.settings.load().latex
        own = str(self.tectonic.path) if self.tectonic.installed() else ""
        return Setup(chosen.engine, chosen.folder, own)

    def _perform(self, identifier: str, kind: str, target: str, question: dict[str, Any]) -> str:
        """Do for a tool what the user has allowed."""
        if kind == "library":
            return str(self._config_dir)
        if kind == "latex":
            return json.dumps(asdict(self.latex()))
        if kind == "title":
            return self.give_title(identifier, target)
        if kind == "folder":
            return self.add_folder(identifier, Path(target))
        if kind == "model":
            about = str(question.get("description") or "")
            return self.keep_model(identifier, str(question.get("figure") or ""), target, about)
        if kind == "document-style":
            return self._keep_look(identifier, target, question)
        try:
            style = Template.model_validate(question.get("style"))
        except ValidationError as error:
            raise InvalidInputError("This style is not valid.") from error
        if style.name != target:
            raise InvalidInputError("This style is not valid.")  # the user agreed to another name
        # a style deleted since, which a figure still uses, becomes a new one
        known = str(question.get("id") or "")
        return self.save_style(known if known in self.styles.own() else "", style)

    def _keep_look(self, identifier: str, name: str, question: dict[str, Any]) -> str:
        """Make a style of documents from the look of a document."""
        documents = self.session(identifier).documents
        document = documents.get(str(question.get("document") or ""))
        style = DocumentStyle(
            name=name,
            kind=document.description.kind,
            figure_style=document.description.figure_style,
            notes=str(question.get("notes") or "")[:4000],
        )
        own = self.document_styles.own()
        known = next(
            (i for i, s in own.items() if (s.kind, s.name.lower()) == (style.kind, name.lower())),
            "",
        )
        return self.document_styles.save(style, documents.look(document.name), known)

    def keep_model(self, identifier: str, figure: str, name: str, description: str) -> str:
        """Keep a diagram of a project as a model, for all of them."""
        figures = self.session(identifier).figures
        found = figures.get(figure)
        if found.kind != "diagram":
            raise InvalidInputError("Only a diagram can be kept as a model.")
        if found.stale or found.rendered_at is None:
            raise InvalidInputError("The current source of this diagram has not been drawn.")
        picture = figures.export(figure, "figure.png")
        return self.models.save(name, description, found.script, picture)

    def add_folder(self, identifier: str, path: Path) -> str:
        """Add a folder to a project and give the alias of its files."""
        folders = self.entry(identifier).folders
        self.change(identifier, folders=[*folders.values(), path])
        added = path.expanduser().resolve()
        return next(a for a, p in self.entry(identifier).folders.items() if p == added)

    # --- figure styles ------------------------------------------------------

    def save_style(self, identifier: str, style: Template) -> str:
        """Add or change a style, in every open project at once. Gives its identifier."""
        saved = self.styles.save(identifier, style)
        self._share_styles()
        return saved

    def remove_style(self, identifier: str) -> None:
        """Delete a style. It stays in the projects where a figure uses it."""
        self.styles.remove(identifier)
        self._share_styles()

    def _share_styles(self) -> None:
        for session in self._sessions.values():
            session.project.set_templates(self.styles.own())
        self.notify()

    async def remove(self, identifier: str) -> None:
        """Take a project out of the list. Its files stay on the disk."""
        self.entry(identifier)
        session = self._sessions.pop(identifier, None)
        if session is not None:
            await session.conversations.stop()
        del self._entries[identifier]
        self._save()

    # --- display ------------------------------------------------------------

    def notify(self) -> None:
        """Something shown in the sidebar has changed."""
        self._changed.set()
        self._changed = asyncio.Event()

    def overview(self) -> list[dict[str, Any]]:
        """Projects and their conversations, in the order of their creation."""
        return [self._view(entry) for entry in self._entries.values()]

    def _view(self, entry: Entry) -> dict[str, Any]:
        view: dict[str, Any] = {
            "id": entry.id,
            "name": entry.name,
            "root": str(entry.root),
            "folders": [{"alias": a, "path": str(p)} for a, p in entry.folders.items()],
            "opened": entry.opened,
            "own": entry.own,
            "styles": self.styles.revision,  # the interface asks for them again when it changes
            "available": entry.root.is_dir(),
            "conversations": [],
            "figures": [],
        }
        if view["available"]:
            try:
                session = self.session(entry.id)
            except (T4Error, OSError):
                logger.warning("This project cannot be opened: %s", entry.root)
                return view | {"available": False}
            view |= session.project.preferences().model_dump()
            view["conversations"] = session.conversations.summaries()
            view["figures"] = session.figures.drawn()[:4]
        return view

    async def updates(self) -> AsyncIterator[list[dict[str, Any]] | None]:
        """The overview at each change. None keeps the connection open."""
        while True:
            changed = self._changed
            yield self.overview()
            while True:
                try:
                    await asyncio.wait_for(changed.wait(), KEEPALIVE_SECONDS)
                    break
                except TimeoutError:
                    yield None
            await asyncio.sleep(COALESCE_SECONDS)

    # --- agents -------------------------------------------------------------

    def agent(
        self, provider: Provider, secrets: Secrets | None = None, choice: Choice | None = None
    ) -> AgentConnector:
        """Connector of a provider, with the model and effort of a conversation."""
        if choice is not None:
            changes = {"model": choice.model, "effort": choice.effort}
            provider = provider.model_copy(update=changes)
        if secrets is None:
            secrets = self.settings.secrets(provider.id)
        return self._connect(provider, secrets, self._agent_dir)

    def _agent(self, choice: Choice) -> AgentConnector:
        return self.agent(self.settings.provider(choice.provider), choice=choice)

    async def catalog(self, provider_id: str, *, refresh: bool = False) -> Catalog:
        """Models of a provider, kept between two runs of the application."""
        provider = self.settings.provider(provider_id)
        return await self.catalogs.get(provider, self.agent(provider), refresh=refresh)

    async def agent_versions(self, provider_id: str) -> Versions:
        """Version of the command of a provider, and the latest one."""
        return await self._upgrades.versions(self._program(provider_id))

    async def update_agent(self, provider_id: str) -> Versions:
        """Update the command of a provider, when no agent is at work."""
        sessions = self._sessions.values()
        if any(c["running"] for s in sessions for c in s.conversations.summaries()):
            raise BusyError("An agent is still answering. Update it when it has finished.")
        name = self.settings.provider(provider_id).name
        return await self._upgrades.update(self._program(provider_id), name)

    def _program(self, provider_id: str) -> str | None:
        return self.agent(self.settings.provider(provider_id)).program()

    async def close(self) -> None:
        """Stop everything that runs."""
        for session in self._sessions.values():
            with suppress(T4Error):
                await session.conversations.stop()
        await self.sign_ins.cancel()
        self.live.close()
        await self.tectonic.cancel()
        await self.voice.close()


def _stable(found: dict[str, Path], kept: dict[Path, str]) -> dict[str, Path]:
    folders = {kept[path]: path for path in found.values() if path in kept}
    for alias, path in found.items():
        if path in kept:
            continue
        number, free = 1, alias
        while free in folders:
            number += 1
            free = f"{alias}-{number}"
        folders[free] = path
    return folders
