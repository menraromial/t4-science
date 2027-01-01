"""Reads a page of the web: HTML, PDF, plain text or picture.

Only public addresses are reached. The name of a server is resolved once and the connection goes to
that address, so that a page can lead neither to this machine nor to its local network.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Final
from urllib.parse import urldefrag, urljoin, urlsplit

import httpx

from t4science import __version__
from t4science.data.documents import pdf_pages, text_pages
from t4science.errors import InvalidInputError

MAX_BYTES: Final = 30_000_000
MAX_REDIRECTS: Final = 6
MAX_LINKS: Final = 80
MAX_IMAGES: Final = 30
TIMEOUT: Final = httpx.Timeout(20, connect=10)
ADDRESS: Final = re.compile(r"https?://[^\s<>\"'`|\\^{}\[\]«»“”]+")
HEADERS: Final = {
    "User-Agent": f"T4-Science/{__version__}",
    "Accept": "text/html, application/pdf, image/*, text/*;q=0.9, */*;q=0.1",
}
REDIRECTS: Final = {301, 302, 303, 307, 308}


@dataclass(frozen=True)
class Page:
    """Content of an address."""

    address: str
    title: str
    pages: list[str]
    links: list[tuple[str, str]] = field(default_factory=list)
    images: list[tuple[str, str]] = field(default_factory=list)
    content: bytes = b""  # of a PDF or a picture, to show it


def addresses(text: str) -> list[str]:
    """Web addresses written in a text, without the punctuation of the sentence."""
    found = []
    for raw in ADDRESS.findall(text):
        address = raw.rstrip(".,;:!?*_")
        while address.endswith(")") and address.count(")") > address.count("("):
            address = address[:-1].rstrip(".,;:!?*_")
        found.append(address)
    return found


def same(address: str) -> str:
    """Form under which two writings of an address are compared."""
    parts = urlsplit(urldefrag(address.strip()).url)
    query = f"?{parts.query}" if parts.query else ""
    return f"{(parts.hostname or '').lower()}{parts.path.rstrip('/')}{query}"


def checked(address: str) -> str:
    """Address that can be read, or an error."""
    try:
        parts = urlsplit(address.strip())
        valid = parts.scheme in {"http", "https"} and bool(parts.hostname)
        valid = valid and parts.username is None and parts.port in {None, 80, 443}
    except ValueError:
        valid = False
    if not valid:
        raise InvalidInputError("This web address is not valid: {url}", url=address[:300])
    return urldefrag(address.strip()).url


def _public_address(host: str, port: int) -> str:
    """IP address of a server. Those of this machine and of a local network are refused."""
    try:
        found = {str(i[4][0]) for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError) as error:
        raise InvalidInputError("This server cannot be found: {host}", host=host) from error
    parsed = [ipaddress.ip_address(ip.partition("%")[0]) for ip in found]
    if any(not ip.is_global or ip.is_multicast for ip in parsed):
        raise InvalidInputError("This address is not on the public web: {host}", host=host)
    return str(min(parsed, key=lambda ip: ip.version))


def _get(client: httpx.Client, address: str) -> httpx.Response:
    """One exchange, with the address that was checked."""
    url = httpx.URL(address)
    port = url.port or (443 if url.scheme == "https" else 80)
    direct = url.copy_with(host=_public_address(url.host, port))
    request = client.build_request(
        "GET",
        direct,
        headers=HEADERS | {"Host": url.netloc.decode()},
        extensions={"sni_hostname": url.raw_host.decode()},
    )
    return client.send(request, stream=True)


def _body(response: httpx.Response) -> bytes:
    parts, size = [], 0
    for chunk in response.iter_bytes():
        size += len(chunk)
        if size > MAX_BYTES:
            raise InvalidInputError("This page is too large (30 MB at most).")
        parts.append(chunk)
    return b"".join(parts)


def fetch(address: str, transport: httpx.BaseTransport | None = None) -> Page:
    """Read a page, after its redirections."""
    address = checked(address)
    try:
        with httpx.Client(timeout=TIMEOUT, transport=transport, trust_env=False) as client:
            for _ in range(MAX_REDIRECTS):
                response = _get(client, address)
                try:
                    target = response.headers.get("location")
                    if response.status_code in REDIRECTS and target:
                        address = checked(urljoin(address, target))
                        continue
                    if response.status_code != httpx.codes.OK:
                        raise InvalidInputError(
                            "{host} answered: {detail}",
                            host=urlsplit(address).hostname,
                            detail=f"HTTP {response.status_code}",
                        )
                    kind = response.headers.get("content-type", "").partition(";")[0].strip()
                    return _page(address, kind.lower(), _body(response), response.charset_encoding)
                finally:
                    response.close()
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        detail = str(error) or type(error).__name__
        raise InvalidInputError(
            "Cannot reach {url}: {detail}", url=address[:300], detail=detail
        ) from error
    raise InvalidInputError("This address leads from one page to another without end.")


def _page(address: str, kind: str, body: bytes, charset: str | None) -> Page:
    if body.startswith(b"%PDF-"):
        return Page(address, "", pdf_pages(body), content=body)
    if kind.startswith("image/") and kind != "image/svg+xml":
        return Page(address, "", ["[picture: show it with view_page]"], content=body)
    if kind in {"text/html", "application/xhtml+xml", ""}:
        found = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4096], re.I)
        reader = _Reader(address)
        reader.feed(_decoded(body, charset or (found.group(1).decode() if found else None)))
        reader.close()
        return Page(address, reader.title, text_pages(reader.text()), reader.links, reader.images)
    if kind.startswith("text/") or re.search(r"[/+](json|xml|yaml|x-yaml|x-tex)$", kind):
        return Page(address, "", text_pages(_decoded(body, charset)))
    raise InvalidInputError("This page holds no text ({kind}).", kind=kind)


def _decoded(body: bytes, charset: str | None) -> str:
    try:
        return body.decode(charset or "utf-8", errors="replace")
    except LookupError:
        return body.decode(errors="replace")


class _Reader(HTMLParser):
    """Text of an HTML page, without its menus, with its links."""

    SKIPPED: Final = {"script", "style", "noscript", "template", "svg", "nav", "footer", "form"}
    BLOCKS: Final = {
        *("p", "div", "section", "article", "main", "header", "ul", "ol", "table", "tr", "br"),
        *("pre", "blockquote", "figure", "figcaption", "dl", "dt", "dd", "hr"),
    }

    def __init__(self, address: str) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.links: list[tuple[str, str]] = []
        self.images: list[tuple[str, str]] = []
        self._address = address
        self._parts: list[str] = []
        self._skipped: list[str] = []
        self._in_title = False
        self._link: tuple[str, int] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = dict(attrs)
        if tag == "base" and given.get("href"):
            self._address = urljoin(self._address, str(given["href"]))
        if tag in self.SKIPPED:
            self._skipped.append(tag)
        elif self._skipped:
            return
        elif tag == "title":
            self._in_title = True
        elif re.fullmatch(r"h[1-6]", tag):
            self._parts.append(f"\n\n{'#' * int(tag[1])} ")
        elif tag == "li":
            self._parts.append("\n- ")
        elif tag in {"td", "th"}:
            self._parts.append(" | ")
        elif tag in self.BLOCKS:
            self._parts.append("\n")
        elif tag == "math" and given.get("alttext"):
            self._parts.append(f" ${given['alttext']}$ ")
            self._skipped.append("math")
        elif tag == "img" and given.get("src"):
            alt = " ".join((given.get("alt") or "").split())
            self._add(self.images, str(given["src"]), alt or "picture", MAX_IMAGES)
        elif tag == "a" and given.get("href"):
            self._link = (str(given["href"]), len(self._parts))

    def handle_endtag(self, tag: str) -> None:
        if tag in self._skipped:
            # an unclosed tag inside ends with the one around it
            del self._skipped[self._skipped.index(tag) :]
        elif self._skipped:
            return
        elif tag == "title":
            self._in_title = False
        elif tag == "a" and self._link is not None:
            href, start = self._link
            self._link = None
            text = " ".join("".join(self._parts[start:]).split())
            self._add(self.links, href, text, MAX_LINKS)
        elif tag in self.BLOCKS or re.fullmatch(r"h[1-6]", tag):
            self._parts.append("\n")

    def _add(self, found: list[tuple[str, str]], href: str, text: str, limit: int) -> None:
        try:
            address = checked(urljoin(self._address, href))
        except (InvalidInputError, ValueError):
            return
        if text and len(found) < limit and all(address != known for _, known in found):
            found.append((text[:120], address))

    def handle_data(self, data: str) -> None:
        if self._skipped:
            return
        if self._in_title:
            self.title = f"{self.title}{data}".strip()[:300]
        else:
            self._parts.append(re.sub(r"[ \t\r\f\v]*\n[ \t\r\f\v]*", "\n", data))

    def text(self) -> str:
        lines = (" ".join(line.split()) for line in "".join(self._parts).split("\n"))
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
