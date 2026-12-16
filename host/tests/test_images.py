"""The user's own images: from the folder to pixels for the board."""

import io
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from sidebox_host.artwork import own_icon
from sidebox_host.images import MAX_BYTES, Images

RED = 0xF800  # as RGB565


def png(color="red", size=(256, 256), mode="RGBA") -> bytes:
    file = io.BytesIO()
    Image.new(mode, size, color).save(file, "PNG")
    return file.getvalue()


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "images"
    folder.mkdir()
    return folder


@pytest.fixture
def images(folder) -> Images:
    """With the pixels being the same as what's in the file, unless that's "broken"."""

    def convert(content: bytes) -> bytes:
        if content == b"broken":
            raise ValueError("no picture")
        return content

    return Images(convert, folder)


def test_only_reads_a_file_once(images, folder, monkeypatch):
    (folder / "cat.png").write_bytes(b"cat")
    read = []
    monkeypatch.setattr(images, "convert", lambda content: read.append(content) or content)
    for _ in range(3):
        assert images.get("cat.png") == b"cat"
    assert read == [b"cat"]


def test_file_that_changes(images, folder, caplog):
    assert images.get("cat.png") is None
    (folder / "cat.png").write_bytes(b"cat")
    assert images.get("cat.png") == b"cat"
    (folder / "new").write_bytes(b"another cat")
    os.replace(folder / "new", folder / "cat.png")
    assert images.get("cat.png") == b"another cat"
    (folder / "cat.png").unlink()
    assert images.get("cat.png") is None
    assert len(caplog.records) == 2  # both times that it wasn't there


def test_without_a_name(images, caplog):
    assert images.get(None) is None
    assert caplog.records == []


@pytest.mark.parametrize(
    "name",
    ["", "..", "missing.png", "../secret.png", "a\0b", "broken.png", "big.png", 1, ["a"]],
)
def test_cannot_be_shown(images, folder, caplog, name):
    """The log says why, once."""
    (folder.parent / "secret.png").write_bytes(b"secret")
    (folder / "broken.png").write_bytes(b"broken")
    (folder / "big.png").write_bytes(b" " * (MAX_BYTES + 1))
    for _ in range(3):
        assert images.get(name) is None
    assert len(caplog.records) == 1
    assert "can't show the image" in caplog.text


def test_absolute_path(images, folder, caplog):
    (folder.parent / "secret.png").write_bytes(b"secret")
    assert images.get(str(folder.parent / "secret.png")) is None


@pytest.mark.parametrize("size", [(256, 128), (34, 17), (1000, 500)])
def test_own_icon_fits_into_the_square(size):
    icon = own_icon(png(size=size))
    pixels = np.frombuffer(icon[: 68 * 68 * 2], "<u2").reshape(68, 68)
    alpha = np.frombuffer(icon[68 * 68 * 2 :], np.uint8).reshape(68, 68)
    assert np.all(alpha[17:51] == 255) and np.all(pixels[17:51] == RED)
    assert np.all(alpha[:17] == 0) and np.all(alpha[51:] == 0)


@pytest.mark.parametrize("color", ["white", "black"])
def test_own_icon_is_shown_as_it_is(color):
    icon = own_icon(png(color, size=(100, 100), mode="RGB"))
    assert set(icon[68 * 68 * 2 :]) == {255}
    assert set(icon[: 68 * 68 * 2]) == {255 if color == "white" else 0}


def test_not_an_image(tmp_path, caplog):
    (tmp_path / "notes.txt").write_text("Not an image")
    assert Images(own_icon, tmp_path).get("notes.txt") is None
    assert "not an image" in caplog.text
