# Releasing

How we make a release, e.g. `v0.0.6`. Once it's published, [a workflow](.github/workflows/release.yml) builds Sidebox from the tag, with the helper and the firmware in it, and attaches it as `Sidebox.dmg`.

1. Bump the helper's version in a PR of its own (`chore: Set the helper's version to 0.0.6`). Only `host/pyproject.toml` and `host/uv.lock` change. Nothing reads it yet, but it should match the tag.
2. Once that's merged, update `main`. Check that you have [ESP-IDF v5.5.6 and ccache](docs/development.md#tools) before you build. A different ESP-IDF version or a build without ccache gives a different firmware hash.
   ```bash
   . ~/esp/esp-idf/export.sh
   idf.py --version
   ccache --version
   ```
3. Run `tools/check.sh`.
4. Build Sidebox and update the board with it. Check that the board reconnects.
   ```bash
   configurator/mac/build.sh
   cut -c1-12 ~/Applications/Sidebox.app/Contents/Resources/firmware/hash   # for the notes
   ```
5. If this release changes how we build, sign or install Sidebox, [test a pre-release](#testing-a-pre-release) first.
6. On GitHub, draft a release with a new tag `v0.0.6` on the bump's merge commit and the [notes below](#the-notes). Save it as a draft.
7. Read it over, then publish it from the release's page. That's when GitHub makes the tag. (To be done by a human, not an agent.)
8. Wait for the **Release** workflow, and check that `Sidebox.dmg` is on the release and that the firmware hash in the run's summary matches the notes. If the workflow failed, re-run it from the Actions tab.

## Testing a pre-release

1. Draft a release on the same commit with the tag `v0.0.6-rc.1`. Check **Set as a pre-release**. A human reviews and publishes it. The **Release** workflow attaches `Sidebox.dmg` to it too. It won't become the latest release.
2. In a browser, download `Sidebox.dmg` from **Assets** on the pre-release page. The download link in the README still points to the latest release. A local build skips the check macOS makes on a browser download.
3. In the local build, choose **Sidebox → Uninstall Helper…** and click **Uninstall**. This quits Sidebox and makes sure the old helper can't connect to the board during the test. Move `~/Applications/Sidebox.app` to the Trash.
4. Follow the [Quick start](README.md#quick-start) with the disk image you downloaded. After **Open Anyway**, check that the helper starts and the sidebox connects over **USB OTG**.

## The notes

- One sentence on what's new.
- **What's new:** a bullet per feature, with its PRs: "**Slack buttons:** open a workspace... (#96, #97)".
- **Firmware:** its hash (`5272226bc56b`), so you can tell if your board runs it.
- **To install:** a link to the [Quick start](README.md#quick-start) at this tag, e.g. `https://github.com/vinamarora8/sidebox/blob/v0.0.6/README.md#quick-start`.
- **If you're updating from v0.0.5:** a link to [Updating](README.md#updating) at this tag, and whether the firmware changed. Check the [cases that need a UART flash](docs/firmware.md#when-to-flash-over-uart), and say so if one applies.
- **Full changelog:** `https://github.com/vinamarora8/sidebox/compare/v0.0.5...v0.0.6`
