# Development handoff

## Standalone branch

See [standalone setup](STANDALONE.md) and [migration audit](ARCHITECTURE.md). The shared controller now owns the queue.

## Original plugin state

Version 1.8.0 includes hover and full-screen previews, local collections, a sequential download queue, a settings window and an optional video cache limit. The queue lives in the widget and resets when the shell restarts. The plugin runs as an Omarchy bar widget and opens a separate Workshop catalog window on right-click. Left-click toggles the selected wallpaper and the previous background.

Playback now verifies the desktop before reporting success or saving state and rolls back failed switches. It confirms the background link, layers on every active monitor, OWE readiness and render status for videos, native Omarchy theme intro/loop clips for animated theme stills, and the scene service plus renderer layer (`linux-wallpaperengine` or the portable release's `desktop` namespace). `status` performs one lock-protected reconciliation: matching wallpapers recover after a shell restart or temporary outage, while manual external changes are preserved. Scene activation uses a plain copy of a theme still with intro/loop clips in the plugin state directory so native theme intros do not collide with the scene renderer. Playback, missing-Omarchy and missing-source errors map to exit codes 14–16 with English and Russian widget messages.

On 2026-12-18 the checkout was verified live with a baseline video: theme still intro/loop toggle, video apply, scene apply/reapply/toggle, manual animated and plain background changes, forced shell unsuspend and `omarchy restart shell` recovery. The baseline link and `playback.json` were restored afterwards. The installed plugin was not replaced. See [TESTING.md](TESTING.md) for the automated and live coverage and remaining live checks.

The catalog supports search, downloaded wallpapers, type and age-rating filters, and online genre and resolution filters. Steam supplies the tags and can restrict the results it returns. Local downloads can be filtered by type.

Downloaded wallpapers can be marked with a star and collected in the Favorites tab. The list is stored in the plugin state directory. Commit `3eaf072` added this feature; it is listed under `1.6.0` in the changelog.

Omarchy Marketplace update request [#18263](https://github.com/omacom/omarchy-plugin-marketplace/issues/18263) was open and awaiting manual review when this handoff was updated. It targets commit `e9d4b8b` (the v1.5.0 release preparation), although its title still mentions v1.3.0. Check the issue for its current status before submitting another update. Do not edit the issue or the marketplace page without the project owner's explicit permission.

## Continue on another computer

Clone the repository into a separate project directory:

```bash
mkdir -p ~/Codex-проекты
git clone https://github.com/userghosty/omarchy-steam-wallpaper.git ~/Codex-проекты/omarchy-steam-wallpaper
cd ~/Codex-проекты/omarchy-steam-wallpaper
```

See the root README for installation, optional SteamCMD and renderer setup, and configurable paths. These tools, Wallpaper Engine assets, downloaded wallpapers, account sessions, and machine-specific settings are external to this repository. Configure or sign in again on the laptop as needed.

Run the checks in [TESTING.md](TESTING.md). UI and playback checks need a working Omarchy session. The previous manual checks were performed on a desktop PC; a clean installation on the laptop has not yet been verified.

The installed plugin on this machine had no user-specific runtime changes: its QML, `core/` and `i18n/` files matched this checkout. Its manifest, README and docs were older. It was not updated during this handoff refresh.

## Download progress: current approach and remaining questions

The catalog window shows an estimated percentage while SteamCMD is downloading. The estimate compares the growth of temporary files under the Workshop download directory with the item size reported by the Workshop page; it is hidden when the size is unknown or ambiguous. Automated tests cover progress and error handling without a Steam account.

Do not treat the displayed percentage as exact network progress. Updates, retries, preallocation, multiple libraries, cleanup, and concurrent Steam activity can change how those files grow. A real download on the desktop PC showed values from 28% to 99% and completed successfully; see [TESTING.md](TESTING.md).

Valve's `ISteamUGC::GetItemDownloadInfo` may provide downloaded and total bytes, but it is not established whether a separate process can observe a SteamCMD download through that API. Any new dependency requires the project owner's approval.
