# Releasing

How I make a release, e.g. `v0.0.4`. Releases are source code only. The notes link to the build instructions on `main`.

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

## The notes

- One sentence on what's new.
- **What's new:** a bullet per feature, with its PRs: "**Slack buttons:** open a workspace... (#96, #97)".
- **Firmware:** its hash (`5272226bc56b`), so you can tell if your board runs it.
- **To install:** a link to the [quick start on `main`](https://github.com/vinamarora8/sidebox/blob/main/README.md#quick-start).
- **If you're updating from v0.0.3:** usually "Build Sidebox and open it. It updates the helper, and asks to update the firmware." Check the [cases that need a UART flash](docs/firmware.md#when-to-flash-over-uart), and say so if one applies.
- **Full changelog:** `https://github.com/vinamarora8/sidebox/compare/v0.0.3...v0.0.4`
