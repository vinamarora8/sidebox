"""Liked Songs through Spotify's Web API: the account's file, its tokens, and the calls."""

import json
import stat
from http.client import IncompleteRead
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from widgets.player import library as spotify_library
from widgets.player.library import (
    DEFAULT_WAIT_S,
    MAX_WAIT_S,
    TOKEN_URL,
    Library,
    LibraryError,
    NoAccount,
    RateLimited,
)

TRACK = "spotify:track:6rqhFgbbKwnb9MLmUQDhG6"
ACCOUNT = {
    "client_id": "client",
    "refresh_token": "refresh-1",
    "name": "Display Name",
    "connected_at": 1766000000,
    "expired": False,
}


class WebApi:
    """Spotify's Web API and its accounts service, as far as the library uses them."""

    def __init__(self) -> None:
        self.liked: set[str] = set()
        self.calls: list[str] = []  # e.g. "GET contains spotify:track:..." or "token"
        self.client_id = "client"  # of the Spotify app. Another one is a deleted app
        self.refresh_token = "refresh-1"  # the one it takes
        self.rotates = False  # refreshing gives a new refresh token, and the old one stops working
        self.expires_in = 3600
        self.access_token = ""  # the one it takes
        self.offline = False
        self.answer: tuple[int, bytes] | None = None  # to every call to the library
        self.headers: dict[str, str] = {}  # of every answer

    def __call__(
        self, method: str, url: str, headers: dict, body: bytes | None
    ) -> tuple[int, dict[str, str], bytes]:
        status, answer = self.reply(method, url, headers, body)
        return status, self.headers, answer

    def reply(self, method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
        if self.offline:
            raise OSError("The Internet connection appears to be offline")
        if url == TOKEN_URL:
            return self.token(method, headers, body)
        parts = urlsplit(url)
        (uri,) = parse_qs(parts.query)["uris"]
        what = parts.path.rsplit("/", 1)[1]
        self.calls.append(f"{method} {what} {uri}")
        if headers.get("Authorization") != f"Bearer {self.access_token}" or not self.access_token:
            return 401, b'{"error": {"status": 401, "message": "The access token expired"}}'
        if self.answer:
            return self.answer
        if method == "GET" and what == "contains":
            return 200, json.dumps([uri in self.liked]).encode()
        if method == "PUT" and what == "library":
            self.liked.add(uri)
        elif method == "DELETE" and what == "library":
            self.liked.discard(uri)
        else:
            return 404, b""
        return 200, b""

    def token(self, method: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
        self.calls.append("token")
        assert method == "POST"
        assert headers["Content-Type"] == "application/x-www-form-urlencoded"
        form = {key: value for key, (value,) in parse_qs(body.decode()).items()}
        assert form["grant_type"] == "refresh_token"
        if form["client_id"] != self.client_id:
            error = {"error": "invalid_client", "error_description": "Invalid client"}
            return 400, json.dumps(error).encode()
        if form["refresh_token"] != self.refresh_token:
            error = {"error": "invalid_grant", "error_description": "Refresh token revoked"}
            return 400, json.dumps(error).encode()
        self.access_token = f"access-{len(self.calls)}"
        answer = {
            "access_token": self.access_token,
            "token_type": "Bearer",
            "expires_in": self.expires_in,
        }
        if self.rotates:
            self.refresh_token = answer["refresh_token"] = f"refresh-{len(self.calls)}"
        return 200, json.dumps(answer).encode()


@pytest.fixture
def api() -> WebApi:
    return WebApi()


@pytest.fixture
def file(tmp_path: Path) -> Path:
    file = tmp_path / "spotify.json"
    write(file, ACCOUNT)
    return file


def write(file: Path, account: dict) -> None:
    file.write_text(json.dumps(account))
    file.chmod(0o600)


@pytest.fixture
def library(file: Path, api: WebApi) -> Library:
    return Library(file, api)


def test_contains(library: Library, api: WebApi):
    assert not library.contains(TRACK)
    api.liked.add(TRACK)
    assert library.contains(TRACK)
    assert api.calls == ["token", f"GET contains {TRACK}", f"GET contains {TRACK}"]


def test_like_and_unlike(library: Library, api: WebApi):
    library.set_liked(TRACK, True)
    assert api.liked == {TRACK}
    library.set_liked(TRACK, False)
    assert api.liked == set()
    assert api.calls == ["token", f"PUT library {TRACK}", f"DELETE library {TRACK}"]


def test_the_access_token_is_kept_until_shortly_before_it_expires(
    library: Library, api: WebApi, monkeypatch: pytest.MonkeyPatch
):
    now = 1000.0
    monkeypatch.setattr(spotify_library.time, "time", lambda: now)
    library.contains(TRACK)
    now += 3600 - 61
    library.contains(TRACK)
    assert api.calls.count("token") == 1
    now += 2
    library.contains(TRACK)
    assert api.calls.count("token") == 2


def test_a_token_that_stops_working_early_is_replaced_once(library: Library, api: WebApi):
    library.contains(TRACK)
    api.access_token = "revoked"
    assert not library.contains(TRACK)
    assert api.calls[1:] == [
        f"GET contains {TRACK}",
        f"GET contains {TRACK}",
        "token",
        f"GET contains {TRACK}",
    ]


def test_a_new_refresh_token_is_saved(library: Library, api: WebApi, file: Path):
    api.rotates = True
    library.contains(TRACK)
    saved = json.loads(file.read_text())
    assert saved == {**ACCOUNT, "refresh_token": api.refresh_token}
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert [path.name for path in file.parent.iterdir()] == ["spotify.json"]

    # It goes on with the new one, also after it's restarted
    library.token = ""
    library.contains(TRACK)
    assert Library(file, api).contains(TRACK) is False


@pytest.mark.parametrize("ended", ["refresh_token", "client_id"])
def test_an_expired_login_is_marked_in_the_file(
    library: Library, api: WebApi, file: Path, ended: str
):
    """After 180 days or when access was removed, and when the Spotify app was deleted."""
    setattr(api, ended, "another")
    with pytest.raises(NoAccount):
        library.contains(TRACK)
    saved = json.loads(file.read_text())
    assert saved == {key: value for key, value in ACCOUNT.items() if key != "refresh_token"} | {
        "expired": True
    }
    assert stat.S_IMODE(file.stat().st_mode) == 0o600

    with pytest.raises(NoAccount):  # without asking Spotify again
        library.contains(TRACK)
    assert api.calls == ["token"]


def test_a_reconnect_while_refreshing_is_kept(library: Library, api: WebApi, file: Path):
    """The app wrote a new login between reading the file and saving the token."""
    reconnected = {**ACCOUNT, "refresh_token": "new login"}
    api.rotates = True

    def token(*args):
        write(file, reconnected)
        return WebApi.token(api, *args)

    api.token = token
    library.contains(TRACK)
    assert json.loads(file.read_text()) == reconnected


@pytest.mark.parametrize(
    "account",
    [
        None,
        {**ACCOUNT, "expired": True},
        {k: v for k, v in ACCOUNT.items() if k != "refresh_token"},
    ],
    ids=["no file", "expired", "no refresh token"],
)
def test_no_account(api: WebApi, file: Path, account: dict | None):
    if account is None:
        file.unlink()
    else:
        write(file, account)
    with pytest.raises(NoAccount):
        Library(file, api).contains(TRACK)
    assert api.calls == []


def test_the_file_is_read_again_when_it_changes(library: Library, api: WebApi, file: Path):
    library.contains(TRACK)
    file.unlink()  # disconnected
    with pytest.raises(NoAccount):
        library.contains(TRACK)

    api.refresh_token = "refresh-2"
    write(file, {**ACCOUNT, "refresh_token": "refresh-2"})  # connected again
    library.contains(TRACK)
    assert api.calls.count("token") == 2


@pytest.mark.parametrize(
    "answer",
    [
        (403, b'{"error": {"status": 403, "message": "Forbidden"}}'),
        (200, b"not json"),
        (200, b"[]"),
    ],
)
def test_bad_answers(library: Library, api: WebApi, answer: tuple[int, bytes]):
    api.answer = answer
    with pytest.raises(LibraryError):
        library.contains(TRACK)


@pytest.mark.parametrize("error", [OSError("offline"), IncompleteRead(b"[tr")])
def test_offline_or_dropped_mid_answer(library: Library, error: Exception):
    def send(*args):
        raise error

    library.send = send
    with pytest.raises(LibraryError, match="can't reach Spotify"):
        library.contains(TRACK)


TOO_MANY = (429, b'{"error": {"status": 429, "message": "Too many requests"}}')


def test_too_many_calls(library: Library, api: WebApi, monkeypatch: pytest.MonkeyPatch):
    """Spotify said to wait an hour: no calls until then. Also while the Mac sleeps, which
    time.monotonic() would leave out."""
    now = 1000.0
    monkeypatch.setattr(spotify_library.time, "time", lambda: now)
    api.answer, api.headers = TOO_MANY, {"Retry-After": "3600"}
    with pytest.raises(RateLimited, match="429 Too many requests: no calls until"):
        library.contains(TRACK)
    calls = len(api.calls)

    api.answer, api.headers = None, {}
    now += 3599
    with pytest.raises(RateLimited) as error:
        library.set_liked(TRACK, True)
    assert error.value.until == 1000 + 3600
    assert len(api.calls) == calls

    now += 2
    library.set_liked(TRACK, True)
    assert api.liked == {TRACK}


@pytest.mark.parametrize(
    ("retry_after", "seconds"),
    [("120", 120), (None, DEFAULT_WAIT_S), ("soon", DEFAULT_WAIT_S), ("1e9", MAX_WAIT_S)],
)
def test_how_long_to_wait(
    library: Library,
    api: WebApi,
    monkeypatch: pytest.MonkeyPatch,
    retry_after: str | None,
    seconds: float,
):
    monkeypatch.setattr(spotify_library.time, "time", lambda: 1000.0)
    api.answer = TOO_MANY
    api.headers = {} if retry_after is None else {"Retry-After": retry_after}
    with pytest.raises(RateLimited) as error:
        library.contains(TRACK)
    assert error.value.until == 1000 + seconds


def test_tokens_are_not_in_errors(library: Library, api: WebApi, file: Path):
    library.contains(TRACK)
    api.answer = (500, b'{"error": {"status": 500, "message": "Server error"}}')
    with pytest.raises(LibraryError) as error:
        library.contains(TRACK)
    assert api.access_token not in str(error.value)
    assert ACCOUNT["refresh_token"] not in str(error.value)
