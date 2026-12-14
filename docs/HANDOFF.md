# Development handoff

## Current state

The latest release is v1.4.0. The plugin runs as an Omarchy bar widget and opens a separate Workshop catalog window on right-click. Left-click toggles the selected wallpaper and the previous background.

The catalog supports search, downloaded wallpapers, type and age-rating filters, and online genre and resolution filters. Steam supplies the tags and can restrict the results it returns. Local downloads can be filtered by type.

Omarchy Marketplace update request [#18263](https://github.com/omacom/omarchy-plugin-marketplace/issues/18263) was open and awaiting manual review when this handoff was written. It targets the v1.4.0 release commit. Check the issue for its current status before submitting another update.

## Continue on another computer

Clone the repository into a separate project directory:

```bash
mkdir -p ~/Codex-проекты
git clone https://github.com/userghosty/omarchy-steam-wallpaper.git ~/Codex-проекты/omarchy-steam-wallpaper
cd ~/Codex-проекты/omarchy-steam-wallpaper
```

See the root README for installation, optional SteamCMD and renderer setup, and configurable paths. These tools, Wallpaper Engine assets, downloaded wallpapers, account sessions, and machine-specific settings are external to this repository. Configure or sign in again on the laptop as needed.

Run the checks in [TESTING.md](TESTING.md). UI and playback checks need a working Omarchy session. The previous manual checks were performed on a desktop PC; a clean installation on the laptop has not yet been verified.

## Next investigation: download progress

The current UI reports license checking and downloading, but does not calculate a percentage. During experiments on the desktop PC:

- SteamCMD's output for a 135 MB item did not provide a stream of usable progress values.
- For a new 260 MB item, files under `steamapps/workshop/downloads/431960/<item-id>/` grew gradually, then appeared in the local library. A second 230 MB item grew over multiple samples and contained three files.
- Re-requesting an installed item completed without a temporary directory.
- A 29.7 MB item also grew in its own ID directory. An attempt to simulate another concurrent download with a temporary directory was inconclusive because Steam changed the shared download directory during the test.

The Workshop page reports an item size, but do not assume that bytes written to temporary files always equal network bytes or the expected final size. Updates, retries, preallocation, multiple libraries, cleanup, and concurrent Steam activity need verification. The displayed value should be an estimate unless exact semantics are established; handle unknown size and already-installed items without inventing a percentage.

Valve's `ISteamUGC::GetItemDownloadInfo` may provide downloaded and total bytes, but it is not established whether a separate process can observe a SteamCMD download or what integration and dependencies it requires. Any new dependency requires the project owner's approval.

The prototype investigation modified no project runtime code. Test wallpapers downloaded during research remain in the desktop PC's Steam library and are not part of this repository.
