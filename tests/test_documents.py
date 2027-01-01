"""Text of the documents and of the web pages."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import httpx
import matplotlib as mpl
import pytest
from PIL import Image

from t4science import web
from t4science.data import documents, office, reader
from t4science.errors import InvalidInputError

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages


@pytest.fixture(scope="module")
def article() -> bytes:
    """A PDF of three pages, the second of which is a scan: it holds no text."""
    buffer = io.BytesIO()
    with PdfPages(buffer) as pdf:
        for text in ("Energy of the scheduler", "", "Results: 42 joules"):
            figure = plt.figure(figsize=(4, 3))
            figure.text(0.1, 0.5, text)
            pdf.savefig(figure)
            plt.close(figure)
    return buffer.getvalue()


def test_a_pdf_is_read_page_by_page(article: bytes, tmp_path: Path) -> None:
    path = tmp_path / "article.pdf"
    path.write_bytes(article)

    reading = documents.read(documents.pdf_pages(path), 2)

    assert reading.for_agent() == {
        "pages": 3,
        "read": "2-3",
        "text": "[page 2]\n\n\n[page 3]\nResults: 42 joules",
        "pages_without_text": [2],
    }
    assert documents.pdf_image(path, 1).png.startswith(b"\x89PNG")
    with pytest.raises(InvalidInputError, match="3 pages"):
        documents.pdf_image(path, 4)
    with pytest.raises(InvalidInputError, match="cannot be read"):
        documents.pdf_pages(b"%PDF-1.7 cut")
    with reader.open_text(path) as stream:
        assert "42 joules" in stream.read()


def test_a_long_text_is_read_in_several_answers() -> None:
    text = "".join(f"line {n}\n" for n in range(9000))

    pages = documents.text_pages(text)
    parts, page = [], 1
    while page:
        answer = documents.read(pages, page).for_agent()
        assert len(str(answer["text"])) <= documents.ANSWER_CHARS + 200
        parts.append(answer["read"])
        page = int(str(answer.get("next_page", 0)))

    assert "".join(pages) == text
    assert all(p.endswith("\n") for p in pages)
    assert len(parts) > 2
    with pytest.raises(InvalidInputError):
        documents.read(pages, len(pages) + 1)


# --- web --------------------------------------------------------------------------

HTML = """<html><head><title>The  title</title><style>p {}</style></head><body>
<nav><a href="/menu">Menu</a></nav>
<h2>Method</h2><p>We measure <b>energy</b>
 per <a href="paper.pdf#page=2">request</a>.</p>
<math alttext="E=mc^2"><mi>E</mi></math>
<ul><li>one</li><li><a href="javascript:x()">two</a></li></ul>
<script>secret()</script></body></html>"""


@pytest.fixture
def servers(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Simulated name service."""
    known = {"site.test": "93.184.215.14", "inside.test": "192.168.1.10"}

    def getaddrinfo(host: str, port: int, **_: object) -> list[object]:
        ip = known.get(host, host)
        return [(2, 1, 6, "", (ip, port))]

    monkeypatch.setattr(web.socket, "getaddrinfo", getaddrinfo)
    return known


def test_a_web_page_gives_its_text_and_links(servers: dict[str, str]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == servers["site.test"]
        assert request.headers["host"] == "site.test"
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/a/page"})
        return httpx.Response(200, html=HTML)

    page = web.fetch("https://site.test/old#top", httpx.MockTransport(handler))

    assert (page.address, page.title) == ("https://site.test/a/page", "The  title")
    text = page.pages[0]
    assert "## Method" in text
    assert "We measure energy\nper request." in text
    assert "$E=mc^2$" in text
    assert "- one" in text
    assert not any(word in text for word in ("Menu", "secret", "p {}"))
    assert page.links == [("request", "https://site.test/a/paper.pdf")]


def test_an_online_pdf_is_read(servers: dict[str, str], article: bytes) -> None:
    answer = httpx.Response(200, content=article, headers={"content-type": "application/pdf"})
    page = web.fetch("https://site.test/x", httpx.MockTransport(lambda _: answer))
    assert page.pages == ["Energy of the scheduler", "", "Results: 42 joules"]


@pytest.mark.parametrize(
    "address",
    [
        "http://127.0.0.1/",
        "http://169.254.169.254/latest/meta-data",
        "https://inside.test/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "https://site.test:4747/",
        "https://user:word@site.test/",
        "file:///etc/passwd",
        "https://site.test/inside",
    ],
)
def test_only_the_public_web_is_read(servers: dict[str, str], address: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/inside", "this address must not be reached"
        return httpx.Response(302, headers={"location": "http://inside.test/admin"})

    with pytest.raises(InvalidInputError, match=r"public web|not valid"):
        web.fetch(address, httpx.MockTransport(handler))


def test_a_picture_of_the_web_is_shown(servers: dict[str, str]) -> None:
    buffer = io.BytesIO()
    Image.new("RGB", (3000, 1500), "red").save(buffer, format="JPEG")
    html = '<title>Guide</title><p>Good</p><img src="/good.jpg" alt="A good figure"><img alt="x">'
    answers = {
        "/good.jpg": httpx.Response(
            200, headers={"content-type": "image/jpeg"}, content=buffer.getvalue()
        ),
        "/": httpx.Response(200, headers={"content-type": "text/html"}, text=html),
    }
    transport = httpx.MockTransport(lambda request: answers[request.url.path])

    page = web.fetch("https://site.test/", transport)
    assert page.images == [("A good figure", "https://site.test/good.jpg")]
    shown = documents.picture(web.fetch(page.images[0][1], transport).content)
    assert Image.open(io.BytesIO(shown.png)).size == (1600, 800)
    with pytest.raises(InvalidInputError, match="cannot be read"):
        documents.picture(b"<svg/>")


def test_failures_of_a_site_are_explained(servers: dict[str, str]) -> None:
    def fetch(**answer: object) -> None:
        response = httpx.Response(**answer)  # type: ignore[arg-type]
        web.fetch("https://site.test/", httpx.MockTransport(lambda _: response))

    with pytest.raises(InvalidInputError, match="HTTP 404"):
        fetch(status_code=404)
    with pytest.raises(InvalidInputError, match="audio/ogg"):
        fetch(status_code=200, headers={"content-type": "audio/ogg"}, content=b"x")
    with pytest.raises(InvalidInputError, match="without end"):
        fetch(status_code=302, headers={"location": "/"})


def test_addresses_are_found_in_a_sentence() -> None:
    text = "See https://a.org/x_(y), (https://b.org/z) and https://C.org/?q=1."
    assert web.addresses(text) == ["https://a.org/x_(y)", "https://b.org/z", "https://C.org/?q=1"]
    assert web.same("http://A.org/x/#part") == web.same("https://a.org/x")


# --- what a figure looks like -----------------------------------------------------


@pytest.fixture(scope="module")
def figure() -> dict[str, bytes]:
    """A figure whose colours, sizes and lines are known, as a PDF and a picture."""
    made = {}
    with mpl.rc_context({"pdf.fonttype": 42, "font.family": "DejaVu Sans", "font.size": 7}):
        drawn, axes = plt.subplots(figsize=(4, 2))
        axes.plot([1, 2, 3], [1, 3, 2], color="#0072b2", lw=1.7)
        axes.plot([1, 2, 3], [2, 1, 2], color="#d55e00", lw=2.3)
        axes.grid(color="#dddddd", lw=0.5)
        axes.set_xlabel("Load", fontsize=9)
        drawn.subplots_adjust(bottom=0.25)
        for kind in ("pdf", "png"):
            buffer = io.BytesIO()
            drawn.savefig(buffer, format=kind, dpi=200)
            made[kind] = buffer.getvalue()
        plt.close(drawn)
    return made


def test_the_look_of_a_figure_is_measured(figure: dict[str, bytes]) -> None:
    look = documents.pdf_image(figure["pdf"], 1).look
    assert look["size_mm"] == [101.6, 50.8]
    sizes = {(f["font"], f["pt"]) for f in look["fonts"]}
    assert sizes == {("DejaVuSans", 7.0), ("DejaVuSans", 9.0)}
    lines = {(line["colour"], line["pt"]) for line in look["lines"]}
    assert lines >= {("#0072b2", 1.7), ("#d55e00", 2.3)}

    for found in (look, documents.picture(figure["png"]).look):
        colours = {c["colour"]: c.get("tint_of") for c in found["colours"]}
        plain = [colour for colour, source in colours.items() if source is None]
        assert plain[0] == "#ffffff"
        assert sorted(plain[1:]) == ["#000000", "#0072b2", "#d55e00"]
        assert colours["#dddddd"] == "#000000"  # the grid


def test_a_part_of_a_page_is_shown_larger(figure: dict[str, bytes]) -> None:
    corner = documents.pdf_image(figure["pdf"], 1, (0, 0.8, 1, 1))
    assert corner.look["size_mm"] == [101.6, 10.2]
    assert not [line for line in corner.look["lines"] if line["pt"] > 1]
    assert ("DejaVuSans", 9.0) in {(f["font"], f["pt"]) for f in corner.look["fonts"]}
    half = documents.picture(figure["png"], (0, 0, 0.5, 1))
    assert half.look["size_px"] == [400, 400]
    with pytest.raises(InvalidInputError, match="left, top"):
        documents.checked_area([0.5, 0, 0.2, 1])


def test_word_and_powerpoint_files_are_read(figure: dict[str, bytes], tmp_path: Path) -> None:
    name = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "<w:p><w:r><w:t>Use a </w:t></w:r><w:r><w:t>7 pt font.</w:t></w:r></w:p><w:p/>"
    word = tmp_path / "guide.docx"
    with zipfile.ZipFile(word, "w") as archive:
        archive.writestr("word/document.xml", f'<w:document xmlns:w="{name}">{body}</w:document>')
        archive.writestr("word/media/image1.png", figure["png"])
    assert office.text(word) == ["Use a 7 pt font."]
    shown = documents.file_image(word, 1).look
    assert (shown["pictures"], shown["size_px"]) == (1, [800, 400])
    with pytest.raises(InvalidInputError, match="1 pictures"):
        documents.file_image(word, 2)

    slides = tmp_path / "talk.pptx"
    with zipfile.ZipFile(slides, "w") as archive:
        archive.writestr("ppt/presentation.xml", "<p/>")
        for number in (10, 2, 1):
            part = f'<s xmlns:a="a"><a:p><a:t>{number}</a:t></a:p></s>'
            archive.writestr(f"ppt/slides/slide{number}.xml", part)
    assert office.text(slides) == ["1", "2", "10"]

    with zipfile.ZipFile(word, "w") as archive:
        archive.writestr("word/document.xml", '<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')
    with pytest.raises(InvalidInputError, match="cannot be read"):
        office.text(word)
