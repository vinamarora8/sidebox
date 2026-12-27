#!/usr/bin/env bash
# Build the Mac app and put it into ~/Applications.
#
#   configurator/mac/build.sh             "Sidebox": has everything inside, and doesn't need the repo
#   configurator/mac/build.sh dev         "Sidebox Dev": reads the page from this checkout
#   configurator/mac/build.sh [dev] DIR   put it into DIR instead
#
# Needs Apple's developer tools, and uv and ESP-IDF (for Sidebox).
set -euo pipefail

REPO=$(cd "$(dirname "$0")/../.." && pwd)
NAME="Sidebox"
ID=local.sidebox.configurator
DEV=0
if [[ "${1:-}" == dev ]]; then
    DEV=1
    NAME="Sidebox Dev"
    ID=$ID.dev
    shift
fi
DEST=${1:-$HOME/Applications}

TMP=$(mktemp -d)
trap 'rm -rf "${TMP:?}"' EXIT
APP="$TMP/$NAME.app"
RESOURCES="$APP/Contents/Resources"
mkdir -p "$APP/Contents/MacOS" "$RESOURCES"

# In the About window: the commit it was built from, and when
COMMIT=$(git -C "$REPO" describe --always --dirty --exclude '*')
cat >"$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>$NAME</string>
    <key>CFBundleExecutable</key>
    <string>$NAME</string>
    <key>CFBundleIdentifier</key>
    <string>$ID</string>
    <key>CFBundleIconFile</key>
    <string>icon</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>$COMMIT</string>
    <key>CFBundleVersion</key>
    <string>$(date +%Y.%m.%d)</string>
    <key>NSAppleEventsUsageDescription</key>
    <string>Sidebox uses Apple events to show and control music playback.</string>
    <key>LSMinimumSystemVersion</key>
    <string>26.0</string>
</dict>
</plist>
PLIST

(cd "$REPO" && xcrun swiftc -swift-version 6 -warnings-as-errors -target "$(uname -m)-apple-macosx26.0" \
    -import-objc-header configurator/mac/Job.h -o "$APP/Contents/MacOS/$NAME" configurator/mac/*.swift)

mkdir "$TMP/icon.iconset"
for size in 16 32 128 256 512; do
    sips -s format png -Z $size "$REPO/assets/icon.svg" \
        --out "$TMP/icon.iconset/icon_${size}x$size.png" >/dev/null
    sips -s format png -Z $((size * 2)) "$REPO/assets/icon.svg" \
        --out "$TMP/icon.iconset/icon_${size}x$size@2x.png" >/dev/null
done
iconutil -c icns -o "$RESOURCES/icon.icns" "$TMP/icon.iconset"

if ((DEV)); then
    plutil -insert SideboxRepo -string "$REPO" "$APP/Contents/Info.plist"
else
    # Only this build needs ESP-IDF's Python and PATH.
    (
        if ! command -v idf.py >/dev/null; then
            if [[ ! -f ~/esp/esp-idf/export.sh ]]; then
                echo "ESP-IDF not found. See “Install the tools” in the README." >&2
                exit 1
            fi
            . ~/esp/esp-idf/export.sh >/dev/null
        fi
        idf.py -C "$REPO/firmware" build
    )
    # The same paths as in the repo, since the files refer to each other
    PAGE="$RESOURCES/configurator"
    # Only install it if it's missing: otherwise uv rewrites files in the one that's there, and all uv
    # projects on this Mac share it
    PYTHON=$(uv python find --managed-python 3.14 2>/dev/null) || {
        uv python install 3.14 --no-bin
        PYTHON=$(uv python find --managed-python 3.14)
    }
    "$PYTHON" -I -B -S "$REPO/configurator/mac/pack.py" "$APP/Contents"
    # sidebox.bin is for updates. A new board needs all of them (flash.py)
    (cd "$REPO/firmware/build" && rsync -R sidebox.bin bootloader/bootloader.bin \
        partition_table/partition-table.bin ota_data_initial.bin flasher_args.json \
        "$RESOURCES/firmware/build/")
    "$RESOURCES/python/bin/python3" -I -B -c \
        'from sidebox_host import update; print(update.image_hash(update.read_image(update.IMAGE)))' \
        >"$RESOURCES/firmware/hash"
    mkdir -p "$PAGE"
    cp "$REPO"/configurator/{index.html,*.css,*.js} "$PAGE"
    cp -R "$REPO/design" "$RESOURCES"
    for file in "$REPO"/widgets/*/design.{js,css}; do
        folder="$RESOURCES/widgets/$(basename "$(dirname "$file")")"
        mkdir -p "$folder"
        cp "$file" "$folder"
    done
    cp "$REPO/LICENSE" "$RESOURCES"
    "$RESOURCES/python/bin/python3" -I -B "$REPO/configurator/mac/licenses.py" \
        "$RESOURCES" "$REPO/firmware/build" >"$RESOURCES/THIRD_PARTY_LICENSES.txt"
fi

codesign --force --sign - "$APP" 2>/dev/null
codesign --verify --deep --strict "$APP"
mkdir -p "$DEST"
rm -rf "${DEST:?}/${NAME:?}.app"
mv "$APP" "$DEST"
echo "Built $DEST/$NAME.app ($COMMIT)"
if pgrep -qf "^$DEST/$NAME.app/Contents/MacOS/$NAME"; then
    echo "It's still running: quit it and open it again."
elif ((!DEV)); then
    echo "Open it once: that installs the helper, or updates it."
fi
