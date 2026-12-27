"""Exercise login-item.sh and the updater with a private HOME, launchctl and Sidebox."""

import plistlib
import shutil
import subprocess
from pathlib import Path

import pytest
from sidebox_host import update

# One file per loaded job, only in the test's temporary directory.
LAUNCHCTL = """#!/bin/bash
set -eu
job="$HOME/${2##*/}"
case "$1" in
    print) test -f "$job" && cat "$job" ;;
    bootout) rm "$job" ;;
    bootstrap)
        test ! -f "$HOME/local.sidebox.host"
        root=$(plutil -extract WorkingDirectory raw "$3")
        printf '\tworking directory = %s\n\tpid = 42\n' "$root" > "$HOME/local.sidebox.host.dev"
        ;;
    kickstart) echo "$3" > "$HOME/restarted" ;;
    *) exit 2 ;;
esac
"""

APP = """#!/bin/bash
set -eu
test "$1" = --start-helper
if [[ -f "$HOME/local.sidebox.host.dev" ]]; then "$HOME/one/host/login-item.sh" stop; fi
echo started >> "$HOME/local.sidebox.host"
"""


def executable(path: Path, code: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code)
    path.chmod(0o755)


@pytest.fixture
def login(tmp_path, monkeypatch):
    executable(tmp_path / "launchctl", LAUNCHCTL)
    executable(tmp_path / "uv", '#!/bin/bash\ntest "$1" = sync\n')
    executable(tmp_path / "Applications/Sidebox.app/Contents/MacOS/Sidebox", APP)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", f"{tmp_path}:/bin:/usr/bin")
    # The real /Applications may have a Sidebox, which must never start here
    script = update.LOGIN_ITEM.read_text()
    assert script.count('"/Applications/') == 1
    script = script.replace('"/Applications/', f'"{tmp_path}/shared/Applications/')
    for checkout in ("one", "two & three"):
        executable(tmp_path / checkout / "host/login-item.sh", script)
    monkeypatch.setattr(update, "LOGIN_ITEM", tmp_path / "one/host/login-item.sh")

    def run(command, checkout="one", *, fails=False):
        result = subprocess.run(
            [tmp_path / checkout / "host/login-item.sh", command], capture_output=True, text=True
        )
        assert bool(result.returncode) == fails, result
        return result.stderr if fails else result.stdout

    return run


def test_switch_checkout_and_back(login, tmp_path):
    login("start")
    assert "Sidebox" in login("status")
    login("restart")
    assert (tmp_path / "local.sidebox.host").read_text().count("started") == 2
    login("dev")
    assert login("status") == f"Dev helper: {tmp_path / 'one'}\n  pid = 42\n"
    login("dev", "two & three")
    assert str(tmp_path / "two & three") in login("status")
    plist = tmp_path / "Library/Application Support/sidebox/local.sidebox.host.dev.plist"
    job = plistlib.loads(plist.read_bytes())
    assert job["ProgramArguments"] == [
        str(tmp_path / "uv"),
        "run",
        "--project",
        str(tmp_path / "two & three/host"),
        "sidebox-host",
    ]
    assert job["KeepAlive"]
    login("restart")
    assert (tmp_path / "restarted").read_text().strip().endswith("/local.sidebox.host.dev")
    login("start")
    assert "Sidebox" in login("status")
    login("stop")
    assert "No helper" in login("status")


def test_without_sidebox(login, tmp_path):
    shutil.rmtree(tmp_path / "Applications")
    login("dev")
    assert "No Sidebox" in login("start", fails=True)
    assert "Dev helper" in login("status")
    login("stop")
    assert "No helper" in login("restart", fails=True)
    for removed in ("install", "uninstall"):
        login(removed, fails=True)


def test_sidebox_from_a_release(login, tmp_path):
    (tmp_path / "shared").mkdir()
    shutil.move(tmp_path / "Applications", tmp_path / "shared/Applications")
    login("dev")
    login("start")
    assert "Sidebox" in login("status")
    with update.helper_stopped():
        assert "No helper" in login("status")
    assert "Sidebox" in login("status")


@pytest.mark.parametrize("helper", ["dev", "start", None])
@pytest.mark.parametrize("failed", [False, True])
def test_update_restores_the_same_helper(login, helper, failed):
    if helper:
        login(helper, "two & three")
    before = login("status")
    try:
        with update.helper_stopped():
            assert "No helper" in login("status")
            if failed:
                raise update.UpdateError("no reply")
    except update.UpdateError as error:
        assert failed and str(error) == "no reply"
    assert login("status") == before


def test_refuse_update_if_stop_fails(login, tmp_path):
    login("start")
    executable(tmp_path / "launchctl", LAUNCHCTL.replace('rm "$job"', "echo busy >&2; exit 1"))
    with pytest.raises(update.UpdateError, match="busy"), update.helper_stopped():
        pytest.fail("the helper still has the port")
