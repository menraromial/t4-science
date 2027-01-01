"""Make the small pictures of the drawn objects, which the editor of diagrams shows in its palette.

Run it after changing t4objects.tex: uv run python scripts/object_icons.py
It needs XeLaTeX and pdftocairo.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

from t4science.figures import tikz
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
    print(f"{len(sizes)} pictures, {sum(sizes) // 1024} KB")


if __name__ == "__main__":
    main()
