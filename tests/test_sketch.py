"""Changes made by hand on the image of a diagram, and the models of the user."""

from __future__ import annotations

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_diagrams import SOURCE, TWO, _style, pytestmark  # noqa: F401

from t4science.agents.gate import Gate
from t4science.api.app import create_app
from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures import diagram, sketch, tikz
from t4science.figures.explanation import Explanation
from t4science.figures.models import ModelLibrary, diagrams, source_of
from t4science.figures.sketch import Sketch
from t4science.figures.store import FigureStore
from t4science.figures.tikz import Edit
from t4science.latex.toolchain import Setup
from t4science.mcp_server import build_server
from t4science.project import Project
from t4science.workspace import Workspace

CHAIN = (
    SOURCE
    % r"""  \node[block=tint1] (a) {First}; % a comment; with \node[x] {y};
  \node[block, right=8em of a, minimum width=5em] (b) {Second\\line};
  \node[decision=tint2, below=of b] (c) {Third?};
  \node[group, fit=(a)(b)] (all) {};
  \node[step] at (b.north west) {1};
  \draw[flow] (a) -- node[above, note] {go} (b);
  \draw[dashed flow=deep1, turning] (c) -| (a);
  \foreach \i in {1,2,3}{
    \node[chip] (d\i) at (1.5*\i,-4) {\i};}"""
)


def _drawn(source: str, out: Path) -> Sketch:
    out.mkdir(parents=True, exist_ok=True)
    made = diagram.draw(source, _style("article"), "full", out, Setup(), images=False)
    assert made.ok, [p.view("en") for p in made.problems]
    found = sketch.read(out)
    assert found is not None
    return found


def _places(found: Sketch) -> dict[tuple[int, str], tuple[float, float]]:
    """Top left corner of each block, in the coordinates of the source."""
    return {
        (s.id, s.name): (found.left + s.box[0], found.top - s.box[1]) for s in found.shapes if s.box
    }


def _rank(source: str, name: str) -> int:
    return next(e.id for e in tikz.elements(source) if name in (e.name, e.text))


def _change(source: str, do: str, name: str = "", **values: Any) -> str:
    given = {"id": _rank(source, name)} if name else {}
    return tikz.apply(source, Edit.model_validate({"do": do, **given, **values}))


# --- what the image shows -----------------------------------------------------------


@pytest.mark.parametrize("name", list(diagrams()))
def test_every_element_of_the_models_is_found(name: str, tmp_path: Path) -> None:
    source = source_of(name) or ""
    found = _drawn(source, tmp_path)
    elements = tikz.elements(source)

    assert found.count == len(elements)
    assert {e.id for e in elements} == {s.id for s in found.shapes if s.id >= 0}
    for shape in found.shapes:
        if shape.box and shape.id >= 0:
            left, top, width, height = shape.box
            assert -1 < left < found.width
            assert -1 < top < found.height
            assert width > 0
            assert height > 0


def test_elements_have_the_settings_of_the_source() -> None:
    found = {e.name or e.text or e.look: e for e in tikz.elements(CHAIN)}

    assert "y" not in found  # in a comment
    assert (found["a"].look, found["a"].colour, found["a"].line) == ("block", "tint1", 5)
    assert found["all"].members == [found["a"].id, found["b"].id]
    assert found["d\\i"].repeated
    assert not found["c"].repeated
    line = next(e for e in tikz.elements(CHAIN) if e.label >= 0)
    assert (line.kind, line.look, line.connector) == ("line", "flow", "--")
    assert line.label == found["go"].id


def test_places_of_a_scaled_picture_are_those_of_its_source(tmp_path: Path) -> None:
    body = r"\begin{scope}\node[block] (a) at (3,1) {A};\end{scope}"
    small = (SOURCE % body).replace("{diagram}", "{diagram}[scale=.5]", 1)

    moved = tikz.apply(small, Edit(do="move", id=0, x=10, y=0))

    (x, _), (x2, _) = (
        _places(_drawn(s, tmp_path / str(i)))[0, "a"] for i, s in enumerate([small, moved])
    )
    assert x2 - x == pytest.approx(10, abs=0.1)


# --- changes ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "moving"),
    [
        ("a", {"a"}),
        ("b", {"b", "1"}),
        ("c", {"c"}),
        ("all", {"a", "b", "all", "1"}),
        ("d\\i", {"d1", "d2", "d3"}),
    ],
)
def test_only_the_dragged_block_moves(name: str, moving: set[str], tmp_path: Path) -> None:
    after = _change(CHAIN, "move", name, x=7, y=-4)

    first, second = (_places(_drawn(s, tmp_path / str(i))) for i, s in enumerate([CHAIN, after]))

    texts = {e.id: e.text for e in tikz.elements(CHAIN)}
    for (rank, known), (x, y) in first.items():
        called = known or texts[rank]
        if called == "go" or (called == "all" and name != "all"):
            continue  # they follow what they belong to
        x2, y2 = second[rank, known]
        wanted = (7, -4) if called in moving else (0, 0)
        assert (x2 - x, y2 - y) == pytest.approx(wanted, abs=0.1), called


def test_moves_add_up_and_cancel() -> None:
    once = _change(CHAIN, "move", "c", x=2, y=1.5)
    twice = _change(once, "move", "c", x=-3, y=1)

    assert "shift={(2mm,1.5mm)}" in once
    assert "shift={(-1mm,2.5mm)}" in twice
    assert _change(twice, "move", "c", x=1, y=-2.5) == CHAIN


def test_neighbours_follow_when_asked() -> None:
    alone = _change(CHAIN, "move", "a", x=5)
    together = _change(CHAIN, "move", "a", x=5, alone=False)

    assert alone.count("shift") == 2
    assert together.count("shift") == 1


@pytest.mark.parametrize(
    ("name", "values", "written"),
    [
        ("a", {"colour": "tint3"}, r"\node[block=tint3] (a)"),
        ("b", {"colour": "white"}, r"\node[block=white, right=8em of a"),
        ("a", {"look": "database"}, r"\node[database=tint1] (a)"),
        ("b", {"width": 30, "height": 12.34}, "minimum width=30mm, minimum height=12.3mm]"),
        ("a", {"text": r"50 % of a_b\\$x_1$"}, r"{50 \% of a\_b\\$x_1$};"),
        ("go", {"text": "stop"}, "{stop} (b)"),
        ("go", {"text": " "}, r"(a) --  (b);"),
        ("all", {"colour": "tint5"}, r"\node[group, fit=(a)(b), fill=tint5]"),
    ],
)
def test_settings_are_written_in_the_source(
    name: str, values: dict[str, Any], written: str
) -> None:
    after = _change(CHAIN, "set", name, **values)
    assert written in after
    assert len(after.splitlines()) == len(CHAIN.splitlines())


def test_arrows_change() -> None:
    line = next(e.id for e in tikz.elements(CHAIN) if e.look == "dashed flow")

    def change(**values: Any) -> str:
        return tikz.apply(CHAIN, Edit.model_validate({"do": "set", "id": line} | values))

    assert r"\draw[thick flow=deep1, turning]" in change(look="thick flow")
    assert r"\draw[dashed flow, turning]" in change(colour="ink")
    assert "(c) |- (a);" in change(connector="|-")
    assert "(c) -| node[above, pos=.75, note] {again} (a);" in change(text="again")
    moved = tikz.apply(CHAIN, Edit(do="attach", id=line, end="start", other=_rank(CHAIN, "b")))
    assert r"\draw[dashed flow=deep1, turning] (b) -| (a);" in moved


def test_blocks_are_added_and_connected() -> None:
    added = _change(CHAIN, "add", x=12.5, y=-30, text="New one")
    line = added.splitlines()[-3]
    assert line == r"  \node[block] (new1) at (12.5mm,-30mm) {New one};"
    moved = _change(added, "move", "new1", x=2.5, y=1)
    assert "at (15mm,-29mm) {New one}" in moved

    step = _rank(added, "1")
    both = _change(added, "connect", "new1", other=step, connector="-|")
    assert r"\node[step] (new2) at (b.north west) {1};" in both
    assert r"  \draw[flow, turning] (new1) -| (new2);" in both
    copy = _change(added, "connect", "new1", other=_rank(added, "d\\i"), other_name="d2")
    assert r"\draw[flow] (new1) -- (d2);" in copy


def test_deleted_block_takes_its_arrows() -> None:
    after = _change(CHAIN, "delete", "c")

    assert "(c)" not in after
    assert after.count(r"\draw") == 1
    with pytest.raises(InvalidInputError, match="placed from b"):
        _change(CHAIN, "delete", "b")


def test_deleted_block_leaves_the_others_in_place(tmp_path: Path) -> None:
    before = _drawn(CHAIN, tmp_path / "0")
    _, _, width, height = next(s.box for s in before.shapes if s.name == "b" and s.box)

    after = _change(CHAIN, "delete", "b", width=width, height=height)

    spaced = next(e for e in tikz.elements(after) if e.name == "b")
    assert (spaced.look, spaced.text) == ("spacer", "")
    assert "fit=(a)]" in after
    places = {n: p for (_, n), p in _places(_drawn(after, tmp_path / "1")).items()}
    for (_, name), place in _places(before).items():
        if name in {"a", "c", "d1"}:
            assert places[name] == pytest.approx(place, abs=0.15)


@pytest.mark.parametrize(
    "edit",
    [
        {"do": "set", "id": 99, "text": "x"},
        {"do": "set", "id": 0, "text": "a } b"},
        {"do": "set", "id": 0, "text": "a\n\nb"},
        {"do": "connect", "id": 0, "other": 0},
    ],
)
def test_impossible_changes_are_refused(edit: dict[str, Any]) -> None:
    with pytest.raises(InvalidInputError):
        tikz.apply(CHAIN, Edit.model_validate(edit))


def test_changed_sources_are_drawn(tmp_path: Path) -> None:
    """What the edits write is TikZ that compiles."""
    line = next(e.id for e in tikz.elements(CHAIN) if e.look == "flow")
    changes: list[dict[str, Any]] = [
        *({"do": "set", "id": 0, "look": look, "colour": "deep2"} for look in tikz.SHAPES),
        *({"do": "set", "id": line, "look": look, "colour": "deep3"} for look in tikz.LINES),
        *({"do": "set", "id": line, "connector": way, "text": "50 %"} for way in ("-|", "|-")),
        {"do": "set", "id": 1, "width": 40, "height": 20, "text": "A & B_2 #1"},
        {"do": "add", "x": 10, "y": 30, "text": "New"},
        {"do": "connect", "id": 2, "other": 0, "connector": "|-"},
        {"do": "delete", "id": 2},
    ]
    sources = [tikz.apply(CHAIN, Edit.model_validate(c)) for c in changes]
    with ThreadPoolExecutor(4) as pool:
        drawn = list(pool.map(lambda p: _drawn(p[1], tmp_path / str(p[0])), enumerate(sources)))
    assert all(d.count == len(tikz.elements(s)) for d, s in zip(drawn, sources, strict=True))


# --- figures of a project -------------------------------------------------------------


def test_changes_by_hand_are_one_version_and_keep_the_explanation(project: Project) -> None:
    store = FigureStore(project)
    store.write_script("system", TWO, "diagram")
    assert store.run("system").ok
    store.explain("system", Explanation(summary="Two blocks.", reading="From a to b."))

    source = TWO
    for _ in range(3):
        source = tikz.apply(source, Edit(do="move", id=1, x=2, y=1))
        store.write_script("system", source, by_hand=True)
    figure = store.get("system")
    assert figure.versions == 1
    assert figure.explanation is not None
    assert not figure.explanation_stale

    store.write_script("system", tikz.apply(source, Edit(do="set", id=0, text="Other")))
    assert store.get("system").versions == 2
    assert store.get("system").explanation_stale


def test_diagram_is_changed_from_the_interface(tmp_path: Path, project: Project) -> None:
    workspace = Workspace(tmp_path / ".config", tmp_path / ".data")
    pid = workspace.add([project.root]).id
    with TestClient(create_app(workspace)) as client:
        client.headers["X-T4"] = "1"
        base = f"/api/projects/{pid}/figures"
        client.post(base, json={"name": "First", "model": "diagram-start"})
        figure = client.get(f"{base}/first").json()
        assert figure["sketch"]["count"] == len(figure["elements"])
        assert figure["sketch"]["colours"]["tint1"].startswith("#")

        edits = [{"do": "set", "id": 0, "text": "Mine"}, {"do": "move", "id": 0, "x": 3}]
        made = client.post(
            "/api/diagrams/edit", json={"source": figure["script"], "edits": edits}
        ).json()
        assert made["elements"][0]["text"] == "Mine"
        body = {"script": made["source"], "by_hand": True}
        assert client.put(f"{base}/first/script", json=body).json()["ok"]

        kept = client.post(f"{base}/first/model", json={"name": "My loop", "description": "D"})
        assert kept.json() == {"id": "my-my-loop"}
        models = client.get("/api/diagrams").json()
        assert models[0] == {"id": "my-my-loop", "name": "My loop", "description": "D", "own": True}
        assert client.get("/api/diagrams/my-my-loop/picture").content[1:4] == b"PNG"
        again = client.post(base, json={"name": "Second", "model": "my-my-loop"}).json()
        assert "Mine" in client.get(f"{base}/{again['name']}").json()["script"]
        assert client.delete("/api/diagrams/my-my-loop").status_code == 204
        assert client.delete("/api/diagrams/diagram-start").status_code == 404


# --- models of the user ------------------------------------------------------------------


def test_library_keeps_the_models_of_the_user(tmp_path: Path) -> None:
    library = ModelLibrary(tmp_path)
    picture = tmp_path / "a.png"
    picture.write_bytes(b"png")

    first = library.save("Feedback loop", "Measures, then acts.", TWO, picture)
    same = library.save("feedback  LOOP", "", CHAIN, picture)

    assert first == same
    assert ModelLibrary(tmp_path).source_of(first) == CHAIN
    assert next(iter(library.listed())) == first
    assert library.source_of("diagram-start") == source_of("diagram-start")
    for unknown in ("my-absent", "tradeoff", "../settings"):
        with pytest.raises(NotFoundError):
            library.source_of(unknown)
    with pytest.raises(InvalidInputError):
        library.save(" ", "", TWO, picture)


def test_agent_keeps_a_model_with_the_consent_of_the_user(
    tmp_path: Path, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = Workspace(tmp_path / ".config", tmp_path / ".data")
    pid = workspace.add([project.root]).id
    gate = Gate("", "")
    asked: list[str] = []

    def ask(kind: str, target: str, **question: Any) -> str:
        asked.append(kind)
        return workspace._perform(pid, kind, target, question)

    monkeypatch.setattr(gate, "ask", ask)

    def call(tool: str, **arguments: Any) -> str:
        content = asyncio.run(build_server(project, gate).call_tool(tool, arguments))
        found: Any = content[0] if isinstance(content, tuple) else content
        return str(found[0].text)

    assert json.loads(call("write_diagram", name="system", source=TWO))["ok"]
    kept = json.loads(call("save_model", figure="system", name="Pair", description="Two parts."))

    assert kept == {"ok": True, "id": "my-pair"}
    assert "model" in asked
    assert "- my-pair: Pair. Two parts." in call("diagram_help")
    assert call("read_model", name="my-pair") == TWO


# --- drawn objects --------------------------------------------------------------------

OBJECTS = SOURCE.replace(
    r"\begin{document}",
    r"""\newobject{turbine}{tint1}{3}{5}{\draw[filled] (0,0) circle[radius=1];
  \node at (0,0) {};}
\begin{document}""",
) % (
    r"""  \node[server=tint8] (s) {A server with a long name};
  \node[cache, right=12em of s] (c) {};
  \node[turbine, right=of c] (t) {Wind};
  \draw[flow] (s) -- (c);"""
)


def test_every_object_is_drawn(tmp_path: Path) -> None:
    names = tikz.objects()
    body = "\n".join(
        rf"\node[{name}] (n{i}) at ({i % 10 * 1.7},{-(i // 10) * 2}) {{}};"
        for i, name in enumerate(names)
    )
    found = _drawn(SOURCE % body, tmp_path)

    assert len(names) > 200
    assert all(s.drawing and s.drawing[0] > 4 and s.drawing[1] > 4 for s in found.shapes)
    assert json.loads((tmp_path / "report.json").read_text())["defects"] == []


def test_style_of_a_diagram_takes_the_place_of_an_object() -> None:
    styled = SOURCE.replace(
        r"\begin{document}", r"\tikzset{target/.style={block}}" + "\n" + r"\begin{document}"
    ) % (r"\node[target] (a) {A}; \node[house] (b) at (2,0) {B};")

    looks = {e.name: e.look for e in tikz.elements(styled)}

    assert looks["a"] != "target"
    assert looks["b"] == "house"


def test_interface_has_a_picture_and_a_name_for_every_object() -> None:
    web = Path(__file__).resolve().parent.parent / "web" / "src"
    named = (web / "objects.ts").read_text(encoding="utf-8")

    for name in tikz.objects():
        assert (web / "objects" / f"{name.replace(' ', '-')}.svg").is_file(), name
        assert f"{name}: " in named or f'"{name}": ' in named, name


def test_object_is_known_with_the_size_of_its_drawing(tmp_path: Path) -> None:
    elements = {e.name: e for e in tikz.elements(OBJECTS)}
    found = _drawn(OBJECTS, tmp_path)
    shapes = {s.name: s for s in found.shapes}

    assert found.objects == ["turbine"]
    assert [elements[n].look for n in "sct"] == ["server", "cache", "turbine"]
    assert found.count == len(tikz.elements(OBJECTS)) == 4  # what is in the definition is not
    server, cache = shapes["s"], shapes["c"]
    assert server.drawing
    assert server.box
    assert cache.box
    assert cache.drawing
    assert server.box[2] > server.drawing[0] + 5  # its text is wider than its drawing
    assert server.box[3] > server.drawing[1] + 2
    assert cache.box[3] == pytest.approx(cache.drawing[1], abs=1.2)
    # the arrow goes from a drawing to the other, at the same height
    route = next(s for s in found.shapes if s.routes).routes[0]
    assert route[0][1] == pytest.approx(route[-1][1], abs=0.05)
    assert route[0][1] == pytest.approx(cache.box[1] + cache.box[3] / 2, abs=0.1)


def test_object_keeps_its_proportions(tmp_path: Path) -> None:
    before = {s.name: s for s in _drawn(OBJECTS, tmp_path / "a").shapes}["c"].drawing
    changed = _change(OBJECTS, "set", "c", width=30, height=10)
    after = {s.name: s for s in _drawn(changed, tmp_path / "b").shapes}["c"].drawing

    assert before
    assert after
    assert after[1] == pytest.approx(10, abs=0.1)
    assert after[0] / after[1] == pytest.approx(before[0] / before[1], rel=0.02)


def test_block_becomes_an_object_and_back(tmp_path: Path) -> None:
    sized = _change(CHAIN, "set", "b", width=40, height=20)
    drawn = _change(sized, "set", "b", look="cache")
    line = next(line for line in drawn.splitlines() if "(b)" in line)

    assert line == r"  \node[cache, right=8em of a] (b) {Second\\line};"
    assert _change(drawn, "set", "b", look="block") == drawn.replace("[cache,", "[block,")
    assert _drawn(drawn, tmp_path).count == len(tikz.elements(CHAIN))
    assert "[turbine]" in _change(OBJECTS, "add", x=1, y=2, look="turbine")
    with pytest.raises(InvalidInputError, match="turbine"):
        _change(CHAIN, "add", x=1, y=2, look="turbine")
