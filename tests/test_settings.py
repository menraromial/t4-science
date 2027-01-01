"""Settings, secrets, providers through the API, languages and conversion of former projects."""

from __future__ import annotations

import json
import shutil
import string
from pathlib import Path
from typing import Any

import pytest
from conftest import SCRIPT
from fastapi.testclient import TestClient
from messages import user_messages

from t4science import __version__
from t4science.agents.openai_api import OpenAIConnector
from t4science.agents.providers import PRESETS, connector
from t4science.api.app import create_app
from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.report import list_defects
from t4science.figures.store import FigureStore
from t4science.i18n import catalogue
from t4science.migration import migrate
from t4science.project import Project
from t4science.settings import Provider, Secrets, SettingsStore, validated
from t4science.workspace import Workspace

HEADERS = {"X-T4": "1"}
KEY = "sk-very-secret"
DRAFT: dict[str, Any] = {
    "name": "My Lab",
    "kind": "openai",
    "base_url": "http://localhost:9/v1/",
    "model": "m",
}


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    return Workspace(tmp_path / "config", tmp_path / "data")


@pytest.fixture
def client(workspace: Workspace) -> TestClient:
    return TestClient(create_app(workspace), headers=HEADERS)


def test_catalogue_is_complete_and_has_no_leftover() -> None:
    french = catalogue("fr")

    assert set(french) == user_messages()
    for english, translated in french.items():
        fields = [
            {name for _, name, _, _ in string.Formatter().parse(text) if name}
            for text in (english, translated)
        ]
        assert fields[0] == fields[1], english
        assert "\u2014" not in translated


def test_provider_life(client: TestClient, tmp_path: Path) -> None:
    added = client.post("/api/providers", json=DRAFT | {"api_key": KEY, "env": {"A_B": "1"}})
    assert added.status_code == 201
    shown = added.json()
    assert (shown["id"], shown["base_url"]) == ("my-lab", "http://localhost:9/v1")
    assert (shown["has_key"], shown["env_names"]) == (True, ["A_B"])

    client.put("/api/settings", json={"language": "fr", "theme": "dark"})
    client.put("/api/settings/choice", json={"provider": "my-lab", "model": "m2", "effort": "low"})
    client.put("/api/providers/my-lab", json=DRAFT | {"name": "Lab", "env": {"A_B": None}})
    settings = client.get("/api/settings")
    assert (settings.json()["provider"], settings.json()["language"]) == ("my-lab", "fr")
    assert KEY not in settings.text
    store = SettingsStore(tmp_path / "config")
    assert store.secrets("my-lab") == Secrets(api_key=KEY, env={"A_B": "1"})

    client.put("/api/providers/my-lab", json=DRAFT | {"api_key": ""})
    assert store.secrets("my-lab") == Secrets()

    assert client.delete("/api/providers/my-lab").status_code == 204
    assert client.get("/api/settings").json()["provider"] == "claude"


def test_secrets_are_private_and_apart(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path)
    store.add(DRAFT, Secrets(api_key=KEY))

    assert (tmp_path / "secrets.json").stat().st_mode & 0o777 == 0o600
    assert KEY not in (tmp_path / "settings.json").read_text()


def test_damaged_settings_fall_back_to_defaults(tmp_path: Path) -> None:
    (tmp_path / "settings.json").write_text("{")
    (tmp_path / "secrets.json").write_text("[")

    assert SettingsStore(tmp_path).active().id == "claude"
    assert SettingsStore(tmp_path).secrets("claude") == Secrets()


@pytest.mark.parametrize(
    "change",
    [
        {"base_url": "file:///etc/passwd"},
        {"base_url": "http://user:pass@host"},
        {"base_url": ""},
        {"model": ""},
        {"kind": "acp"},
        {"name": ""},
    ],
)
def test_unusable_providers_are_refused(tmp_path: Path, change: dict[str, Any]) -> None:
    with pytest.raises(InvalidInputError):
        SettingsStore(tmp_path).add(DRAFT | change, Secrets())


def test_unknown_provider(tmp_path: Path) -> None:
    with pytest.raises(NotFoundError):
        SettingsStore(tmp_path).choose("nothing", "", "")


def test_every_preset_builds_a_connector(tmp_path: Path) -> None:
    for preset in PRESETS:
        fields = {k: v for k, v in preset.items() if k in Provider.model_fields}
        provider = validated(fields | {"id": "x", "model": "m"})
        assert connector(provider, Secrets(), tmp_path).name == preset["name"]


def test_check_reports_an_unreachable_address(client: TestClient) -> None:
    client.put("/api/settings", json={"language": "fr"})

    answer = client.post("/api/providers/check", json=DRAFT)

    assert answer.status_code == 422
    assert answer.json()["detail"].startswith("Impossible de joindre http://localhost:9/v1")


def test_errors_and_defects_follow_the_language(client: TestClient, project: Project) -> None:
    added = client.post("/api/projects", json={"folders": [str(project.root)]}).json()
    place = f"/api/projects/{added['id']}"
    script = SCRIPT.format(extra='ax.text(150, 2, "first"); ax.text(151, 2, "second")')
    FigureStore(project).write_script("f", script)
    report = FigureStore(project).run("f").report
    assert report is not None

    assert client.get(f"{place}/figures/x").json()["detail"] == "Figure not found: x"
    assert "two texts overlap" in client.get(f"{place}/figures/f").json()["report"]["defects"][0]
    client.put("/api/settings", json={"language": "fr"})
    assert client.get(f"{place}/figures/x").json()["detail"] == "Figure introuvable\u00a0: x"
    shown = list_defects(report.defects, with_detail=True, language="fr")
    assert client.get(f"{place}/figures/f").json()["report"]["defects"] == shown
    assert "deux textes se chevauchent" in shown[0]


def test_token_is_needed_when_there_is_one(workspace: Workspace) -> None:
    client = TestClient(create_app(workspace, token="t" * 43))

    assert client.get("/api/state").status_code == 401
    client.get("/api/login", params={"token": "wrong"}, follow_redirects=False)
    assert client.get("/api/state").status_code == 401
    client.get("/api/login", params={"token": "t" * 43}, follow_redirects=False)
    assert client.get("/api/state").status_code == 200


def test_browser_asks_again_for_the_page(workspace: Workspace, tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<p>T4</p>", encoding="utf-8")
    response = TestClient(create_app(workspace, tmp_path)).get("/")
    assert (response.text, response.headers["cache-control"]) == ("<p>T4</p>", "no-cache")


def test_shown_version_is_the_one_of_the_desktop_application() -> None:
    package = Path(__file__).parents[1] / "desktop" / "package.json"
    assert json.loads(package.read_text(encoding="utf-8"))["version"] == __version__


FORMER_SCRIPT = """\
import pandas as pd
import t4fig as t4
import figpapier as fp

t4.style()
d = pd.read_csv(t4.chemin("measures.csv"))
fig, ax = t4.figure(1, 1, hauteur=2)
ax.plot(d.power, d.perf, color=fp.Q["bleu"], label="mesures")
t4.resultat("maxi", d.perf.max(), "op/s", groupe=d.server[0])
t4.exporter(fig)
"""


def test_former_project_is_converted(project: Project) -> None:
    store = FigureStore(project)
    store.write_script("f", FORMER_SCRIPT)
    app_dir, folder = project.app_dir, project.app_dir / "f"
    digest = next(iter((folder / "versions").glob("*")), None)
    texts = {
        "en_bref": "B",
        "lecture": "L",
        "donnees": "D",
        "transformations": "T",
        "constats": "[[groupe#1]] : [[maxi#1]]",
        "limites": "",
    }
    result = {"cle": "maxi", "valeur": 2.5, "unite": "op/s", "groupe": "dupont"}
    from t4science.figures.explanation import _path

    name = _path(folder, FORMER_SCRIPT).name
    written = {
        "projet.json": {"mode": "ouvert"},
        "conversation.json": {
            "session": "s",
            "items": [{"role": "tool", "text": "f", "tool": "ecrire_figure", "status": "echec"}],
        },
        "f/figure.json": {"gabarit": "nature", "largeur": "colonne", "virgule": True},
        "f/style.json": {
            "axes": {"grille": "y", "cadre": "sans"},
            "series": {"#2f6db5": {"couleur": "#a8322d", "marqueur": "aucun"}},
            "textes": {"p1.nom_x": {"gras": True}},
            "legendes": {"legende1": {"cadre": True}},
        },
        f"f/explications/{name}": {
            "explication": texts,
            "resultats": [result],
            "apparence": {"p1.courbe1": {"couleur": "#a8322d"}},
        },
        "f/out/rapport.json": {
            "largeur_mm": 89,
            "hauteur_mm": 50,
            "defauts": [{"code": "chevauchement", "panneau": 1, "roles": ["x"], "detail": "a"}],
        },
        "f/out/resultats.json": [result],
    }
    shutil.rmtree(app_dir / "f" / "explanations", ignore_errors=True)
    for path, content in written.items():
        (app_dir / path).parent.mkdir(parents=True, exist_ok=True)
        (app_dir / path).write_text(json.dumps(content))

    migrate(app_dir)
    migrate(app_dir)

    assert digest is None
    assert Project.open(project.root).mode() == "open"
    figure = store.get("f")
    assert (figure.template, figure.width, figure.decimal_comma) == ("nature", "column", True)
    assert figure.style.as_json() == {
        "axes": {"grid": "y", "frame": "none"},
        "legends": {"legend1": {"frame": True}},
        "series": {"#2f6db5": {"color": "#a8322d", "marker": "none"}},
        "texts": {"p1.x_label": {"bold": True}},
    }
    assert figure.explanation is not None
    assert figure.explanation.explanation.findings == "[[group#1]] : [[maxi#1]]"
    assert figure.explanation.appearance == {"p1.curve1": {"color": "#a8322d"}}
    assert figure.report is not None
    assert [d.code for d in figure.report.defects] == ["overlap"]
    items = json.loads(next((app_dir / "conversations").glob("*.json")).read_text())["items"]
    assert (items[0]["tool"], items[0]["status"]) == ("write_figure", "failed")
    assert (app_dir / ".before-0.2" / "f" / "style.json").exists()

    again = store.run("f")
    assert again.ok, again.output
    assert [(r.key, r.group) for r in again.results] == [("maxi", "dupont")]


def test_openai_session_names_are_checked(tmp_path: Path) -> None:
    agent = OpenAIConnector(tmp_path, key="k", name="n", base_url="http://x", model="m")
    (tmp_path / "api").mkdir()
    (tmp_path / "x.json").write_text("[]")

    assert agent._load("../x") is None
