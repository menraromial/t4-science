r"""Edits of a diagram made by hand on its image, written in its TikZ source.

The source stays the only truth: an edit changes one option, one text or one statement, and leaves
the rest as it was typed. Only the usual forms are understood: `\node[..] (name) at (..) {text};`,
`\draw[..] (a) -- node[..] {text} (b);`. Anything else is left to the editor of the source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cache, partial
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from t4science.errors import InvalidInputError

COMMAND: Final = re.compile(
    r"\\(node|draw|path|filldraw|fill|foreach|newcommand|renewcommand|newobject)\b\*?"
)
NODE_WORD: Final = re.compile(r"node(?![A-Za-z])")
CLOSING: Final = {"{": "}", "[": "]", "(": ")"}
CONNECTOR: Final = re.compile(r"--|\|-|-\||\bto\b")
COORDINATE: Final = re.compile(r"\(\s*([A-Za-z][\w\- ]*?)\s*(?:\.[\w ]+)?\s*\)")
SHAPES: Final = ("block", "box", "flat", "strong block", "decision", "database", "chip", "state")
LINES: Final = ("flow", "dashed flow", "two-way flow", "thick flow", "link")
# styles of the library whose argument is the colour inside, then the one of the text
FILLED: Final = {*SHAPES, "dot", "region", "zone", "slot", "cell", "sample", "step", "big arrow"}
WRITTEN: Final = {"note", "strong note"}
SPACER: Final = "spacer"  # an empty place, left by a block that was deleted
SHIFT: Final = re.compile(r"\{\(\s*(-?[\d.]+)mm\s*,\s*(-?[\d.]+)mm\s*\)\}")
PLACE: Final = re.compile(r"\(\s*(-?[\d.]+)mm\s*,\s*(-?[\d.]+)mm\s*\)")
COLOUR: Final = r"^(?:white|ink|grey|container|(?:tint|deep|series)[1-8])$"
LIBRARY_OF_OBJECTS: Final = Path(__file__).resolve().parent / "kit" / "t4objects.tex"
OBJECT: Final = re.compile(r"^[ \t]*\\newobject\{([^{}]+)\}", re.M)
SIZES: Final = ("minimum width", "minimum height", "minimum size")
LARGEST_MM: Final = 2000
PLACED: Final = re.compile(r"^(?:above|below|left|right|base|mid)(?: left| right)?$")
REFERENCE: Final = re.compile(r"\bof\s+([^\s.,}]+(?: [\w\-]+)*)")
MACRO: Final = re.compile(r"\\[A-Za-z]+\s*")
# a command, a formula, or a sign that TeX keeps for itself
TYPED: Final = re.compile(r"\\.|\$[^$]*\$|([%#&_])", re.S)
LAYOUT: Final = re.compile(
    r"(?:,\s*)?(?:shift=\{\([^()]*mm\)\}|minimum (?:width|height)=[\d.]+mm)|at \([^()]*mm\)"
)
SCALED: Final = re.compile(
    r"\\begin\{(?:diagram|tikzpicture)\}\[[^\]]*?(?<![\w ])scale\s*=\s*([\d.]+)"
)
END: Final = re.compile(r"^[ \t]*\\end\{(?:diagram|tikzpicture)\}", re.M)


@cache
def objects() -> tuple[str, ...]:
    """Names of the drawn objects of the library, in its order."""
    return tuple(OBJECT.findall(LIBRARY_OF_OBJECTS.read_text(encoding="utf-8")))


def own_objects(source: str) -> list[str]:
    """Names of the objects that a source draws itself."""
    return [name for name in dict.fromkeys(OBJECT.findall(source)) if name not in objects()]


def _objects_of(source: str) -> frozenset[str]:
    """Names that draw an object in this source: a style of its own takes the place of one."""
    own = own_objects(source)
    return frozenset(own).union(n for n in objects() if f"{n}/.style" not in source)


@dataclass
class Option:
    """One item between the brackets, `key=value`, at these positions of the source."""

    key: str
    value: str
    start: int
    end: int


@dataclass
class Part:
    """A node or a line of the source."""

    kind: Literal["node", "line"]
    start: int
    end: int  # after the semicolon, or after the text for a label of a line
    line: int  # where TeX is once it has read it
    insert: int  # where the brackets go when there are none
    options: list[Option] | None = None
    close: int = 0  # position of the closing bracket
    name: str = ""
    text: tuple[int, int] | None = None
    place: tuple[int, int] | None = None  # the coordinate after `at`
    owner: int = -1  # line that holds this label
    repeated: bool = False  # in a loop
    labels: list[int] = field(default_factory=list)
    drawn: frozenset[str] = frozenset()  # names of the drawn objects that this source can use


class _Reader:
    """Finds the nodes and the lines of a source."""

    def __init__(self, source: str) -> None:
        # comments are blanked: the positions stay those of the source
        self.text = re.sub(r"(?<!\\)%[^\n]*", lambda m: " " * len(m.group(0)), source)
        self.parts: list[Part] = []
        self.drawn = _objects_of(self.text)
        self._read(0, len(self.text), 0)

    def _line(self, position: int) -> int:
        return self.text.count("\n", 0, position) + 1

    def _space(self, position: int) -> int:
        while position < len(self.text) and self.text[position].isspace():
            position += 1
        return position

    def _group(self, position: int) -> int:
        """Position after the bracket that closes the one at `position`."""
        opening = self.text[position]
        closing = CLOSING[opening]
        depth = 0
        while position < len(self.text):
            char = self.text[position]
            if char == "\\":
                position += 2
                continue
            if char == "{" and opening != "{":
                position = self._group(position)
                continue
            depth += (char == opening) - (char == closing)
            position += 1
            if depth == 0:
                return position
        raise ValueError("unbalanced")

    def _statement(self, position: int) -> int:
        """Position after the semicolon that ends a statement."""
        while position < len(self.text):
            char = self.text[position]
            if char == ";":
                return position + 1
            if char == "\\":
                position += 2
            elif char in "{[":
                position = self._group(position)
            elif char == "}":
                break
            else:
                position += 1
        raise ValueError("no end")

    def _read(self, start: int, end: int, loop: int) -> None:
        """`loop` is the line that ends the outer loop: TeX reads a loop at once."""
        position = start
        while (found := COMMAND.search(self.text, position, end)) is not None:
            position = found.end()
            try:
                position = self._command(found, end, loop)
            except (ValueError, IndexError):
                continue  # written in another way: it is only changed in the editor

    def _command(self, found: re.Match[str], end: int, loop: int) -> int:
        name, position = found.group(1), found.end()
        if name.startswith(("new", "renew")):
            return self._definition(position, 5 if name == "newobject" else 2)
        if name == "foreach":
            position = self.text.index("in", position)
            position = self._group(self.text.index("{", position))
            position = self._space(position)
            if self.text[position] == "{":
                after = self._group(position)
            else:
                after = self._statement(position)
            self._read(position, after, loop or self._line(after - 1))
            return after
        after = self._statement(position)
        if name == "node":
            self._node(found.start(), position, after, loop)
        else:
            self._path(found.start(), position, after, loop)
        return after

    def _definition(self, position: int, groups: int) -> int:
        """Position after a new command or object, whose drawing holds no element."""
        while groups:
            position = self._space(position)
            if self.text[position] == "\\":  # a name without its braces
                found = MACRO.match(self.text, position)
                if found is None:
                    raise ValueError("another form")
                position, groups = found.end(), groups - 1
            else:
                groups -= self.text[position] == "{"
                position = self._group(position)
        return position

    def _node(self, start: int, position: int, end: int, loop: int, owner: int = -1) -> int:
        """Read a node from after its word. Gives the position after its text."""
        part = Part("node", start, end, 0, position, owner=owner, repeated=loop > 0)
        part.drawn = self.drawn
        while True:
            position = self._space(position)
            char = self.text[position]
            if char == "[":
                after = self._group(position)
                if part.options is None:
                    part.options = self._options(position + 1, after - 1)
                    part.close = after - 1
                position = after
            elif char == "(":
                after = self._group(position)
                part.name = self.text[position + 1 : after - 1].strip()
                position = after
            elif self.text.startswith("at", position):
                position = self._space(position + 2)
                after = self._group(position)
                part.place = (position, after)
                position = after
            elif char == "{":
                after = self._group(position)
                part.text = (position + 1, after - 1)
                # TikZ has read the next sign when it places a node
                part.line = loop or self._line(self._space(after))
                if owner >= 0:
                    part.end = after
                self.parts.append(part)
                return after
            else:
                raise ValueError("another form")

    def _path(self, start: int, position: int, end: int, loop: int) -> None:
        line = loop or self._line(end - 1)
        part = Part("line", start, end, line, position, repeated=loop > 0)
        rank = len(self.parts)
        self.parts.append(part)
        while position < end - 1:
            char = self.text[position]
            if char == "[":
                after = self._group(position)
                if part.options is None:
                    part.options = self._options(position + 1, after - 1)
                    part.close = after - 1
                position = after
            elif char in "{(":
                position = self._group(position)
            elif char == "\\":
                position += 2
            elif NODE_WORD.match(self.text, position):
                part.labels.append(len(self.parts))
                position = self._node(position, position + 4, end, loop, rank)
            else:
                position += 1

    def _options(self, start: int, end: int) -> list[Option]:
        found = []
        begin = position = start
        while position <= end:
            if position == end or self.text[position] == ",":
                item = self.text[begin:position]
                if item.strip():
                    first = begin + len(item) - len(item.lstrip())
                    key, _, value = item.strip().partition("=")
                    last = first + len(item.strip())
                    found.append(Option(key.strip(), value.strip(), first, last))
                begin = position = position + 1
            elif self.text[position] in "{[(":
                position = self._group(position)
            else:
                position += 1
        return found


def parts(source: str) -> list[Part]:
    """Nodes and lines of a source, in order. Their rank is what an edit refers to."""
    return _Reader(source).parts


# --- what the image shows of them -----------------------------------------------


class Element(BaseModel):
    """What can be selected on the image, and the settings that it has in the source."""

    model_config = ConfigDict(frozen=True)

    id: int
    kind: Literal["node", "line"]
    line: int
    name: str = ""
    text: str = ""
    look: str = ""
    colour: str = ""
    movable: bool = False
    repeated: bool = False
    connector: str = ""
    label: int = -1  # node that holds the text of a line
    members: list[int] = Field(default_factory=list)  # what a container surrounds


def elements(source: str) -> list[Element]:
    """The same nodes and lines, as the interface needs them."""
    known = parts(source)
    found = []
    for rank, part in enumerate(known):
        style = _style_of(part)
        keys = {o.key for o in part.options or ()}
        connectors = _connectors(source, part) if part.kind == "line" else []
        text = source[slice(*part.text)] if part.text else ""
        members = sorted(_inside(known, rank))
        found.append(
            Element(
                id=rank,
                kind=part.kind,
                line=source.count("\n", 0, part.start) + 1,
                name=part.name,
                text=text,
                look=style.key if style else "",
                colour=_colour_of(part),
                movable=part.kind == "node" and ("fit" not in keys or bool(members)),
                repeated=part.repeated,
                connector=connectors[0].group(0) if len(connectors) == 1 else "",
                label=part.labels[0] if part.labels else -1,
                members=members,
            )
        )
    return found


def _same(name: str, used: str) -> bool:
    """Whether a name of the source is the one of an element, which a loop can complete."""
    if name == used:
        return True
    fixed = MACRO.split(name)
    if len(fixed) == 1 or not any(fixed):
        return False
    return bool(re.fullmatch(".+?".join(map(re.escape, fixed)), used))


def _named(known: list[Part], used: str) -> int:
    return next((i for i, p in enumerate(known) if p.name and _same(p.name, used)), -1)


def _inside(known: list[Part], rank: int) -> set[int]:
    """What the `fit` of a container surrounds, and the containers in it."""
    given = next((o.value for o in known[rank].options or () if o.key == "fit"), "")
    found: set[int] = set()
    for used in re.findall(r"\(([^().]+)", given):
        member = _named(known[:rank], used.strip())
        if member >= 0:
            found |= {member} | _inside(known[: member + 1], member)
    return found


def _reference(known: list[Part], part: Part) -> int:
    """Block from which this one is placed, as in `right=of a`."""
    for option in part.options or ():
        if PLACED.match(option.key) and (used := REFERENCE.search(option.value)):
            return _named(known, used.group(1))
    return -1


def _style_of(part: Part) -> Option | None:
    known = {*LINES} if part.kind == "line" else {*FILLED, *WRITTEN, *part.drawn, SPACER}
    return next((o for o in part.options or () if o.key in known), None)


def _colour_of(part: Part) -> str:
    given = {o.key: o.value for o in part.options or ()}
    style = _style_of(part)
    return given.get("fill") or given.get("draw") or (style.value if style else "")


def _connectors(source: str, part: Part) -> list[re.Match[str]]:
    """The `--`, `-|`, `|-` or `to` of a line, outside of its labels and coordinates."""
    text = list(source[part.start : part.end])
    depth = 0
    for i, char in enumerate(text):
        depth += (char in "{[(") - (char in "}])")
        if depth or char in "}])":
            text[i] = " "
    return list(CONNECTOR.finditer("".join(text)))


# --- edits ------------------------------------------------------------------------


class Edit(BaseModel):
    """One change. Lengths are in millimetres, upwards and to the right."""

    model_config = ConfigDict(extra="forbid")

    do: Literal["set", "move", "delete", "add", "connect", "attach"]
    id: int = Field(default=-1, ge=-1)
    also: list[int] = Field(default_factory=list, max_length=500)
    """Other blocks that move with this one."""
    alone: bool = True
    """Leave in place the blocks that are placed from those that move."""
    end: Literal["start", "end"] = "end"
    other: int = Field(default=-1, ge=-1)
    """End of a new line."""
    name: str = Field(default="", max_length=80)
    """Name of the block where a new line starts, when a loop gives it."""
    other_name: str = Field(default="", max_length=80)
    x: float = Field(default=0, ge=-LARGEST_MM, le=LARGEST_MM)
    y: float = Field(default=0, ge=-LARGEST_MM, le=LARGEST_MM)
    text: str | None = Field(default=None, max_length=2000)
    look: str | None = Field(default=None, max_length=60)
    colour: str | None = Field(default=None, pattern=COLOUR)
    width: float | None = Field(default=None, gt=0, le=LARGEST_MM)
    height: float | None = Field(default=None, gt=0, le=LARGEST_MM)
    connector: Literal["--", "-|", "|-"] | None = None


def apply(source: str, edit: Edit) -> str:
    """The source with this change."""
    if edit.look and edit.look not in {*SHAPES, *LINES, *objects(), *own_objects(source)}:
        raise InvalidInputError("There is no form named {name} here.", name=edit.look)
    if edit.do == "add":
        return _add(source, edit)
    known = parts(source)
    if edit.do == "connect":
        return _connect(source, known, edit)
    _chosen(known, edit.id)
    if edit.do == "delete":
        return _delete(source, known, edit)
    if edit.do == "move":
        return _move_all(source, known, edit)
    if edit.do == "attach":
        return _attach(source, known, edit)
    return _set(source, known, edit)


def _chosen(known: list[Part], rank: int) -> Part:
    if not 0 <= rank < len(known):
        raise InvalidInputError("This element is no longer in the source.")
    return known[rank]


def _mm(value: float) -> str:
    return f"{round(value, 1):g}mm"


def _scale(source: str) -> float:
    """Scale of the picture. It changes the coordinates, but no shift and no size of a node."""
    given = SCALED.search(source)
    return float(given.group(1)) or 1 if given else 1


def _replaced(source: str, start: int, end: int, text: str) -> str:
    return source[:start] + text + source[end:]


def _with_option(source: str, part: Part, key: str, value: str) -> str:
    """Give a value to an option, which is added at the end if it is not there."""
    item = f"{key}={value}" if value else key
    for option in part.options or ():
        if option.key == key:
            return _replaced(source, option.start, option.end, item)
    if part.options is None:
        return _replaced(source, part.insert, part.insert, f"[{item}]")
    last = part.options[-1].end if part.options else part.close
    return _replaced(source, last, last, f", {item}" if part.options else item)


def _without_option(source: str, part: Part, option: Option) -> str:
    assert part.options is not None  # noqa: S101
    rank = part.options.index(option)
    if rank > 0:
        return _replaced(source, part.options[rank - 1].end, option.end, "")
    if len(part.options) > 1:
        return _replaced(source, option.start, part.options[1].start, "")
    return _replaced(source, option.start - 1, part.close + 1, "")


def _move_all(source: str, known: list[Part], edit: Edit) -> str:
    """Move blocks. TikZ would move with them those that are placed from them."""
    chosen: set[int] = set()
    for rank in (edit.id, *edit.also):
        if _chosen(known, rank).kind == "node":
            chosen |= {rank} | _inside(known, rank)
    moves: dict[int, tuple[float, float]] = {}
    shifts = {}
    for rank, part in enumerate(known):
        if part.kind == "line":
            continue
        reference = _reference(known, part)
        follows = (
            moves.get(reference, (0, 0)) if reference >= 0 else _place(source, known, part, moves)
        )
        moves[rank] = follows
        if reference < 0 and any(o.key == "fit" for o in part.options or ()):
            continue  # it surrounds the others
        if rank in chosen:
            moves[rank] = edit.x, edit.y
        elif reference >= 0 and edit.alone:
            moves[rank] = 0, 0
        x, y = moves[rank][0] - follows[0], moves[rank][1] - follows[1]
        if abs(x) > 0.04 or abs(y) > 0.04:
            shifts[rank] = x, y
    # from the end: the positions of the others stay those that were read
    for rank in sorted(shifts, reverse=True):
        source = _move(source, known[rank], *shifts[rank])
    return source


def _place(
    source: str, known: list[Part], part: Part, moves: dict[int, tuple[float, float]]
) -> tuple[float, float]:
    """How much a block placed `at` others moves with them."""
    if part.place is None:
        return 0, 0
    text = re.sub(r"\[[^\]]*\]", "", source[slice(*part.place)])
    corner = re.search(r"\|-|-\|", text)
    found = [
        moves.get(_named(known, m.group(1).strip()), (0.0, 0.0))
        for m in re.finditer(r"([A-Za-z\\][\w\\\-]*(?: [\w\-]+)*)(?:\.[a-z ]+)?", text)
        if _named(known, m.group(1).strip()) >= 0
    ]
    if corner and len(found) == 2:
        first, second = found if corner.group(0) == "|-" else found[::-1]
        return first[0], second[1]
    if "!" in text and len(found) > 1:
        return sum(m[0] for m in found) / len(found), sum(m[1] for m in found) / len(found)
    return found[0] if found else (0, 0)


def _move(source: str, part: Part, x: float, y: float) -> str:
    if part.place and (at := PLACE.fullmatch(source, *part.place)):
        x, y = x + float(at.group(1)), y + float(at.group(2))
        return _replaced(source, *part.place, f"({_mm(x)},{_mm(y)})")
    scale = _scale(source)
    x, y = x * scale, y * scale
    for option in part.options or ():
        if option.key == "shift" and (before := SHIFT.fullmatch(option.value)):
            x, y = x + float(before.group(1)), y + float(before.group(2))
            if abs(x) < 0.05 and abs(y) < 0.05:
                return _without_option(source, part, option)
            break
    return _with_option(source, part, "shift", f"{{({_mm(x)},{_mm(y)})}}")


def _set(source: str, known: list[Part], edit: Edit) -> str:
    """Change the look of an element. Each step reads the source again: the positions move."""
    part = known[edit.id]
    steps = []
    if edit.look is not None:
        steps.append(partial(_look, look=edit.look))
    if edit.colour is not None:
        steps.append(partial(_colour, colour=edit.colour))
    for key, value in (("minimum width", edit.width), ("minimum height", edit.height)):
        if value is not None:
            steps.append(partial(_with_option, key=key, value=_mm(value * _scale(source))))
    for step in steps:
        source = step(source, parts(source)[edit.id])
    if edit.connector is not None and part.kind == "line":
        part = parts(source)[edit.id]
        connectors = _connectors(source, part)
        if len(connectors) == 1:
            start = part.start + connectors[0].start()
            source = _replaced(source, start, start + len(connectors[0].group(0)), edit.connector)
            if edit.connector != "--":
                source = _with_option(source, parts(source)[edit.id], "turning", "")
    if edit.text is not None:
        source = _text(source, parts(source), edit.id, edit.text)
    return source


def _look(source: str, part: Part, look: str) -> str:
    if (look in LINES) != (part.kind == "line"):
        return source
    style = _style_of(part)
    if style is not None and (part.kind == "line" or style.key in {*SHAPES, *part.drawn}):
        item = f"{look}={style.value}" if style.value else look
        changed = _replaced(source, style.start, style.end, item)
        if style.key != look and {style.key, look} & part.drawn:
            # the size of a block is not the one of a drawing
            sizes = [o for o in part.options or () if o.key in SIZES]
            for _ in sizes:
                again = next(p for p in parts(changed) if p.start == part.start)
                size = next(o for o in again.options or () if o.key in SIZES)
                changed = _without_option(changed, again, size)
        return changed
    if part.options is None:
        return _replaced(source, part.insert, part.insert, f"[{look}]")
    first = part.options[0].start if part.options else part.close
    return _replaced(source, first, first, f"{look}, " if part.options else look)


def _colour(source: str, part: Part, colour: str) -> str:
    if part.kind == "line":
        # a dark line needs no colour: it is the one of the library
        style = _style_of(part)
        if style is None:
            return _with_option(source, part, "draw", colour)
        item = style.key if colour == "ink" else f"{style.key}={colour}"
        return _replaced(source, style.start, style.end, item)
    given = next((o for o in part.options or () if o.key == "fill"), None)
    style = _style_of(part)
    if given is not None or style is None:
        return _with_option(source, part, "fill", colour)
    return _replaced(source, style.start, style.end, f"{style.key}={colour}")


def _text(source: str, known: list[Part], rank: int, text: str) -> str:
    """Write a text. A line receives it in a label, which goes away when it is empty."""
    checked = re.sub(r"\\[\\{}]", "", text)
    if checked.count("{") != checked.count("}"):
        raise InvalidInputError("A brace is missing in this text.")
    if re.search(r"\n\s*\n", text):
        raise InvalidInputError("Write a new line of a block as \\\\, without an empty line.")
    text = _written(text)
    part = known[rank]
    if part.kind == "node":
        assert part.text is not None  # noqa: S101
        if part.owner >= 0 and not text.strip():
            return _replaced(source, part.start, part.end, "")
        return _replaced(source, *part.text, text)
    if part.labels:
        return _text(source, known, part.labels[0], text)
    connectors = _connectors(source, part)
    if not connectors or not text.strip():
        return source
    after = part.start + connectors[-1].end()
    side = "above" if connectors[-1].group(0) == "--" else "above, pos=.75"
    return _replaced(source, after, after, f" node[{side}, note] {{{text}}}")


def _written(text: str) -> str:
    """Text typed on the image: the signs that TeX keeps for itself are written out."""
    if "\\begin{" in text:
        return text
    return TYPED.sub(lambda m: f"\\{m.group(1)}" if m.group(1) else m.group(0), text)


def _delete(source: str, known: list[Part], edit: Edit) -> str:
    """Remove an element, and with a block the lines that go to it.

    Where others are placed from the block, an empty one of its size stays there.
    """
    part = known[edit.id]
    if part.kind == "line" or not part.name or part.owner >= 0:
        return _cut(source, part)
    used = re.compile(rf"(?<![\w\\-]){re.escape(part.name)}(?=\s*[.)!|,\]])")
    lines = [p for p in known if p.kind == "line" and used.search(source, p.start, p.end)]
    rest = source
    for line in sorted(lines, key=lambda p: p.start, reverse=True):
        rest = _cut(rest, line)
    rest = re.sub(
        rf"(fit=\{{?(?:\([^()]*\))*)\({re.escape(part.name)}\)(?=\()|"
        rf"(fit=\{{?(?:\([^()]*\))+)\({re.escape(part.name)}\)",
        r"\1\2",
        rest,
    )
    found = next(p for p in parts(rest) if p.name == part.name)
    without = _cut(rest, found)
    if not used.search(without):
        return without
    if edit.width is None or edit.height is None or part.text is None:
        raise InvalidInputError(
            "Other elements are placed from {name}. Change them in the source first, or only "
            "empty its text.",
            name=part.name,
        )
    return _emptied(rest, found, _scale(source), edit.width, edit.height)


def _emptied(source: str, part: Part, scale: float, width: float, height: float) -> str:
    """Leave only the place of a block."""
    kept = [
        source[o.start : o.end]
        for o in part.options or ()
        if PLACED.match(o.key) or o.key in {"shift", "xshift", "yshift", "anchor", "on grid"}
    ]
    size = f"minimum width={_mm(width * scale)}", f"minimum height={_mm(height * scale)}"
    options = ", ".join([SPACER, *kept, *size])
    assert part.text is not None  # noqa: S101
    source = _replaced(source, *part.text, "")
    start = part.insert
    end = part.close + 1 if part.options is not None else start
    return _replaced(source, start, end, f"[{options}]")


def _cut(source: str, part: Part) -> str:
    """Remove a statement, and its line when nothing else is on it."""
    start, end = part.start, part.end
    if part.owner >= 0:
        return _replaced(source, start, end, "")
    line_start = source.rfind("\n", 0, start) + 1
    line_end = source.find("\n", end)
    line_end = len(source) if line_end < 0 else line_end + 1
    if not source[line_start:start].strip() and not source[end:line_end].strip():
        start, end = line_start, line_end
    return _replaced(source, start, end, "")


def _free_name(source: str) -> str:
    number = 1
    while re.search(rf"\(new{number}[.)]", source):
        number += 1
    return f"new{number}"


def _at_the_end(source: str, statement: str) -> str:
    """Add a statement at the end of the picture."""
    ends = list(END.finditer(source))
    if not ends:
        raise InvalidInputError("This source holds no picture to add something to.")
    return _replaced(source, ends[-1].start(), ends[-1].start(), f"  {statement}\n")


def _add(source: str, edit: Edit) -> str:
    look = edit.look if edit.look and edit.look not in LINES else "block"
    options = f"{look}={edit.colour}" if edit.colour else look
    place = f"({_mm(edit.x)},{_mm(edit.y)})"
    name = _free_name(source)
    return _at_the_end(source, f"\\node[{options}] ({name}) at {place} {{{edit.text or ''}}};")


def _connect(source: str, known: list[Part], edit: Edit) -> str:
    """Draw an arrow between two blocks, which receive a name if they have none."""
    names = [edit.name, edit.other_name]
    for side, rank in enumerate((edit.id, edit.other)):
        part = _chosen(known, rank)
        if part.kind != "node":
            raise InvalidInputError("An arrow goes from a block to another one.")
        if part.repeated and not names[side]:
            raise InvalidInputError("This block has no name. Give it one in the source.")
        names[side] = names[side] if part.repeated else part.name
        if not names[side]:
            names[side] = _free_name(source)
            at = part.close + 1 if part.options is not None else part.insert
            source = _replaced(source, at, at, f" ({names[side]})")
            known = parts(source)
    if names[0] == names[1]:
        raise InvalidInputError("An arrow goes from a block to another one.")
    connector = edit.connector or "--"
    options = f"{edit.look if edit.look in LINES else 'flow'}"
    options += "" if connector == "--" else ", turning"
    return _at_the_end(source, f"\\draw[{options}] ({names[0]}) {connector} ({names[1]});")


def _attach(source: str, known: list[Part], edit: Edit) -> str:
    """Bring an end of a line to another block."""
    line = _chosen(known, edit.id)
    target = _chosen(known, edit.other)
    ends = list(COORDINATE.finditer(source, line.close or line.insert, line.end))
    inside = [(known[i].start, known[i].end) for i in line.labels]
    ends = [m for m in ends if not any(a <= m.start() < b for a, b in inside)]
    if line.kind != "line" or target.kind != "node" or len(ends) != 2:
        raise InvalidInputError("The ends of this line are changed in the source.")
    name = edit.other_name if target.repeated else target.name
    spot = ends[0 if edit.end == "start" else 1]
    if name:
        return _replaced(source, *spot.span(), f"({name})")
    name = _free_name(source)
    source = _replaced(source, *spot.span(), f"({name})")
    target = parts(source)[edit.other]
    at = target.close + 1 if target.options is not None else target.insert
    return _replaced(source, at, at, f" ({name})")


def content(source: str) -> str:
    """The source without the positions and the sizes, which change no meaning."""
    return re.sub(r"\[\s*\]", "", LAYOUT.sub("", source))
