"""Downloading covers in the background: one at a time, again after it failed, and keeping them."""

import io
import logging
import threading
import time
from concurrent.futures import Future
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from PIL import Image

from widgets.player import covers as module
from widgets.player.covers import ART_SIDE, KEEP, RETRY_S, Covers


class Worker:
    """Stands in for the worker thread: every download waits until the test has an answer."""

    def __init__(self) -> None:
        self.urls: list[str] = []  # of every download so far
        self.waiting: Future | None = None

    def submit(self, call, url: str) -> Future:
        assert self.waiting is None, "more than one at a time"
        self.urls.append(url)
        self.waiting = Future()
        return self.waiting

    def answer(self, cover: str) -> None:
        waiting, self.waiting = self.waiting, None
        waiting.set_result(cover)

    def fail(self) -> None:
        waiting, self.waiting = self.waiting, None
        waiting.set_exception(OSError("offline"))


@pytest.fixture
def worker() -> Worker:
    return Worker()


@pytest.fixture
def covers(worker: Worker) -> Covers:
    covers = Covers()
    covers.worker = worker
    return covers


def test_downloads_it_once(covers: Covers, worker: Worker):
    assert covers.get("a", now=0) is None
    assert covers.get("a", now=1) is None  # still on its way
    worker.answer("cover a")
    assert covers.get("a", now=2) == "cover a"
    assert covers.get("a", now=1000) == "cover a"
    assert worker.urls == ["a"]


def test_skipping_through_tracks_downloads_only_the_last_one(covers: Covers, worker: Worker):
    for url in ("a", "b", "c", "d"):
        assert covers.get(url, now=0) is None
    worker.answer("cover a")
    assert covers.get("d", now=0) is None
    worker.answer("cover d")
    assert covers.get("d", now=0) == "cover d"
    assert worker.urls == ["a", "d"]
    assert covers.get("a", now=0) == "cover a"  # it's here, so it's kept


def test_tries_again_later_and_says_so_once(
    covers: Covers, worker: Worker, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.WARNING)
    now = 0.0
    for _ in range(3):
        assert covers.get("a", now) is None
        worker.fail()
        assert covers.get("a", now + RETRY_S / 2) is None
        assert worker.waiting is None  # not yet
        assert covers.failed == "a"
        now += RETRY_S * 1.5
    assert worker.urls == ["a"] * 3
    assert [record.message for record in caplog.records] == ["could not fetch album art: offline"]

    covers.get("a", now)
    assert covers.failed == "a"  # as far as we know
    worker.answer("cover a")
    assert covers.get("a", now) == "cover a"
    assert covers.failed == ""


def test_another_one_does_not_wait_for_the_one_that_failed(covers: Covers, worker: Worker):
    covers.get("a", now=0)
    worker.fail()
    covers.get("b", now=0)
    assert worker.urls == ["a", "b"]
    assert covers.failed == ""  # b is on its way


def test_keeps_the_ones_used_last(covers: Covers, worker: Worker):
    urls = [str(i) for i in range(KEEP)]
    for url in urls:
        covers.get(url, now=0)
        worker.answer(f"cover {url}")
        covers.get(url, now=0)
    covers.get("0", now=0)  # so "1" is the oldest
    covers.get("new", now=0)
    worker.answer("cover new")
    covers.get("new", now=0)
    assert set(covers.covers) == {*urls, "new"} - {"1"}


# --- From a real server --------------------------------------------------------------------------


class Server(HTTPServer):
    """Answers each request with `body`, but says that there are `missing` more bytes."""

    def __init__(self, body: bytes, missing: int = 0) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.body, self.missing = body, missing
        self.url = f"http://127.0.0.1:{self.server_port}/cover"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.server.body) + self.server.missing))
        self.end_headers()
        self.wfile.write(self.server.body)

    def log_message(self, *args) -> None:
        pass


def png(side: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (side, side), "red").save(out, "png")
    return out.getvalue()


def get(server: Server) -> tuple[Covers, Image.Image | None]:
    """Ask for the cover until it's here, or failed."""
    covers = Covers()
    with server:
        threading.Thread(target=server.handle_request, daemon=True).start()
        end = time.monotonic() + 5
        while time.monotonic() < end:
            cover = covers.get(server.url, time.monotonic())
            if cover is not None or covers.failed:
                return covers, cover
            time.sleep(0.005)
    raise AssertionError("no answer")


def test_at_the_size_of_the_art():
    _, cover = get(Server(png(300)))
    assert (cover.size, cover.getpixel((0, 0))) == ((ART_SIDE, ART_SIDE), (255, 0, 0))


@pytest.mark.parametrize(
    "server",
    [
        lambda: Server(png(300), missing=1000),  # drops: it isn't an OSError
        lambda: Server(b"not an image"),
    ],
    ids=["drops", "not-an-image"],
)
def test_bad_answers(server):
    server = server()
    covers, cover = get(server)
    assert cover is None
    assert covers.failed == server.url


@pytest.mark.parametrize("error", [SyntaxError, Image.DecompressionBombError, OSError])
def test_cover_that_isnt_an_image(monkeypatch: pytest.MonkeyPatch, error: type[Exception]):
    """Pillow raises all kinds of errors for a broken one, and they would stop the whole helper."""

    def fail(file: object) -> None:
        raise error("broken")

    monkeypatch.setattr(module.Image, "open", fail)
    with pytest.raises(ValueError, match="isn't an image"):
        module.read_cover(b"")


def test_does_not_wait_for_a_server_that_does_not_answer(monkeypatch: pytest.MonkeyPatch):
    answered = threading.Event()
    monkeypatch.setattr(module, "download", lambda url: answered.wait(5))
    covers = Covers()
    started = time.monotonic()
    assert covers.get("a", now=0) is None
    assert time.monotonic() - started < 1
    answered.set()
