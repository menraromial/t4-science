"""Speech to text for the message box: on this machine with Whisper, or through a provider."""

from __future__ import annotations

import asyncio
import hashlib
import io
import os
import wave
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import httpx
import numpy as np

from t4science.errors import BusyError, InvalidInputError, T4Error

RATE: Final = 16_000
MAX_SECONDS: Final = 600
MAX_BYTES: Final = MAX_SECONDS * RATE * 2 + 1000
QUIET: Final = 0.003  # amplitude under which a recording holds no voice
IDLE_SECONDS: Final = 600
SOURCE: Final = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main"
TIMEOUT: Final = httpx.Timeout(20, read=300)


@dataclass(frozen=True)
class SpeechModel:
    """A model to download. Each one understands about a hundred languages."""

    file: str
    size: int
    sha256: str


MODELS: Final = {
    "base": SpeechModel(
        "ggml-base-q5_1.bin",
        59_707_625,
        "422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898",
    ),
    "small": SpeechModel(
        "ggml-small-q5_1.bin",
        190_085_487,
        "ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb",
    ),
    "large": SpeechModel(
        "ggml-large-v3-turbo-q5_0.bin",
        574_041_195,
        "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2",
    ),
}


def read_wav(data: bytes) -> np.ndarray[Any, np.dtype[np.float32]]:
    """Samples of a recording made by the interface (16 kHz, one channel, 16 bits)."""
    try:
        with wave.open(io.BytesIO(data)) as sound:
            if (sound.getframerate(), sound.getnchannels(), sound.getsampwidth()) != (RATE, 1, 2):
                raise InvalidInputError("This recording cannot be read.")
            frames = sound.readframes(MAX_SECONDS * RATE)
    except (wave.Error, EOFError) as error:
        raise InvalidInputError("This recording cannot be read.") from error
    samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768
    if samples.size < RATE // 4 or float(np.sqrt(np.mean(samples**2))) < QUIET:
        raise InvalidInputError("Nothing was heard. Check your microphone.")
    return samples


class Transcriber:
    """Keeps the speech models of this machine, and the one in memory."""

    def __init__(self, folder: Path, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._folder = folder
        self._transport = transport
        self._download: asyncio.Task[None] | None = None
        self._progress: dict[str, Any] = {}
        self._loaded: tuple[str, Any] | None = None
        self._busy = asyncio.Lock()
        self._idle: asyncio.TimerHandle | None = None

    # --- models -------------------------------------------------------------

    def _path(self, model: str) -> Path:
        return self._folder / MODELS[model].file

    def installed(self, model: str) -> bool:
        return model in MODELS and self._path(model).is_file()

    def state(self) -> dict[str, Any]:
        """Models and progress of the download."""
        models = [
            {"id": name, "size": model.size, "installed": self.installed(name)}
            for name, model in MODELS.items()
        ]
        return {"models": models, "download": self._progress or None}

    def download(self, model: str) -> None:
        """Start a download. Its progress is read in `state`."""
        if model not in MODELS:
            raise InvalidInputError("Unknown model. Models: {names}", names=", ".join(MODELS))
        if self._download is not None and not self._download.done():
            raise BusyError("A download is already running.")
        if not self.installed(model):
            self._progress = {"model": model, "received": 0, "size": MODELS[model].size}
            self._download = asyncio.create_task(self._fetch(model))

    async def cancel(self) -> None:
        """Stop the download."""
        if self._download is not None:
            self._download.cancel()
            with suppress(asyncio.CancelledError):
                await self._download

    def delete(self, model: str) -> None:
        if self._loaded is not None and self._loaded[0] == model:
            self._loaded = None
        if model in MODELS:
            self._path(model).unlink(missing_ok=True)

    async def _fetch(self, model: str) -> None:
        wanted = MODELS[model]
        self._folder.mkdir(parents=True, exist_ok=True)
        part = self._path(model).with_suffix(".part")
        digest = hashlib.sha256()
        error = ""
        try:
            async with (
                httpx.AsyncClient(
                    timeout=TIMEOUT, follow_redirects=True, transport=self._transport
                ) as client,
                client.stream("GET", f"{SOURCE}/{wanted.file}") as response,
            ):
                response.raise_for_status()
                with part.open("wb") as stream:
                    async for chunk in response.aiter_bytes(1 << 20):
                        stream.write(chunk)
                        digest.update(chunk)
                        self._progress["received"] += len(chunk)
            if digest.hexdigest() != wanted.sha256:
                error = "The downloaded file is damaged."
            else:
                part.replace(self._path(model))
        except (httpx.HTTPError, OSError) as problem:
            error = str(problem) or type(problem).__name__
        finally:
            part.unlink(missing_ok=True)
            self._progress = {"model": model, "error": error} if error else {}

    # --- transcription ------------------------------------------------------

    async def local(self, sound: bytes, model: str, language: str) -> str:
        """Text of a recording. The sound does not leave the machine."""
        if not self.installed(model):
            raise InvalidInputError("Download a speech model in the settings first.")
        samples = read_wav(sound)
        async with self._busy:
            if self._idle is not None:
                self._idle.cancel()
            try:
                return await asyncio.to_thread(self._transcribe, model, samples, language)
            finally:
                self._idle = asyncio.get_running_loop().call_later(IDLE_SECONDS, self._free)

    def _transcribe(self, model: str, samples: Any, language: str) -> str:
        from pywhispercpp.model import Model  # slow to import, and only used here

        if self._loaded is None or self._loaded[0] != model:
            threads = max(1, min(8, (os.cpu_count() or 2) // 2))
            try:
                engine = Model(
                    str(self._path(model)),
                    redirect_whispercpp_logs_to=None,
                    n_threads=threads,
                    print_progress=False,
                    print_timestamps=False,
                )
            except (RuntimeError, ValueError, OSError) as error:
                raise T4Error("The speech model cannot be loaded.") from error
            self._loaded = (model, engine)
        spoken = "" if language == "auto" else language
        segments = self._loaded[1].transcribe(samples, language=spoken)
        return " ".join(s.text.strip() for s in segments).strip()

    def _free(self) -> None:
        self._loaded = None

    async def remote(
        self, sound: bytes, base_url: str, api_key: str, model: str, language: str, name: str
    ) -> str:
        """Text of a recording sent to an API compatible with OpenAI."""
        read_wav(sound)
        fields = {"model": model} | ({} if language == "auto" else {"language": language})
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        files = {"file": ("voice.wav", sound, "audio/wav")}
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT, transport=self._transport) as client:
                response = await client.post(
                    f"{base_url}/audio/transcriptions", data=fields, files=files, headers=headers
                )
            if response.status_code != httpx.codes.OK:
                raise InvalidInputError(
                    "{name} answered: {detail}",
                    name=name,
                    detail=f"HTTP {response.status_code} {response.text.strip()[:300]}",
                )
            return str(response.json()["text"]).strip()
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise InvalidInputError(
                "Cannot reach {url}: {detail}", url=base_url, detail=str(error)
            ) from error

    async def close(self) -> None:
        await self.cancel()
        if self._idle is not None:
            self._idle.cancel()
        self._loaded = None
