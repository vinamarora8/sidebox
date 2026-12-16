import base64
import io
import urllib.error
import urllib.request
from concurrent.futures import wait
from email.message import Message
from urllib.response import addinfourl

import numpy as np
import pytest
from PIL import Image, ImageDraw
from sidebox_host.artwork import icon_url, with_slack_mark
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
def test_icon_is_taken_as_it_is(server, link):
    icon = Image.new("RGB", (68, 68), "red")
    icon.putpixel((0, 0), (255, 255, 255))  # a corner, which is for the board to round
    file = io.BytesIO()
    icon.save(file, "PNG")
    server.put(link, file.getvalue())
    got = pixels(fetch_icon(link).as_it_is)
    assert got[0, 0] == WHITE
    assert np.all(got.flat[1:] == RED)
    assert np.all(alphas(fetch_icon(link).as_it_is) == 255)


@pytest.mark.parametrize("format", ["PNG", "JPEG", "GIF"])
def test_kinds_of_images(server, format):
    server.put(LINK, image(format=format))
    assert [len(icon) for icon in fetch_icon(LINK)] == [68 * 68 * 3] * 2


def logo(color, background="white", inside="white", format="PNG") -> bytes:
    """A ring with smooth edges, 48px wide, with something else inside."""
    big = Image.new("RGBA", (68 * 8, 68 * 8), background)
    draw = ImageDraw.Draw(big)
    draw.ellipse((80, 80, 463, 463), fill=color)
    draw.ellipse((200, 200, 343, 343), fill=inside)
    file = io.BytesIO()
    small = big.resize((68, 68), Image.BOX)
    (small if format == "PNG" else small.convert("RGB")).save(file, format)
    return file.getvalue()


@pytest.mark.parametrize("format", ["PNG", "JPEG", "GIF"])
def test_white_around_a_logo_is_cut_out(server, format):
    server.put(LINK, logo("red", format=format))
    alpha = alphas(fetch_icon(LINK).without_white)
    around = np.hypot(*(np.indices((68, 68)) - 33.5)) > 26
    assert alpha[around].max() <= (40 if format == "JPEG" else 0)  # a JPEG has some noise there
    assert alpha[34, 15] == 255  # the ring
    assert np.all(alpha[26:42, 26:42] == 255)  # the white inside of it


def test_edge_of_a_cut_out_logo_is_smooth(server):
    server.put(LINK, logo("red"))
    icon = fetch_icon(LINK).without_white
    alpha = alphas(icon)
    edge = (alpha > 0) & (alpha < 255)
    assert edge.sum() > 50
    assert np.all(pixels(icon)[edge] == RED)  # and not pink, which would be a light rim
    distance = np.hypot(*(np.indices((68, 68)) - 33.5))
    covered = np.clip(24 - distance + 0.5, 0, 1)  # by the ring and what's inside
    assert np.abs(alpha / 255 - covered).max() < 0.2


@pytest.mark.parametrize("background", ["navy", "#ddd", "black"])
def test_other_backgrounds_stay(server, background):
    server.put(LINK, logo("red", background))
    assert np.all(alphas(fetch_icon(LINK).without_white) == 255)


def test_some_white_along_the_border_stays(server):
    icon = Image.new("RGB", (68, 68), "green")
    icon.paste("white", (24, 0, 38, 68))
    file = io.BytesIO()
    icon.save(file, "PNG")
    server.put(LINK, file.getvalue())
    got = fetch_icon(LINK).without_white
    assert np.all(alphas(got) == 255)
    assert np.all(pixels(got)[:, 24:38] == WHITE)


def test_white_around_a_logo_can_stay(server):
    server.put(LINK, logo("red"))
    got = fetch_icon(LINK).as_it_is
    assert np.all(alphas(got) == 255)
    assert pixels(got)[0, 0] == WHITE
    assert pixels(got)[34, 15] == RED


def test_app_shows_the_same_icon_as_the_board(server):
    server.put(LINK, logo("red"))
    icon = fetch_icon(LINK).without_white
    png = base64.b64decode(icon_url(icon).removeprefix("data:image/png;base64,"))
    rgba = np.asarray(Image.open(io.BytesIO(png)))
    assert rgba.shape == (68, 68, 4)
    assert np.array_equal(rgba[..., 3], alphas(icon))
    assert tuple(rgba[34, 15]) == (255, 0, 0, 255)
    assert tuple(rgba[34, 34]) == (255, 255, 255, 255)


def test_small_slack_logo(server):
    server.put(LINK, image("red"))
    before = fetch_icon(LINK).without_white
    after = with_slack_mark(before)
    rows, columns = np.indices((68, 68))
    distance = np.hypot(columns + 0.5 - 14, rows + 0.5 - 54)
    around, gap = distance > 17, (distance > 13.5) & (distance < 15)
    assert np.array_equal(pixels(after)[around], pixels(before)[around])
    assert np.all(alphas(after)[around] == 255)
    assert np.all(alphas(after)[gap] == 0)
    logo = (distance < 13) & (alphas(after) == 255)
    assert logo.sum() > 100
    assert np.all(pixels(after)[logo] == WHITE)


def test_see_through_icon_stays_like_that(server):
    server.put(LINK, logo("white", background=(0, 0, 0, 0), inside="red"))
    for got in fetch_icon(LINK):
        assert alphas(got)[0, 0] == 0
        assert alphas(got)[34, 15] == 255 and pixels(got)[34, 15] == WHITE


@pytest.mark.parametrize("background", ["white", (0, 0, 0, 0)])
def test_logo_that_is_too_dark_gets_white_around_it(server, background):
    server.put(LINK, logo("black", background))
    got = fetch_icon(LINK).without_white
    assert np.all(alphas(got) == 255)
    assert pixels(got)[0, 0] == WHITE
    assert pixels(got)[34, 15] == 0


@pytest.mark.parametrize("color", ["white", (0, 0, 0, 0)])
def test_empty_icon_is_white(server, color):
    server.put(LINK, image(color=color, mode="RGBA"))
    got = fetch_icon(LINK).without_white
    assert np.all(pixels(got) == WHITE)
    assert np.all(alphas(got) == 255)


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
        image(size=(88, 88)),
        image(size=(68, 34)),
        b" " * MAX_BYTES + image(),
    ],
)
def test_not_an_icon(server, content):
    server.put(LINK, content)
    with pytest.raises(IconError, match="68px image"):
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
    assert pixels(downloads.icons.get(LINK).as_it_is)[0, 0] == RED
    assert pixels(downloads.icons.get(OTHER).as_it_is)[0, 0] == WHITE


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
