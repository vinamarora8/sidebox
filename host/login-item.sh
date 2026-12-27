#!/usr/bin/env bash
#   host/login-item.sh dev       use this checkout until the next login (or start)
#   host/login-item.sh stop      stop either helper until the next login (or start)
#   host/login-item.sh start     use Sidebox's helper
#   host/login-item.sh restart   restart whichever is running
#   host/login-item.sh status    which helper is running?
#   host/login-item.sh logs      follow its log
set -euo pipefail

DOMAIN="gui/$(id -u)"
SERVICE="$DOMAIN/local.sidebox.host"
DEV="$SERVICE.dev"
PLIST="$HOME/Library/Application Support/sidebox/local.sidebox.host.dev.plist"
LOG="$HOME/Library/Logs/sidebox-host.log"
ROOT=$(cd "$(dirname "$0")/.." && pwd)
APP="$HOME/Applications/Sidebox.app/Contents/MacOS/Sidebox"  # from build.sh
if [[ ! -x "$APP" ]]; then APP="/Applications/Sidebox.app/Contents/MacOS/Sidebox"; fi  # from a release
# When run by the updater inside Sidebox.app, use that very copy.
if [[ "$ROOT" == */Contents/Resources ]]; then APP="$ROOT/../MacOS/Sidebox"; fi

fail() { echo "$*" >&2; exit 1; }
loaded() { launchctl print "$1" >/dev/null 2>&1; }
# Without a pid, or with another exit code than 0, it's probably crashing
process() { launchctl print "$1" | sed -nE 's/^[[:space:]]+((pid|last exit code) = )/  \1/p'; }

# bootout returns while the helper may still have the board's port open.
stop() {
    local end=$((SECONDS + 10))
    launchctl bootout "$1"
    while loaded "$1"; do
        ((SECONDS < end)) || fail "The helper is still quitting after 10s."
        sleep 0.05
    done
}

dev() {
    local uv
    uv=$(command -v uv) || fail "Install uv first."
    uv sync --project "$ROOT/host" --quiet
    mkdir -p "$(dirname "$PLIST")" "$(dirname "$LOG")"
    # launchd only reads this on bootstrap. Keep it for the updater, which may be in another
    # checkout or inside Sidebox.app, with no uv on its PATH.
    plutil -create xml1 "$PLIST"
    plutil -insert Label -string local.sidebox.host.dev "$PLIST"
    plutil -insert WorkingDirectory -string "$ROOT" "$PLIST"
    plutil -insert ProgramArguments -array "$PLIST"
    for arg in "$uv" run --project "$ROOT/host" sidebox-host; do
        plutil -insert ProgramArguments -string "$arg" -append "$PLIST"
    done
    plutil -insert KeepAlive -bool true "$PLIST"
    plutil -insert StandardOutPath -string "$LOG" "$PLIST"
    plutil -insert StandardErrorPath -string "$LOG" "$PLIST"
    if loaded "$DEV"; then stop "$DEV"; fi
    if loaded "$SERVICE"; then stop "$SERVICE"; fi
    launchctl bootstrap "$DOMAIN" "$PLIST"
    echo "Dev helper: $ROOT"
}

start() {
    [[ -x "$APP" ]] || fail "No Sidebox in Applications. Install it and open it first."
    # Only the app can load a BundleProgram agent. It also checks for approval before ending dev.
    "$APP" --start-helper
}

case "${1:-}" in
dev) dev ;;
start) start ;;
stop)
    if loaded "$DEV"; then
        stop "$DEV"
        resume=resume-dev
    elif loaded "$SERVICE"; then
        stop "$SERVICE"
        resume=start
    elif [[ "${2:-}" == --for-update ]]; then
        exit 0
    else
        fail "No helper running. Open Sidebox to install it, or run host/login-item.sh start."
    fi
    if [[ "${2:-}" == --for-update ]]; then echo "$resume"; else echo "Stopped until the next login (or: start)."; fi
    ;;
resume-dev)
    if loaded "$SERVICE" || loaded "$DEV"; then fail "Another helper is already running."; fi
    launchctl bootstrap "$DOMAIN" "$PLIST"
    ;;
restart)
    if loaded "$DEV"; then
        launchctl kickstart -k "$DEV"
    elif loaded "$SERVICE"; then
        start
    else
        fail "No helper running. Open Sidebox to install it, or run host/login-item.sh start."
    fi
    ;;
status)
    if loaded "$DEV"; then
        launchctl print "$DEV" | sed -n 's/^[[:space:]]*working directory = /Dev helper: /p'
        process "$DEV"
    elif loaded "$SERVICE"; then
        echo "Sidebox’s helper."
        process "$SERVICE"
    else
        echo "No helper running. Open Sidebox to install it, or run host/login-item.sh start."
    fi
    ;;
logs) tail -n 50 -f "$LOG" ;;
*) sed -n '2,7s/^#   //p' "$0"; exit 2 ;;
esac
