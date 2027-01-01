"""Exécution d'un script de figure dans un bac à sable bubblewrap.

Le script voit le projet en lecture seule et Python. Il ne voit ni le dossier personnel, ni le
réseau, et n'écrit que dans le dossier de sortie qu'on lui donne.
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

from t4science.errors import T4Error
from t4science.project import Project

TIMEOUT_SECONDS: Final = 180
MAX_OUTPUT_CHARS: Final = 100_000


@dataclass(frozen=True)
class Completed:
    """Code de retour et sortie mêlée d'un script."""

    code: int
    output: str


def _python_prefixes() -> list[str]:
    """Dossiers de l'interpréteur, y compris celui que vise le lien symbolique du venv."""
    prefixes = [sys.base_prefix, sys.prefix]
    executable = Path(sys.executable)
    if executable.is_symlink():
        prefixes.append(str((executable.parent / executable.readlink()).parent.parent))
    return [p for p in dict.fromkeys(prefixes) if not Path(p).is_relative_to("/usr")]


def _command(project: Project, figure_dir: Path, staging: Path, *program: Path) -> list[str]:
    """Commande qui lance un programme Python dans le bac à sable."""
    cache = project.app_dir / ".cache"
    cache.mkdir(exist_ok=True)
    (figure_dir / "out").mkdir(exist_ok=True)
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        raise T4Error("bubblewrap est absent. Installe-le avec : sudo apt install bubblewrap")
    command = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
    command += ["--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev"]
    command += ["--tmpfs", "/tmp"]  # noqa: S108  # /tmp privé du bac à sable
    for link in ("lib", "lib64", "bin"):
        if Path("/", link).exists():
            command += ["--symlink", f"usr/{link}", f"/{link}"]
    for path in ("/etc/fonts", "/etc/ld.so.cache", "/etc/localtime", "/var/cache/fontconfig"):
        command += ["--ro-bind-try", path, path]
    for prefix in _python_prefixes():
        command += ["--ro-bind", prefix, prefix]
    command += ["--ro-bind", str(project.root), str(project.root)]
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
    """Commande qui exécute le script puis attend des retouches sur son entrée standard."""
    worker = project.app_dir / "kit" / "t4atelier.py"
    return _command(project, figure_dir, staging, worker, figure_dir / "figure.py")


def run_script(project: Project, figure_dir: Path, staging: Path) -> Completed:
    """Lance figure.py ; `staging` reçoit les fichiers produits."""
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
        return Completed(124, f"{output}\nArrêt après {TIMEOUT_SECONDS} s (TimeoutError).")
    return Completed(process.returncode, output[-MAX_OUTPUT_CHARS:])
