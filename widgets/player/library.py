"""Liked Songs, through Spotify's Web API with the user's own account. AppleScript can't like
songs.

The account is in spotify.json, next to the layout file. The Mac app writes it when the user
connects an account in Settings:

    {"client_id": "...", "refresh_token": "...", "name": "...", "connected_at": 1766000000,
     "expired": false}

This trades the refresh token for an access token, and writes the file again when Spotify sends a
new refresh token (the old one then stops working), or when the login expired: then the app shows
that. The user can connect, reconnect or disconnect at any time, so the file is read again when it
changes.

Spotify answers 429 when we call too often, with how long to wait in Retry-After: seconds, or hours
once the app used up its calls for the day. Until then this makes no calls at all, since more of
them could make it longer.

Both that and the access token's expiry go by the time of day, not time.monotonic(): on macOS, that
stops while the Mac sleeps, and Spotify's don't.

Every call can take a while, so the provider makes them on a worker thread. Tokens are never
logged.
"""

import json
import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from http.client import HTTPException
from pathlib import Path

from sidebox_host.layout_file import LAYOUT

ACCOUNT = LAYOUT.parent / "spotify.json"
TOKEN_URL = "https://accounts.spotify.com/api/token"
LIBRARY_URL = "https://api.spotify.com/v1/me/library"
TIMEOUT_S = 10.0
DEFAULT_WAIT_S = 60.0  # after a 429 without a Retry-After
MAX_WAIT_S = 24 * 3600.0  # the longest Retry-After we take: the limit is per day
EARLY_S = 60.0  # get a new access token this long before the old one expires
# What Spotify says once the login is no good anymore, so the user has to log in again: after 180
# days or when they removed the app's access (invalid_grant), or deleted their Spotify app
# (invalid_client)
LOGIN_ENDED = ("invalid_grant", "invalid_client")

# (method, url, headers, body) -> (HTTP status, headers, body). Tests replace it.
Http = Callable[[str, str, dict[str, str], bytes | None], tuple[int, Mapping[str, str], bytes]]


class NoAccount(Exception):
    """No Spotify account is connected, or its login expired."""


class LibraryError(Exception):
    """Spotify can't be reached, or said no. Not about the account: try again later."""


class RateLimited(LibraryError):
    """Too many calls: Spotify wants none until `until` (time.time())."""

    def __init__(self, message: str, until: float) -> None:
        super().__init__(message)
        self.until = until


def http(
    method: str, url: str, headers: dict[str, str], body: bytes | None
) -> tuple[int, Mapping[str, str], bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def stamp_of(file: Path) -> tuple[int, int, int] | None:
    """Changes when the file does. None if there is none."""
    try:
        info = file.stat()
    except OSError:  # also when it can't be read: then there's no account either
        return None
    return info.st_mtime_ns, info.st_size, info.st_ino


def error_of(body: bytes) -> str:
    """What went wrong, from an error response: the token's kind, or the API's."""
    try:
        error = json.loads(body).get("error")
    except (ValueError, AttributeError):
        return ""
    return error.get("message", "") if isinstance(error, dict) else str(error or "")


def rate_limited(retry_after: str | None) -> RateLimited:
    """What a 429 means: how long to wait, also as a time of day for the log."""
    try:
        seconds = min(max(0.0, float(retry_after or "")), MAX_WAIT_S)
    except ValueError:
        seconds = DEFAULT_WAIT_S
    until = datetime.now() + timedelta(seconds=seconds)
    message = f"Spotify said 429 Too many requests: no calls until {until:%a %H:%M}"
    return RateLimited(message, time.time() + seconds)


class Library:
    """The user's Liked Songs. Only use it from one thread at a time."""

    def __init__(self, file: Path = ACCOUNT, send: Http = http) -> None:
        self.file = file
        self.send = send
        self.stamp: tuple | None = None  # of the file when it was read
        self.account: dict = {}
        self.token = ""
        self.token_expires = 0.0  # time.time()
        self.rate_limited: RateLimited | None = None  # the last 429, while it lasts

    def contains(self, uri: str) -> bool:
        """Whether a track (`spotify:track:...`) is in Liked Songs."""
        body = self.call("GET", f"{LIBRARY_URL}/contains?uris={urllib.parse.quote(uri)}")
        try:
            return json.loads(body)[0] is True
        except (ValueError, IndexError, KeyError, TypeError) as e:
            raise LibraryError(f"can't read Spotify's answer: {e}") from e

    def set_liked(self, uri: str, liked: bool) -> None:
        """Add a track to Liked Songs, or take it out."""
        self.call("PUT" if liked else "DELETE", f"{LIBRARY_URL}?uris={urllib.parse.quote(uri)}")

    def call(self, method: str, url: str) -> bytes:
        """A Web API call, with the account's access token."""
        status, body = self.authorized(method, url)
        if status == 401:  # the token ran out early, or was revoked: get another one, once
            self.token = ""
            status, body = self.authorized(method, url)
        if status >= 300:
            raise LibraryError(f"Spotify said {status} {error_of(body)}".strip())
        return body

    def authorized(self, method: str, url: str) -> tuple[int, bytes]:
        return self.request(method, url, {"Authorization": f"Bearer {self.access_token()}"}, None)

    def request(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None
    ) -> tuple[int, bytes]:
        if self.rate_limited and time.time() < self.rate_limited.until:
            raise RateLimited(str(self.rate_limited), self.rate_limited.until)
        try:
            status, answer_headers, answer = self.send(method, url, headers, body)
        except (OSError, HTTPException) as e:  # offline, timeouts, dropped mid-answer, ...
            raise LibraryError(f"can't reach Spotify: {e}") from e
        if status == 429:
            self.rate_limited = rate_limited(answer_headers.get("Retry-After"))
            raise self.rate_limited
        return status, answer

    def access_token(self) -> str:
        account = self.read_account()
        if not self.token or time.time() >= self.token_expires - EARLY_S:
            self.refresh(account)
        return self.token

    def read_account(self) -> dict:
        """The account in the file, read again if the file changed. Raises NoAccount."""
        stamp = stamp_of(self.file)
        if stamp != self.stamp:
            account = self.load() if stamp else {}
            if account.get("refresh_token") != self.account.get("refresh_token"):
                self.token = ""  # another login
            self.stamp, self.account = stamp, account
        if not self.account.get("refresh_token") or self.account.get("expired"):
            raise NoAccount()
        return self.account

    def load(self) -> dict:
        try:
            account = json.loads(self.file.read_bytes())
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            raise LibraryError(f"can't read {self.file.name}: {e}") from e
        return account if isinstance(account, dict) else {}

    def refresh(self, account: dict) -> None:
        """Trade the refresh token for an access token."""
        form = {
            "grant_type": "refresh_token",
            "refresh_token": account["refresh_token"],
            "client_id": account.get("client_id", ""),
        }
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        body = urllib.parse.urlencode(form).encode()
        status, answer = self.request("POST", TOKEN_URL, headers, body)
        if status != 200 and error_of(answer) in LOGIN_ENDED:
            self.save(account, {"expired": True}, drop="refresh_token")
            raise NoAccount()
        if status != 200:
            raise LibraryError(f"can't log in to Spotify: {status} {error_of(answer)}".strip())
        try:
            token = json.loads(answer)
            self.token = token["access_token"]
            self.token_expires = time.time() + float(token["expires_in"])
        except (ValueError, KeyError, TypeError) as e:
            raise LibraryError(f"can't read Spotify's token: {e}") from e
        new_refresh_token = token.get("refresh_token")
        if new_refresh_token and new_refresh_token != account["refresh_token"]:
            self.save(account, {"refresh_token": new_refresh_token})

    def save(self, account: dict, changes: dict, drop: str = "") -> None:
        """Write the account with `changes`, unless the user connected another one meanwhile."""
        if self.load().get("refresh_token") != account["refresh_token"]:
            return
        new = {key: value for key, value in {**account, **changes}.items() if key != drop}
        try:
            # Only the user may read it, also while it's being written (mkstemp makes it 0600). Not
            # the name the Mac app writes through, in case both write at once.
            fd, temporary = tempfile.mkstemp(dir=self.file.parent, prefix=f".{self.file.name}.")
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(new, out, indent=2)
            os.replace(temporary, self.file)
        except OSError as e:
            raise LibraryError(f"can't save {self.file.name}: {e}") from e
        self.account = new
        self.stamp = stamp_of(self.file)
