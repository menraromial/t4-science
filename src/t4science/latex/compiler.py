"""Compiles a document in a bubblewrap sandbox, with the LaTeX of the user or with Tectonic.

LaTeX can read files and run Lua code. It only sees TeX, the fonts and the folder of the document,
never the data of the project, and only writes to the build folder. There is no network, except for
Tectonic, which fetches packages and runs no program of a document.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import re
import shutil
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Final

from t4science import fonts
from t4science.children import CHILDREN
from t4science.latex.toolchain import Engine, Setup, Toolchain
from t4science.machine import bubblewrap

FLAGS: Final = {"pdflatex": "-pdf", "lualatex": "-lualatex", "xelatex": "-xelatex"}
TIMEOUT_SECONDS: Final = 180  # the first use of LuaLaTeX lists every font of the machine
DOWNLOAD_SECONDS: Final = 600  # the first use of Tectonic downloads the usual packages
CONVERSION_SECONDS: Final = 60  # of an EPS file
TOO_LONG: Final = 124
ROUNDS: Final = 4  # references, table of contents and bibliography need several passes
DOCUMENT: Final = "/document"  # where the sandbox sees the sources: a fixed name without spaces
BUILD: Final = "/build"
# widths at the end of the document: the title of an article is set on a single column
MEASURE: Final = r"\AtEndDocument{\typeout{T4 widths \the\columnwidth\space\the\textwidth}}"
# Tectonic holds BibTeX but not Biber, and refuses a Biber of another year
WITH_BIBTEX: Final = (
    r"\AddToHook{package/biblatex/before}{\expandafter\xdef\csname opt@biblatex.sty\endcsname"
    r"{\csname opt@biblatex.sty\endcsname,backend=bibtex}}"
)
VECTOR: Final = {  # programs that turn a PDF into an SVG, with their options
    "pdftocairo": ("-svg", "{0}.pdf", "{0}.svg"),
    "dvisvgm": ("--pdf", "--no-fonts", "--output={0}.svg", "{0}.pdf"),
}
GS_ROOT: Final = "/tmp"  # noqa: S108  # the one of the sandbox, where Ubuntu lets Ghostscript work
# LaTeX cannot show EPS in a PDF: each one is converted, here, beside the other files it makes
EPS: Final = f"{BUILD}/eps"
CONVERTED: Final = "-eps-converted-to.pdf"  # the name that LaTeX itself expects
EPS_RULE: Final = Path(__file__).resolve().parent / "eps.tex"
REPLACEMENT: Final = Path(__file__).resolve().parent / "fonts.tex"
LOST_FONT: Final = re.compile(r'The font "[^"]+"\s+cannot be', re.M)
NAMED: Final = re.compile(  # \setsansfont[options]{name}, \newfontfamily\command{name}
    r"\\\w*font\w*\s*(?:\\\w+\s*)?(?:\[[^\]]*\]\s*)?\{([\w .-]+)\}"
)
REPLACED: Final = "\nT4 font "  # written in the log by fonts.tex
SAMPLES: Final = {"main": "serif", "sans": "sans-serif", "mono": "monospace"}
TREES: Final = ("TEXMFROOT", "TEXMFHOME", "TEXMFLOCAL", "TEXMFSYSVAR", "TEXMFSYSCONFIG")
CONFIGURATION: Final = (
    *("/etc/fonts", "/etc/alternatives", "/etc/ld.so.cache", "/var/cache/fontconfig"),
    *("/etc/papersize", "/etc/paperspecs", "/etc/libpaper.d"),
    *("/etc/ghostscript", "/var/lib/ghostscript"),
)
NETWORK: Final = ("/etc/resolv.conf", "/etc/hosts", "/etc/nsswitch.conf", "/etc/ssl", "/etc/pki")
OFFLINE: Final = re.compile(r"from network \(3/3\)|couldn't get it from the internet")
STATE: Final = (".aux", ".toc", ".lof", ".lot", ".out", ".nav", ".bbl", ".ind")


@dataclass(frozen=True)
class Outcome:
    """End of a compilation. Its result is in the build folder."""

    seconds: int = 0  # time after which it was stopped, if it was
    offline: bool = False  # Tectonic could not download what it needs
    unsorted: bool = False  # Biber is missing, so the bibliography is not made


def cache_folder() -> Path:
    """What TeX prepares or downloads, shared by every project: making it takes a while."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "t4-science" / "tex"


@lru_cache(maxsize=8)
def _trees(kpsewhich: Path) -> tuple[str, ...]:
    """Folders of TeX outside /usr, such as the personal styles of the user."""
    found = []
    for variable in TREES:
        answer = subprocess.run(
            [str(kpsewhich), f"--var-value={variable}"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        found += [Path(p) for p in answer.stdout.strip().split(":") if p.startswith("/")]
    return tuple(
        dict.fromkeys(str(p) for p in found if p.is_dir() and not p.is_relative_to("/usr"))
    )


class _Sandbox:
    """Runs the programs of TeX on a document."""

    def __init__(
        self, document: Path, build: Path, main: str, engine: Engine, tools: Toolchain
    ) -> None:
        self._document, self._build, self._main = document, build, main
        self._engine, self._tools = engine, tools
        self.stem = Path(main).stem
        names = (engine, "latexmk", "biber", "bibtex", "makeindex", "gs", *VECTOR)
        self.programs = {name: path for name in names if (path := tools.find(name))}

    def _command(self, program: list[str], folder: str) -> list[str]:
        command = [bubblewrap(), "--unshare-all", "--die-with-parent", "--new-session"]
        command += ["--clearenv", "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev"]
        command += ["--tmpfs", "/tmp"]  # noqa: S108  # private /tmp of the sandbox
        for link in ("lib", "lib64", "bin"):
            if Path("/", link).exists():
                command += ["--symlink", f"usr/{link}", f"/{link}"]
        places: list[str] = list(CONFIGURATION)
        if self._engine == "tectonic" and program[0] == str(self.programs["tectonic"]):
            command += ["--share-net"]
            places += [*NETWORK, str(Path("/etc/resolv.conf").resolve())]
        # the one of the same TeX, when there are several
        beside = self.programs[self._engine].resolve().parent / "kpsewhich"
        kpsewhich = beside if beside.is_file() else self._tools.find("kpsewhich")
        places += [*(_trees(kpsewhich) if kpsewhich else ()), *fonts.folders()]
        # a program can be a link to another folder
        found = [f for p in self.programs.values() for f in (p.parent, p.resolve().parent)]
        places += [str(f) for f in found if not f.is_relative_to("/usr")]
        for place in dict.fromkeys(places):
            command += ["--ro-bind-try", place, place]
        kept = cache_folder() / _mark(self.programs[self._engine].parent)
        fetched = cache_folder() / "tectonic"
        for inner, outer in (("/cache", kept), ("/fetched", fetched)):
            outer.mkdir(parents=True, exist_ok=True)
            command += ["--bind", str(outer), inner]
        command += ["--ro-bind", str(self._document), DOCUMENT, "--bind", str(self._build), BUILD]
        command += ["--ro-bind", str(self._build / "t4-main.tex"), f"{DOCUMENT}/{self._main}"]
        if "gs" in self.programs:
            command += ["--ro-bind", str(self._document), f"{GS_ROOT}{DOCUMENT}"]
            command += ["--bind", str(self._build), f"{GS_ROOT}{BUILD}"]
        environment = {
            "PATH": ":".join(dict.fromkeys([*(str(f) for f in found), "/usr/bin"])),
            "HOME": str(Path.home()),  # the fonts and styles of the user are named from it
            "LANG": "C.UTF-8",
            "TEXMFVAR": "/cache/texmf-var",
            "TECTONIC_CACHE_DIR": "/fetched",
            "TEXINPUTS": f".:{EPS}:",
            "max_print_line": "10000",  # no message cut in the middle of a name
            "error_line": "254",
            "half_error_line": "238",
        }
        if folder == BUILD:  # BibTeX only writes beside what it reads
            environment |= {"BIBINPUTS": f"{DOCUMENT}:", "BSTINPUTS": f"{DOCUMENT}:"}
        for name, value in environment.items():
            command += ["--setenv", name, value]
        return [*command, "--chdir", folder, *program]

    def run(self, program: list[str], seconds: float, folder: str = DOCUMENT) -> tuple[int, str]:
        """Run a program. Its exit code is `TOO_LONG` when it was stopped."""
        code, output = CHILDREN.run(self._command(program, folder), seconds)
        return (TOO_LONG, "") if code is None else (code, output)

    def prepare(self, start: str, *, replacing: bool) -> None:
        """Write the main file as it is compiled, with the same lines as the source."""
        start += MEASURE + (WITH_BIBTEX if self._engine == "tectonic" else "")
        if self._drawings():
            shutil.copyfile(EPS_RULE, self._build / "t4-eps.tex")
            start += rf"\AddToHook{{begindocument}}{{\input{{{BUILD}/t4-eps.tex}}}}"
        if replacing:
            text = REPLACEMENT.read_text("utf-8").replace("% others\n", _others(self._named()))
            (self._build / "t4-fonts.tex").write_text(text, encoding="utf-8")
            start += rf"\AddToHook{{package/fontspec/after}}{{\input{{{BUILD}/t4-fonts.tex}}}}"
        source = (self._document / self._main).read_bytes().removeprefix(b"\xef\xbb\xbf")
        (self._build / "t4-main.tex").write_bytes(start.encode() + source)

    def _drawings(self) -> list[Path]:
        """EPS files of the document."""
        found = (p.relative_to(self._document) for p in self._document.rglob("*.[eE][pP][sS]"))
        return sorted(p for p in found if not p.parts[0].startswith("."))

    def convert(self) -> None:
        """Make a PDF of each EPS file that has changed, with Ghostscript."""
        if "gs" not in self.programs:
            return
        for drawing in self._drawings():
            made = Path("eps", drawing.parent, f"{drawing.stem}{CONVERTED}")
            here = self._build / made
            changed = (self._document / drawing).stat().st_mtime_ns
            if here.is_file() and here.stat().st_mtime_ns >= changed:
                continue
            here.parent.mkdir(parents=True, exist_ok=True)
            program = [str(self.programs["gs"]), "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE"]
            program += ["-dEPSCrop", "-sDEVICE=pdfwrite", f"-sOutputFile={GS_ROOT}{BUILD}/{made}"]
            code, _ = self.run([*program, f"{GS_ROOT}{DOCUMENT}/{drawing}"], CONVERSION_SECONDS)
            if code:
                here.unlink(missing_ok=True)

    def _named(self) -> list[str]:
        """Fonts that the sources name."""
        files = [p for end in ("*.tex", "*.sty", "*.cls") for p in self._document.rglob(end)]
        texts = [p.read_text("utf-8", "replace") for p in files if ".t4" not in p.parts]
        return sorted({name.strip() for text in texts for name in NAMED.findall(text)})

    def log(self) -> str:
        try:
            return (self._build / f"{self.stem}.log").read_text("utf-8", "replace")
        except OSError:
            return ""

    def compile(self, *, once: bool = False) -> Outcome:
        if self._engine == "tectonic":
            return self._tectonic()
        options = ["-interaction=nonstopmode", "-file-line-error", "-synctex=1"]
        options += ["-no-shell-escape"]
        direct = [str(self.programs[self._engine]), *options, f"-output-directory={BUILD}"]
        if once:
            code, _ = self.run([*direct, self._main], TIMEOUT_SECONDS)
            stopped = code == TOO_LONG
        elif "latexmk" in self.programs:
            folders = [f"-outdir={BUILD}", f"-auxdir={BUILD}"]
            program = [str(self.programs["latexmk"]), FLAGS[self._engine], *options, *folders]
            code, _ = self.run([*program, self._main], TIMEOUT_SECONDS)
            stopped = code == TOO_LONG
        else:
            stopped = self._passes([*direct, self._main])
        return Outcome(TIMEOUT_SECONDS if stopped else 0, unsorted=self._unsorted())

    def _tectonic(self) -> Outcome:
        program = [str(self.programs["tectonic"]), "-X", "compile", "--outdir", BUILD]
        program += ["--synctex", "--keep-logs", "--keep-intermediates"]
        program += ["-Z", "continue-on-errors", "-Z", f"search-path={EPS}", self._main]
        with (cache_folder() / "tectonic.lock").open("w") as alone:
            fcntl.flock(alone, fcntl.LOCK_EX)  # two of them would spoil the files they fetch
            code, output = self.run(program, DOWNLOAD_SECONDS)
        offline = OFFLINE.search(output) is not None
        return Outcome(DOWNLOAD_SECONDS if code == TOO_LONG else 0, offline)

    def _unsorted(self) -> bool:
        return (self._build / f"{self.stem}.bcf").is_file() and "biber" not in self.programs

    def _passes(self, program: list[str]) -> bool:
        """What latexmk does, for the machines without it. Gives whether it was too long."""
        before = ""
        for round_ in range(ROUNDS):
            code, _ = self.run(program, TIMEOUT_SECONDS)
            if code == TOO_LONG:
                return True
            if round_ == 0:
                self._sort()
            files = [self._build / f"{self.stem}{suffix}" for suffix in STATE]
            after = _mark(*(f.read_bytes() for f in files if f.is_file()))
            if after == before:
                break
            before = after
        return False

    def _sort(self) -> None:
        """Make the bibliography and the index."""
        aux = self._build / f"{self.stem}.aux"
        cited = aux.is_file() and rb"\bibdata" in aux.read_bytes()
        if (self._build / f"{self.stem}.bcf").is_file():
            self._help("biber", "--input-directory", DOCUMENT)
        elif cited:
            self._help("bibtex")
        if (self._build / f"{self.stem}.idx").is_file():
            self._help("makeindex")

    def _help(self, name: str, *options: str) -> None:
        if name in self.programs:
            self.run([str(self.programs[name]), *options, self.stem], TIMEOUT_SECONDS, BUILD)


def _mark(*contents: Path | bytes) -> str:
    """Short mark of a path or of some contents."""
    digest = hashlib.sha256()
    for content in contents:
        digest.update(content if isinstance(content, bytes) else str(content).encode())
    return digest.hexdigest()[:12]


def _others(names: Iterable[str]) -> str:
    """Fonts of this machine that replace those it lacks, for these names and for the others."""
    others = {f"<{role}>": fonts.like(kind) for role, kind in SAMPLES.items()}
    others |= {name: fonts.equivalent(name) for name in names}
    return "".join(
        rf"\prop_gput:Nnn \g__tfour_others_prop {{{name}}} {{{other}}}".replace(" ", "~") + "\n"
        for name, other in others.items()
        if other and other != name
    )


def compile_document(
    document: Path,
    build: Path,
    main: str,
    engine: Engine,
    setup: Setup,
    start: str = "",
    *,
    once: bool = False,
) -> Outcome:
    """Compile as many times as needed. The fonts that the machine lacks are replaced.

    `start` is read before the main file, on its first line. `once` is for a source that refers to
    nothing in itself.
    """
    sandbox = _Sandbox(document, build, main, engine, Toolchain(setup))
    replacing = REPLACED in sandbox.log()  # as the last time
    sandbox.prepare(start, replacing=replacing)
    sandbox.convert()
    outcome = sandbox.compile(once=once)
    if replacing or LOST_FONT.search(sandbox.log()) is None:
        return outcome
    sandbox.prepare(start, replacing=True)
    return sandbox.compile(once=once)


def vectorize(document: Path, build: Path, main: str, engine: Engine, setup: Setup) -> bool:
    """Make an SVG of the PDF, with the first program of this machine that can."""
    sandbox = _Sandbox(document, build, main, engine, Toolchain(setup))
    made = build / f"{sandbox.stem}.svg"
    for name, options in VECTOR.items():
        if name in sandbox.programs:
            program = [str(sandbox.programs[name]), *(o.format(sandbox.stem) for o in options)]
            code, _ = sandbox.run(program, CONVERSION_SECONDS, BUILD)
            if code == 0 and made.is_file():
                return True
    return False


def widths(log: str) -> dict[str, Any]:
    """Width of a column and of the text, in millimetres."""
    found = re.search(r"^T4 widths ([\d.]+)pt ([\d.]+)pt", log, re.M)
    if found is None:
        return {}
    column, text = (round(float(v) * 25.4 / 72.27, 1) for v in found.groups())
    return {"column_mm": column, "text_mm": text}
