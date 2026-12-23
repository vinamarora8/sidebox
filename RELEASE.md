# Releasing

How we make a release, e.g. `v0.0.4`. Once it's published, [a workflow](.github/workflows/release.yml) builds Sidebox from the tag, with the helper and the firmware in it, and attaches it as `Sidebox.dmg`.

1. Bump the helper's version in a PR of its own (`chore: Set the helper's version to 0.0.4`). Only `host/pyproject.toml` and `host/uv.lock` change. Nothing reads it yet, but it should match the tag.
2. Once that's merged, update `main` and run `tools/check.sh`.
3. Check that you have the ESP-IDF from [the quick start](README.md#1-install-the-tools) (`idf.py --version`). Another version gives other firmware, so the hash in the notes wouldn't match.
4. Build Sidebox and update the board with it. This is the last check that an update works.
   ```bash
   configurator/mac/build.sh
   cut -c1-12 ~/Applications/Sidebox.app/Contents/Resources/firmware/hash   # for the notes
   ```
5. On GitHub, draft a new release: a new tag `v0.0.4` on the bump's merge commit, and the notes below. Save it as a draft.
6. Read it over, then publish it from the release's page. That's when GitHub makes the tag. (To be done by a human, not an agent.)
7. Wait for the **Release** workflow, and check that `Sidebox.dmg` is on the release and that the firmware hash in the run's summary matches the notes. If the workflow failed, re-run it from the Actions tab.

## The notes

- One sentence on what's new.
- **What's new:** a bullet per feature, with its PRs: "**Slack buttons:** open a workspace... (#96, #97)".
- **Firmware:** its hash (`5272226bc56b`), so you can tell if your board runs it.
- **To install:** a link to the Quick start at this tag. A new board still has to be flashed from a checkout once.
- **If you're updating from v0.0.3:** usually "Install the new Sidebox and open it. It updates the helper, and asks to update the firmware.", with the [steps](#installing-the-disk-image). Check the [cases that need a UART flash](docs/firmware.md#when-to-flash-over-uart), and say so if one applies.
- **Full changelog:** `https://github.com/vinamarora8/sidebox/compare/v0.0.3...v0.0.4`

## Installing the disk image

1. Quit Sidebox. If you've built it before, delete `~/Applications/Sidebox.app`, so there aren't two.
2. Download the disk image and open it.
   ```bash
   gh release download v0.0.4 --repo vinamarora8/sidebox --pattern Sidebox.dmg --dir /tmp --clobber
   open /tmp/Sidebox.dmg
   ```
3. Drag Sidebox onto Applications, and replace the one that's there. Eject the disk image and open Sidebox from Applications.

Sidebox isn't notarized by Apple, so macOS blocks a copy that a browser downloaded. If you didn't use `gh`, run `xattr -dr com.apple.quarantine /Applications/Sidebox.app` before you open it. It needs a Mac with Apple silicon.
