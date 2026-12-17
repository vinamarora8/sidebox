import io
import urllib.error
import urllib.request
from concurrent.futures import wait
from email.message import Message
from urllib.response import addinfourl

import numpy as np
import pytest
from PIL import Image
from sidebox_host.artwork import icon
from sidebox_host.slack_icons import MAX_BYTES, RETRY_S, IconError, SlackIcons, fetch_icon

LINK = "https://avatars.slack-edge.com/2026-12-16/robots_68.png"
OTHER = "https://a.slack-edge.com/img/bakery_68.png"
RED, WHITE = 0xF800, 0xFFFF  # as RGB565


def image(color="red", size=(68, 68), mode="RGB", format="PNG") -> bytes:
    file = io.BytesIO()
    Image.new(mode, size, color).save(file, format)
    return file.getvalue()


class Server:
    """Stands in for every https server there is, so that no test goes online."""

    def __init__(self) -> None:
        self.answers: dict[str, tuple[int, bytes, dict[str, str]]] = {}
        self.offline = False
        self.asked: list[str] = []

    def put(self, link: str, content: bytes, status: int = 200, **headers: str) -> None:
        self.answers[link] = (status, content, headers)

    def open(self, request: urllib.request.Request) -> addinfourl:
        self.asked.append(request.full_url)
        if self.offline:
            raise urllib.error.URLError("no internet")
        status, content, fields = self.answers.get(request.full_url, (404, b"", {}))
        headers = Message()
        for name, value in fields.items():
            headers[name] = value
        response = addinfourl(io.BytesIO(content), headers, request.full_url, status)
        response.msg = "what the server says"
        return response


@pytest.fixture(autouse=True)
def server(monkeypatch) -> Server:
    server = Server()
    monkeypatch.setattr(
        urllib.request.HTTPSHandler, "https_open", lambda _, request: server.open(request)
    )
    return server


def pixels(icon: bytes) -> np.ndarray:
    return np.frombuffer(icon[: 68 * 68 * 2], "<u2").reshape(68, 68)


def alphas(icon: bytes) -> np.ndarray:
    return np.frombuffer(icon[68 * 68 * 2 :], np.uint8).reshape(68, 68)


@pytest.mark.parametrize("link", [LINK, OTHER])
def test_icon_with_the_small_slack_logo(server, link):
    icon = Image.new("RGB", (68, 68), "red")
    icon.putpixel((0, 0), (255, 255, 255))  # a corner, which is for the board to round
    file = io.BytesIO()
    icon.save(file, "PNG")
    server.put(link, file.getvalue())
    got = fetch_icon(link).pixels
    distance = np.hypot(*(np.indices((68, 68)) + 0.5 - [[[54]], [[14]]]))  # from its middle
    icon, gap = distance > 17, (distance > 13.5) & (distance < 15)
    assert pixels(got)[0, 0] == WHITE
    assert np.all(pixels(got)[icon].flat[1:] == RED)
    assert np.all(alphas(got)[icon] == 255)
    assert np.all(alphas(got)[gap] == 0)
    logo = (distance < 13) & (alphas(got) == 255)
    assert logo.sum() > 100
    assert np.all(pixels(got)[logo] == WHITE)


@pytest.mark.parametrize("format", ["PNG", "JPEG", "GIF"])
def test_kinds_of_images(server, format):
    server.put(LINK, image(format=format))
    assert len(fetch_icon(LINK).pixels) == 68 * 68 * 3


def test_see_through_stays_like_that(server):
    server.put(LINK, image(color=(0, 0, 0, 0), mode="RGBA"))
    assert np.all(alphas(fetch_icon(LINK).pixels)[:38] == 0)  # above the logo


def test_other_sizes_are_made_to_fit():
    got = icon(image(size=(256, 128)))
    assert np.all(alphas(got)[17:38] == 255) and np.all(pixels(got)[17:38] == RED)
    assert np.all(alphas(got)[:17] == 0)


@pytest.mark.parametrize(
    "link",
    [
        "http://a.slack-edge.com/icon.png",
        "https://example.com/icon.png",
        "https://b.slack-edge.com/icon.png",
        "https://a.slack-edge.com.example.com/icon.png",
        "https://a.slack-edge.com@example.com/icon.png",
        "https://a.slack-edge.com:8443/icon.png",
        "https://a-slack-edge.com/icon.png",
        "https://a.slack-edge.com",
        "https://a.slack-edge.com/an icon.png",
        "https://a.slack-edge.com/icon.png\n",
        "https://a.slack-edge.com/ícono.png",
        "file:///etc/hosts",
        "",
    ],
)
def test_other_links_are_not_followed(server, link):
    with pytest.raises(IconError, match="link"):
        fetch_icon(link)
    assert server.asked == []


@pytest.mark.parametrize("to", [OTHER, "https://example.com/icon.png", "file:///etc/hosts"])
def test_redirects_are_not_followed(server, to):
    server.put(OTHER, image())
    server.put(LINK, b"", status=302, Location=to)
    with pytest.raises(IconError, match="302"):
        fetch_icon(LINK)
    assert server.asked == [LINK]


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html>Not here</html>",
        image()[:80],  # only the start of one
        b" " * MAX_BYTES + image(),
    ],
)
def test_not_an_icon(server, content):
    server.put(LINK, content)
    with pytest.raises(IconError, match="isn't an image"):
        fetch_icon(LINK)


class Downloads:
    """SlackIcons, with a clock of its own, and without having to wait for its worker."""

    def __init__(self) -> None:
        self.icons = SlackIcons()
        self.now = 0.0

    def ask(self, *links: str) -> None:
        self.icons.update(links, self.now)
        wait(self.icons.fetches.values())
        self.icons.update(links, self.now)


def test_one_download_per_icon(server):
    server.put(LINK, image("red"))
    server.put(OTHER, image("white"))
    downloads = Downloads()
    for _ in range(3):
        downloads.ask(LINK, OTHER)
        downloads.now += RETRY_S
    downloads.ask()  # nobody needs them anymore, and then one is needed again
    downloads.ask(LINK)
    assert server.asked == [LINK, OTHER]
    assert pixels(downloads.icons.get(LINK).pixels)[0, 0] == RED
    assert pixels(downloads.icons.get(OTHER).pixels)[0, 0] == WHITE


def test_tries_again_after_a_while(server, caplog):
    server.put(LINK, image())
    server.put(OTHER, image())
    server.offline = True
    downloads = Downloads()
    for _ in range(3):
        downloads.ask(LINK, OTHER)
        downloads.ask(LINK, OTHER)  # too soon
        assert downloads.icons.get(LINK) is None
        downloads.now += RETRY_S
    assert server.asked == [LINK, OTHER] * 3
    assert [record.levelname for record in caplog.records] == ["WARNING"]  # once for both
    assert "no internet" in caplog.text
    server.offline = False
    downloads.ask(LINK, OTHER)
    assert downloads.icons.get(LINK) and downloads.icons.get(OTHER)


def test_one_that_is_gone_does_not_stop_the_others(server, caplog):
    server.put(OTHER, image())
    downloads = Downloads()
    downloads.ask(LINK, OTHER)
    assert downloads.icons.get(LINK) is None
    assert downloads.icons.get(OTHER)
    assert "404" in caplog.text
    assert LINK not in caplog.text
