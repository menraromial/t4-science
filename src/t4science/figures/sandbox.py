"""Runs a figure script in a bubblewrap sandbox.

The script sees Python, the fonts and a read-only view of the project. It sees neither the home
folder nor the network, and only writes to the output folder it is given.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from t4science import fonts
from t4science.errors import T4Error
from t4science.project import Project

TIMEOUT_SECONDS: Final = 180
MAX_OUTPUT_CHARS: Final = 100_000


@dataclass(frozen=True)
class Completed:
    """Exit code and combined output of a script."""

    code: int
    output: str


def python_prefixes() -> list[str]:
    """Folders of the interpreter, including the target of the symbolic link of a venv."""
    prefixes = [sys.base_prefix, sys.prefix]
    executable = Path(sys.executable)
    if executable.is_symlink():
        prefixes.append(str((executable.parent / executable.readlink()).parent.parent))
    return [p for p in dict.fromkeys(prefixes) if not Path(p).is_relative_to("/usr")]


def _command(project: Project, figure_dir: Path, staging: Path, *program: Path) -> list[str]:
    """Command that starts a Python program in the sandbox."""
    cache = project.app_dir / ".cache"
    cache.mkdir(exist_ok=True)
    fonts.write_index(cache)
    (figure_dir / "out").mkdir(exist_ok=True)
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        raise T4Error("bubblewrap is missing. Install it with: sudo apt install bubblewrap")
    command = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
    command += ["--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev"]
    command += ["--tmpfs", "/tmp"]  # noqa: S108  # private /tmp of the sandbox
    for link in ("lib", "lib64", "bin"):
        if Path("/", link).exists():
            command += ["--symlink", f"usr/{link}", f"/{link}"]
    for path in ("/etc/fonts", "/etc/ld.so.cache", "/etc/localtime", "/var/cache/fontconfig"):
        command += ["--ro-bind-try", path, path]
    for prefix in python_prefixes():
        command += ["--ro-bind", prefix, prefix]
    for place in fonts.folders():
        command += ["--ro-bind-try", place, place]
    for folder in (project.root, *project.folders().values()):
        command += ["--ro-bind-try", str(folder), str(folder)]
    command += ["--bind", str(staging), str(figure_dir / "out")]
    command += ["--bind", str(cache), "/cache"]
    environment = {
        "PATH": "/usr/bin",
        "HOME": "/tmp",  # noqa: S108
        "LANG": "C.UTF-8",
        "MPLCONFIGDIR": "/cache",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(project.app_dir / "kit"),
        "OPENBLAS_NUM_THREADS": "4",
    }
    for name, value in environment.items():
        command += ["--setenv", name, value]
    return [*command, "--chdir", str(figure_dir), sys.executable, *map(str, program)]


def live_command(project: Project, figure_dir: Path, staging: Path) -> list[str]:
    """Command that runs the script, then waits for style edits on its standard input."""
    worker = project.app_dir / "kit" / "t4worker.py"
    return _command(project, figure_dir, staging, worker, figure_dir / "figure.py")


def run_script(project: Project, figure_dir: Path, staging: Path) -> Completed:
    """Run figure.py. `staging` receives the files it writes."""
    process = subprocess.Popen(
        _command(project, figure_dir, staging, figure_dir / "figure.py"),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        text=True,
        errors="replace",
        start_new_session=True,
    )
    try:
        output, _ = process.communicate(timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        output, _ = process.communicate()
        return Completed(124, f"{output}\nStopped after {TIMEOUT_SECONDS} s (TimeoutError).")
    return Completed(process.returncode, output[-MAX_OUTPUT_CHARS:])
