"""What a slow call returned last: when it's made again, and what stays while it fails."""

import logging
from concurrent.futures import Future

import pytest
from sidebox_host.providers.fetched import Fetched, FetchError

POLL_S, KEEP_S = 60.0, 600.0


class Board:
    connected = True


class Worker:
    """Stands in for the worker thread: a call is over when the test says so."""

    def __init__(self) -> None:
        self.calls: list[Future] = []

    def submit(self, fetch) -> Future:
        self.calls.append(Future())
        return self.calls[-1]


@pytest.fixture
def worker() -> Worker:
    return Worker()


@pytest.fixture
def fetched(worker: Worker) -> Fetched[int | None]:
    fetched = Fetched("the number", lambda: 0, None, poll_s=POLL_S, keep_s=KEEP_S)
    fetched.worker = worker
    return fetched


def finish(fetched: Fetched, worker: Worker, now: float, result: int | FetchError) -> None:
    """Make a call at this time that has this result right away."""
    fetched.update(Board(), now)
    call = worker.calls[-1]
    if isinstance(result, FetchError):
        call.set_exception(result)
    else:
        call.set_result(result)
    fetched.update(Board(), now)


def test_one_call_at_a_time_and_the_next_one_after_a_while(fetched, worker):
    fetched.update(Board(), 0)
    fetched.update(Board(), 1000)  # it takes long
    assert (len(worker.calls), fetched.value) == (1, None)
    worker.calls[0].set_result(3)
    fetched.update(Board(), 1000)
    assert fetched.value == 3
    fetched.update(Board(), 1000 + POLL_S - 1)
    assert len(worker.calls) == 1
    fetched.update(Board(), 1000 + POLL_S)
    assert len(worker.calls) == 2


def test_no_call_without_a_board(fetched, worker):
    board = Board()
    board.connected = False
    fetched.update(board, 0)
    assert worker.calls == []


def test_board_leaves_during_a_call(fetched, worker):
    fetched.update(Board(), 0)
    gone = Board()
    gone.connected = False
    worker.calls[0].set_result(3)
    fetched.update(gone, 1)
    assert fetched.value == 3
    fetched.update(gone, 1 + POLL_S)
    assert len(worker.calls) == 1


def test_last_value_stays_for_a_while_when_it_fails(fetched, worker):
    finish(fetched, worker, 0, 3)
    finish(fetched, worker, KEEP_S - 1, FetchError("offline"))
    assert fetched.value == 3
    finish(fetched, worker, KEEP_S - 1 + POLL_S, FetchError("offline"))
    assert fetched.value is None
    finish(fetched, worker, 2 * KEEP_S, 4)
    assert fetched.value == 4


def test_says_once_why_it_failed(fetched, worker, caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.WARNING)
    offline, logged_out = FetchError("offline"), FetchError("logged out")
    for i, result in enumerate([offline, offline, logged_out, 3, logged_out]):
        finish(fetched, worker, i * POLL_S, result)
    assert [record.message for record in caplog.records] == [
        "could not fetch the number: offline",
        "could not fetch the number: logged out",
        "could not fetch the number: logged out",  # again after it worked
    ]
