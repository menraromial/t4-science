"""Sign-in of OpenRouter, which gives a key to the application after the agreement of the user.

Protocol: https://openrouter.ai/docs/guides/overview/auth/oauth (PKCE, no registration).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import html
import secrets
from collections.abc import Callable
from contextlib import suppress
from typing import Final
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from t4science.errors import InvalidInputError

HOST: Final = "openrouter.ai"
SIGN_IN_URL: Final = "https://openrouter.ai/auth"
KEY_URL: Final = "https://openrouter.ai/api/v1/auth/keys"
CALLBACK: Final = "/callback"
READ_SECONDS: Final = 10


async def sign_in(show: Callable[[str], None], farewell: str) -> str:
    """Key of the user. `show` opens the page, `farewell` is what the page says at the end."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    state = secrets.token_urlsafe(24)
    answer: asyncio.Future[dict[str, str]] = asyncio.get_running_loop().create_future()

    async def receive(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(TimeoutError, ConnectionError, ValueError, asyncio.IncompleteReadError):
            async with asyncio.timeout(READ_SECONDS):
                request = (await reader.readuntil(b"\r\n\r\n")).decode("latin-1")
            method, target, _ = request.split("\r\n", 1)[0].split(" ")
            address = urlsplit(target)
            given = {name: values[0] for name, values in parse_qs(address.query).items()}
            expected = (
                method == "GET"
                and address.path == CALLBACK
                and hmac.compare_digest(given.get("state", "").encode(), state.encode())
            )
            writer.write(_page(farewell) if expected else _NOTHING)
            await writer.drain()
            if expected and not answer.done():
                answer.set_result(given)
        writer.close()

    server = await asyncio.start_server(receive, "127.0.0.1", 0)
    async with server:
        port = server.sockets[0].getsockname()[1]
        query = {
            "callback_url": f"http://localhost:{port}{CALLBACK}",
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
            "code_challenge_method": "S256",
            "state": state,
            "key_label": "T4 Science",
        }
        show(f"{SIGN_IN_URL}?{urlencode(query)}")
        given = await answer
    if "code" not in given:
        detail = given.get("error_description") or given.get("error") or "no code"
        raise InvalidInputError("{name} answered: {detail}", name="OpenRouter", detail=detail[:300])
    return await _key(given["code"], verifier)


async def _key(code: str, verifier: str) -> str:
    body = {"code": code, "code_verifier": verifier, "code_challenge_method": "S256"}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(KEY_URL, json=body)
        found = response.json()
        key = found.get("key") if isinstance(found, dict) else None
    except (httpx.HTTPError, ValueError) as error:
        raise InvalidInputError(
            "Cannot reach {url}: {detail}", url=KEY_URL, detail=str(error) or type(error).__name__
        ) from error
    if not response.is_success or not isinstance(key, str) or not key:
        raise InvalidInputError(
            "{name} answered: {detail}", name="OpenRouter", detail=response.status_code
        )
    return key


def _answer(status: str, text: str) -> bytes:
    body = text.encode()
    head = (
        f"HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\n"
        f"Content-Length: {len(body)}\r\nCache-Control: no-store\r\n"
        "Referrer-Policy: no-referrer\r\nConnection: close\r\n\r\n"
    )
    return head.encode() + body


_NOTHING: Final = _answer("404 Not Found", "")


def _page(text: str) -> bytes:
    style = (
        "body{font:17px system-ui;display:grid;place-items:center;min-height:90vh;margin:0 24px}"
    )
    return _answer(
        "200 OK",
        '<!doctype html><meta charset="utf-8"><meta name="color-scheme" content="light dark">'
        f"<title>T4 Science</title><style>{style}</style><p>{html.escape(text)}</p>",
    )
