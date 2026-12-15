#!/usr/bin/env bash
# Run the sidebox helper in the background, started at login and restarted if it exits.
#
#   host/login-item.sh install     install (or update) it and start it now
#   host/login-item.sh uninstall   stop it and remove it
#   host/login-item.sh restart     restart it, e.g. after changing the helper's code
#   host/login-item.sh stop        stop it until the next login (e.g. to run the helper in a
#                                  terminal while debugging: only one may talk to the board)
#   host/login-item.sh start       start it again
#   host/login-item.sh status      is it running?
#   host/login-item.sh logs        follow its log
#
# How: a launchd agent keeps the helper running. The usual place for agents,
# ~/Library/LaunchAgents, can be root-owned on organization-managed Macs, so the agent lives
# in a folder we own, and a tiny Login Items app loads it at each login. No admin needed.
#
# Everything points at this checkout, so rerun `install` if you move the repo.
set -euo pipefail

LABEL=local.sidebox.host
SUPPORT_DIR="$HOME/Library/Application Support/sidebox"
PLIST="$SUPPORT_DIR/$LABEL.plist"
APP="$HOME/Applications/sidebox helper.app"
LOG="$HOME/Library/Logs/sidebox-host.log"
HOST_DIR=$(cd "$(dirname "$0")" && pwd)
DOMAIN="gui/$(id -u)"
SERVICE="$DOMAIN/$LABEL"
STOP_TIMEOUT_S=10 # launchd kills a helper that doesn't quit within 5s

write_agent() {
    local uv
    uv=$(command -v uv) || { echo "uv not found" >&2; exit 1; }
    mkdir -p "$SUPPORT_DIR" "$(dirname "$LOG")"
    # launchd starts agents with a minimal environment, so use absolute paths throughout
    cat >"$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>$uv</string>
        <string>run</string>
        <string>--project</string>
        <string>$HOST_DIR</string>
        <string>sidebox-host</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>ThrottleInterval</key>
    <integer>10</integer>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PYTHONUNBUFFERED</key>
        <string>1</string>
    </dict>
    <key>StandardOutPath</key>
    <string>$LOG</string>
    <key>StandardErrorPath</key>
    <string>$LOG</string>
</dict>
</plist>
EOF
}

# A background app (no Dock icon) that loads the agent and quits
write_app() {
    rm -rf "$APP"
    mkdir -p "$(dirname "$APP")"
    osacompile -o "$APP" -e \
        "do shell script \"launchctl bootstrap $DOMAIN '$PLIST' >/dev/null 2>&1 || true\""
    /usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$APP/Contents/Info.plist"
    codesign --force --sign - "$APP" >/dev/null 2>&1 # re-sign after editing Info.plist
}

login_items() {
    osascript -e "tell application \"System Events\" to $1" 2>/dev/null
}

loaded() { launchctl print "$SERVICE" >/dev/null 2>&1; }

# Wait until the helper is gone: `bootout` returns while it's still quitting. Until then it can
# hold the board's port, and `bootstrap` fails.
stop_helper() {
    launchctl bootout "$SERVICE" || return
    local end=$((SECONDS + STOP_TIMEOUT_S))
    while loaded; do
        if ((SECONDS >= end)); then
            echo "The helper is still quitting after ${STOP_TIMEOUT_S}s. Check it with:" \
                "host/login-item.sh status" >&2
            return 1
        fi
        sleep 0.05
    done
}

install() {
    uv sync --project "$HOST_DIR" --quiet # so the first start doesn't have to
    write_agent
    write_app
    if ! login_items 'get the path of every login item' | grep -q "sidebox helper.app"; then
        login_items "make login item at end with properties {path:\"$APP\", hidden:true}" \
            >/dev/null || echo "Couldn't add the login item. Add '$APP' in System Settings >" \
            "General > Login Items yourself."
    fi
    if loaded; then stop_helper; fi
    launchctl bootstrap "$DOMAIN" "$PLIST"
    echo "Installed and started. Logs: $LOG"
}

uninstall() {
    launchctl bootout "$SERVICE" 2>/dev/null || true
    login_items 'delete login item "sidebox helper"' >/dev/null || true
    rm -rf "$APP" "$PLIST"
    echo "Stopped and removed."
}

status() {
    if ! loaded; then
        echo "Not running. Start it with: host/login-item.sh start (or install)"
        return
    fi
    launchctl print "$SERVICE" | grep -E '^[[:space:]]*(pid|last exit code) =' |
        sed -E 's/^[[:space:]]+/  /'
    echo "  log: $LOG"
}

case "${1:-}" in
install) install ;;
uninstall) uninstall ;;
start) launchctl bootstrap "$DOMAIN" "$PLIST" && echo "Started." ;;
stop) stop_helper && echo "Stopped until the next login (or: start)." ;;
restart) launchctl kickstart -k "$SERVICE" && echo "Restarted." ;;
status) status ;;
logs) tail -n 50 -f "$LOG" ;;
*)
    sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'
    exit 2
    ;;
esac
