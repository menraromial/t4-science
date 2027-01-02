"""Sandbox of the agents that bring their own tools.

Such an agent can read files and run commands by itself. It is started in bubblewrap, where the
project and the personal folders do not exist. It keeps the network, its program and its own state
folders, and reaches the project through the tools of the application only.
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from collections.abc import AsyncIterator, Iterable, Mapping
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Final

from t4science.agents.gate import USER_SECONDS
from t4science.figures.sandbox import python_prefixes
from t4science.machine import bubblewrap

MASKED: Final = ("/tmp", "/media", "/mnt")  # noqa: S108
INNER_DIR: Final = "/tmp/t4-science"  # noqa: S108  # private /tmp of the sandbox
INNER_SOCKET: Final = f"{INNER_DIR}.sock"
INNER_BRIDGE: Final = f"{INNER_DIR}-bridge.py"
BRIDGE: Final = Path(__file__).resolve().parent / "bridge.py"
# command that gives the agent the tools of the application
TOOL_SERVER: Final = (sys.executable, "-I", INNER_BRIDGE, INNER_SOCKET)

# tool folders of the home folder are visible (.npm, .cargo, .local...), except these
PRIVATE: Final = (
    ".ssh",
    ".gnupg",
    ".aws",
    ".azure",
    ".kube",
    ".docker",
    ".netrc",
    ".pgpass",
    ".password-store",
    ".git-credentials",
    ".mozilla",
    ".thunderbird",
    ".claude",
    ".claude.json",
    ".t3",
    ".bash_history",
    ".zsh_history",
    ".python_history",
    ".cache",
    ".config/gcloud",
    ".config/gh",
    ".config/google-chrome",
    ".config/chromium",
    ".config/BraveSoftware",
    ".config/microsoft-edge",
    ".config/Code",
    ".config/Slack",
    ".config/t4-science",
    ".local/share/keyrings",
    ".local/share/Trash",
    ".local/share/recently-used.xbel",
    ".local/share/t4-science",
)


def _hide(path: Path) -> list[str]:
    if path.is_symlink():
        path = path.resolve()
    if path.is_dir():
        return ["--tmpfs", str(path)]
    return ["--ro-bind", "/dev/null", str(path)] if path.exists() else []


def _already_visible(path: Path, home: Path) -> bool:
    """True for a path inside a hidden tool folder of the home folder, which is mounted whole."""
    return path.is_relative_to(home) and str(path.relative_to(home)).startswith(".")


def _home_binds(home: Path, program: str) -> list[str]:
    """Empty home folder, with the hidden tool folders and the program of the agent."""
    binds = ["--tmpfs", str(home)]
    visible = [p for p in sorted(home.glob(".*")) if p.exists()]
    for path in visible:
        if path.name not in PRIVATE:
            binds += ["--ro-bind", str(path), str(path)]
    for place in {Path(program).parent, Path(program).resolve().parent}:
        if place.is_relative_to(home) and not _already_visible(place, home):
            binds += ["--ro-bind", str(place), str(place)]
    for name in PRIVATE:
        if "/" in name:
            binds += _hide(home / name)
    return binds


def _program_binds(program: Path, writable: Iterable[Path]) -> list[str]:
    """Program installed in a folder that the agent writes, as Kimi Code is.

    It stays there when another folder takes the place of this one, and the agent cannot change it.
    """
    binds = []
    for path in dict.fromkeys((program, program.resolve())):
        for folder in writable:
            if path.is_relative_to(folder):
                shown = path if path.parent == folder else path.parent
                binds += ["--ro-bind", str(shown), str(shown)]
    return binds


def confined(
    command: list[str],
    *,
    hidden: Iterable[Path],
    writable: Iterable[Path],
    socket: Path | None,
    home: Path | None = None,
    kept_in: Mapping[Path, Path] | None = None,
    shown: Mapping[str, Path] | None = None,
) -> list[str]:
    """Command that starts an agent in the sandbox. `command[0]` is an absolute path.

    `kept_in` gives the folder that the agent finds in the place of one of its `writable` folders.
    `shown` gives the files to show, by their path in the sandbox.
    """
    home = home or Path.home()
    hidden, writable = list(hidden), list(writable)
    line = [bubblewrap(), "--unshare-pid", "--unshare-ipc", "--unshare-uts", "--die-with-parent"]
    line += ["--new-session", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
    # no session bus, no container socket: they would allow commands outside the sandbox
    line += ["--tmpfs", "/run"]
    for folder in ("/run/systemd/resolve", "/run/resolvconf", "/run/NetworkManager"):
        line += ["--ro-bind-try", folder, folder]
    for folder in MASKED:
        line += ["--tmpfs", folder] if Path(folder).is_dir() else []
    line += _home_binds(home, command[0])
    for path in hidden:
        line += _hide(path)
    masked = [home, *hidden, *map(Path, MASKED)]
    for prefix in map(Path, python_prefixes()):
        if any(map(prefix.is_relative_to, masked)) and not _already_visible(prefix, home):
            line += ["--ro-bind", str(prefix), str(prefix)]
    for path in writable:
        source = (kept_in or {}).get(path, path)
        path.mkdir(parents=True, exist_ok=True)
        source.mkdir(parents=True, exist_ok=True)
        line += ["--bind", str(source), str(path)]
    line += _program_binds(Path(command[0]), writable)
    if socket is not None:
        line += ["--bind", str(socket), INNER_SOCKET, "--ro-bind", str(BRIDGE), INNER_BRIDGE]
    line += ["--dir", INNER_DIR]
    for inner, source in (shown or {}).items():
        line += ["--ro-bind", str(source), inner]
    return [*line, "--chdir", INNER_DIR, *command]


def tool_arguments(project_root: str, gate: str = "", patience: float = USER_SECONDS) -> list[str]:
    """Arguments that make Python the tool server of a project."""
    program = ["-m", "t4science.mcp_server", "--project", project_root]
    return [*program, "--gate", gate, "--patience", str(patience)] if gate else program


@asynccontextmanager
async def tool_socket(
    project_root: str, gate: str = "", patience: float = USER_SECONDS
) -> AsyncIterator[Path]:
    """Unix socket where each connection gets a tool server of the project."""

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            *tool_arguments(project_root, gate, patience),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        if process.stdin is None or process.stdout is None:
            raise RuntimeError("The streams of the subprocess are missing")
        try:
            await asyncio.gather(_copy(reader, process.stdin), _copy(process.stdout, writer))
        finally:
            if process.returncode is None:
                with suppress(ProcessLookupError):
                    process.terminate()
                await process.wait()

    with tempfile.TemporaryDirectory(prefix="t4-") as folder:
        path = Path(folder, "tools.sock")
        tasks: set[asyncio.Task[None]] = set()

        def accept(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            task = asyncio.create_task(serve(reader, writer))
            tasks.add(task)
            task.add_done_callback(tasks.discard)

        server = await asyncio.start_unix_server(accept, path=path)
        os.chmod(path, 0o600)
        try:
            yield path
        finally:
            server.close()
            for task in list(tasks):
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


async def _copy(source: asyncio.StreamReader, target: asyncio.StreamWriter) -> None:
    with suppress(ConnectionError):
        while data := await source.read(65536):
            target.write(data)
            await target.drain()
    with suppress(ConnectionError, RuntimeError):
        target.close()
