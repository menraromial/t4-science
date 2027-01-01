"""Tectonic, a small LaTeX that the application downloads when the user has none.

It fetches the packages of a document the first time they are used, and keeps them.
"""

from __future__ import annotations

import platform
import shutil
import tarfile
from pathlib import Path
from typing import Any, Final

import httpx

from t4science.downloads import Download, Remote
from t4science.errors import InvalidInputError
from t4science.latex import compiler

VERSION: Final = "0.17.0"
SOURCE: Final = (
    "https://github.com/tectonic-typesetting/tectonic/releases/download/"
    f"tectonic%40{VERSION}/tectonic-{VERSION}"
)
BUILDS: Final = {
    "x86_64": Remote(
        f"{SOURCE}-x86_64-unknown-linux-musl.tar.gz",
        10_151_914,
        "8533d07f9ccbd7a65824b9e0459041bca34af1eb33daba48f59215593753a3b7",
    ),
    "aarch64": Remote(
        f"{SOURCE}-aarch64-unknown-linux-musl.tar.gz",
        9_926_834,
        "b10954a95404f3ab2328d2fa59a5ebab8e657f893fab096f98be8db7c0c979b8",
    ),
}


class Tectonic:
    """The copy of the application."""

    def __init__(self, folder: Path, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.path = folder / "tectonic"
        self._download = Download(transport)

    def installed(self) -> bool:
        return self.path.is_file()

    def state(self) -> dict[str, Any] | None:
        """None when there is no Tectonic for the processor of this machine."""
        build = BUILDS.get(platform.machine())
        if build is None:
            return None
        return {
            "version": VERSION,
            "size": build.size,
            "installed": self.installed(),
            "download": self._download.progress or None,
        }

    def download(self) -> None:
        build = BUILDS.get(platform.machine())
        if build is None:
            raise InvalidInputError("There is no Tectonic for this processor.")
        if not self.installed():
            self._download.start("tectonic", build, self.path, _extract)

    async def cancel(self) -> None:
        await self._download.cancel()

    def delete(self) -> None:
        """Delete it, with the packages it has fetched."""
        self.path.unlink(missing_ok=True)
        shutil.rmtree(compiler.cache_folder() / "tectonic", ignore_errors=True)


def _extract(archive: Path, path: Path) -> None:
    with tarfile.open(archive) as bundle:
        program = bundle.extractfile("tectonic")
        if program is None:
            raise InvalidInputError("The downloaded file is damaged.")
        written = path.with_name(f"{path.name}.new")
        with written.open("wb") as stream:
            shutil.copyfileobj(program, stream)
    written.chmod(0o755)
    written.replace(path)
