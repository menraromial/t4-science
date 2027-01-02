"""Make the pictures of the drawn objects: for the palettes of the editors, and for the plots.

Run it after changing t4objects.tex: uv run python scripts/object_icons.py
It needs XeLaTeX and pdftocairo.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from t4science.figures import sketch, tikz
from t4science.figures.templates import KIT_DIR

ICONS = Path(__file__).resolve().parent.parent / "web" / "src" / "objects"
PAGE = r"""\begin{diagram}\node[%s] {};\end{diagram}"""
DEFAULTS = re.compile(
    r' (?:fill-rule="nonzero"|(?:fill|stroke)-opacity="1"|stroke-miterlimit="10")'
)
NUMBER = re.compile(r"-?\d+\.\d+")


def _short(found: re.Match[str]) -> str:
    return f"{round(float(found.group(0)), 2):g}"


def _hexadecimal(found: re.Match[str]) -> str:
    parts = (float(part.strip(" %")) for part in found.group(1).split(","))
    return "#" + "".join(f"{round(part * 2.55):02x}" for part in parts)


def write(made: Path, item: tuple[int, str]) -> int:
    page, name = item
    command = ["pdftocairo", "-svg", "-f", str(page), "-l", str(page), str(made), "-"]
    text = subprocess.run(command, capture_output=True, text=True, check=True).stdout
    text = re.sub(r"<\?xml.*?\?>\s*", "", text)
    text = re.sub(r"rgb\(([^)]*)\)", _hexadecimal, text)
    text = DEFAULTS.sub("", text)
    text = NUMBER.sub(_short, text)
    text = re.sub(r"\s*\n\s*", "", text)
    target = ICONS / f"{name.replace(' ', '-')}.svg"
    target.write_text(text + "\n", encoding="utf-8")
    return len(text)


# --- outlines for the plots, drawn by t4marks ------------------------------------

INK = "#1a1a1a"
CODES = {"M": (1, 1), "L": (2, 1), "C": (4, 3)}  # as in matplotlib, with the number of points


def _mix(share: float, color: str, other: str) -> tuple[float, ...]:
    pairs = zip(_channels(color), _channels(other), strict=True)
    return tuple(share * a + (1 - share) * b for a, b in pairs)


def _channels(color: str) -> tuple[float, ...]:
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


def _role(color: str | None, face: str) -> str:
    """What a colour is in the drawing, so that it can have another one."""
    if color in (None, "none"):
        return ""
    shades = {
        "white": _channels("#ffffff"),
        "ink": _channels(INK),
        "face": _channels(face),
        "lit": _mix(0.45, face, "#ffffff"),
        "dim": _mix(0.84, face, INK),
        "deep": _mix(0.45, face, INK),
    }
    wanted = _channels(str(color))
    gaps = {k: max(abs(a - b) for a, b in zip(v, wanted, strict=True)) for k, v in shades.items()}
    role = min(gaps, key=lambda k: gaps[k])
    return role if gaps[role] <= 3 else str(color)


def outlines(picture: Path, face: str) -> list[Any]:
    """Size, colour and paths of an object."""
    root = ElementTree.parse(picture).getroot()  # noqa: S314  # written just before
    wide, high = (float(v) for v in root.attrib["viewBox"].split()[2:])
    parts = []
    for path in root.iter("{http://www.w3.org/2000/svg}path"):
        given = path.attrib
        matrix = [float(v) for v in re.findall(r"-?[\d.]+", given.get("transform", ""))]
        a, b, c, d, e, f = matrix or (1, 0, 0, 1, 0, 0)
        places: list[float] = []
        codes: list[int] = []
        for letter, numbers in re.findall(r"([MLCZ])([^MLCZ]*)", given["d"]):
            if letter == "Z":
                places += places[-2:]
                codes.append(79)
                continue
            code, count = CODES[letter]
            values = [float(v) for v in numbers.split()]
            for x, y in zip(values[::2], values[1::2], strict=True):
                places += [round(a * x + c * y + e, 1), round(b * x + d * y + f, 1)]
            codes += [code] * count
        while codes and codes[-1] == 1:  # the move that follows a closed path
            codes.pop()
            del places[-2:]
        if not codes:
            continue
        dash = [float(v) for v in re.findall(r"[\d.]+", given.get("stroke-dasharray", ""))]
        parts.append(
            [
                _role(given.get("fill"), face),
                _role(given.get("stroke"), face),
                float(given.get("stroke-width", 1)),
                dash,
                places,
                codes,
            ]
        )
    return [wide, high, face, parts]


def main() -> None:
    names = tikz.objects()
    source = "\n".join(
        [
            r"\documentclass[multi=diagram, border=0pt]{standalone}",
            r"\usepackage{t4diagram}",
            r"\begin{document}",
            *(PAGE % name for name in names),
            r"\end{document}",
        ]
    )
    ICONS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        place = Path(temporary)
        for library in ("t4diagram.sty", "t4objects.tex"):
            (place / library).write_bytes((KIT_DIR / library).read_bytes())
        (place / "icons.tex").write_text(source, encoding="utf-8")
        command = ["xelatex", "-interaction=nonstopmode", "-halt-on-error", "icons.tex"]
        subprocess.run(command, cwd=place, check=True, capture_output=True)
        with ThreadPoolExecutor(6) as pool:
            sizes = list(pool.map(partial(write, place / "icons.pdf"), enumerate(names, 1)))
    for old in ICONS.glob("*.svg"):
        if old.stem.replace("-", " ") not in names:
            old.unlink()
    library = (KIT_DIR / "t4objects.tex").read_text(encoding="utf-8")
    faces = dict(re.findall(r"^\\newobject\{([^}]+)\}\{([^}]+)\}", library, re.M))
    colours = sketch.palette(None)
    drawn = {
        name: outlines(ICONS / f"{name.replace(' ', '-')}.svg", colours[faces[name]])
        for name in names
    }
    text = json.dumps(drawn, separators=(",", ":"))
    (KIT_DIR / "t4objects.json").write_text(text + "\n", encoding="utf-8")
    print(f"{len(sizes)} pictures, {sum(sizes) // 1024} KB, outlines {len(text) // 1024} KB")


if __name__ == "__main__":
    main()
