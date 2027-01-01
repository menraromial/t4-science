"""Recordings, speech models and transcription through a provider."""

from __future__ import annotations

import asyncio
import hashlib
import io
import wave
from pathlib import Path

import httpx
import numpy as np
import pytest

from t4science import voice
from t4science.errors import InvalidInputError
from t4science.voice import RATE, SpeechModel, Transcriber, read_wav


def _wav(amplitude: float, rate: int = RATE) -> bytes:
    wave_form = amplitude * np.sin(np.arange(rate) / 10)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(rate)
        sound.writeframes((wave_form * 32767).astype("<i2").tobytes())
    return buffer.getvalue()


def test_recordings_are_checked() -> None:
    assert read_wav(_wav(0.5)).shape == (RATE,)
    with pytest.raises(InvalidInputError, match="Nothing was heard"):
        read_wav(_wav(0))
    for bad in (_wav(0.5, 44_100), b"not a sound", b""):
        with pytest.raises(InvalidInputError, match="cannot be read"):
            read_wav(bad)


def _download(folder: Path, monkeypatch: pytest.MonkeyPatch, sent: bytes) -> Transcriber:
    model = SpeechModel("m.bin", 5, hashlib.sha256(b"model").hexdigest())
    monkeypatch.setattr(voice, "MODELS", {"small": model})
    found = Transcriber(folder, httpx.MockTransport(lambda _: httpx.Response(200, content=sent)))

    async def scenario() -> None:
        found.download("small")
        while (found.state()["download"] or {}).get("received") is not None:
            await asyncio.sleep(0.01)

    asyncio.run(scenario())
    return found


def test_model_is_downloaded_then_deleted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    found = _download(tmp_path, monkeypatch, b"model")

    assert found.installed("small")
    assert found.state()["download"] is None
    found.delete("small")
    assert list(tmp_path.iterdir()) == []


def test_damaged_model_is_not_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    found = _download(tmp_path, monkeypatch, b"other")

    assert not found.installed("small")
    assert "damaged" in found.state()["download"]["error"]
    with pytest.raises(InvalidInputError, match="Download a speech model"):
        asyncio.run(found.local(_wav(0.5), "small", "auto"))


def test_recording_can_go_to_a_provider(tmp_path: Path) -> None:
    received: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(request)
        return httpx.Response(200, json={"text": " Plot the energy. "})

    found = Transcriber(tmp_path, httpx.MockTransport(handler))

    text = asyncio.run(found.remote(_wav(0.5), "http://x/v1", "key", "whisper-1", "fr", "Lab"))

    assert text == "Plot the energy."
    assert str(received[0].url) == "http://x/v1/audio/transcriptions"
    assert received[0].headers["authorization"] == "Bearer key"
    body = received[0].read()
    assert b"whisper-1" in body
    assert b'name="language"' in body
