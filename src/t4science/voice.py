"""Speech to text for the message box: on this machine with Whisper, or through a provider."""

from __future__ import annotations

import asyncio
import io
import os
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import httpx

from t4science.downloads import TIMEOUT, Download, Remote
from t4science.errors import InvalidInputError, T4Error

if TYPE_CHECKING:
    import numpy as np

RATE: Final = 16_000
MAX_SECONDS: Final = 600
MAX_BYTES: Final = MAX_SECONDS * RATE * 2 + 1000
QUIET: Final = 0.003  # amplitude under which a recording holds no voice
IDLE_SECONDS: Final = 600
SOURCE: Final = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main"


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
    import numpy as np  # loaded by the first recording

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
        self._download = Download(transport)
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
        return {"models": models, "download": self._download.progress or None}

    def download(self, model: str) -> None:
        """Start a download. Its progress is read in `state`."""
        if model not in MODELS:
            raise InvalidInputError("Unknown model. Models: {names}", names=", ".join(MODELS))
        if not self.installed(model):
            wanted = MODELS[model]
            remote = Remote(f"{SOURCE}/{wanted.file}", wanted.size, wanted.sha256)
            self._download.start(model, remote, self._path(model), Path.replace)

    async def cancel(self) -> None:
        """Stop the download."""
        await self._download.cancel()

    def delete(self, model: str) -> None:
        if self._loaded is not None and self._loaded[0] == model:
            self._loaded = None
        if model in MODELS:
            self._path(model).unlink(missing_ok=True)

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
