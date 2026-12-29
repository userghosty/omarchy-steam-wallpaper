# Steam Workshop Wallpaper for Omarchy

English | [Русский](README.ru.md)

**3.0.0-beta.1** · Right-click a downloaded Workshop wallpaper to delete its managed files and cached video copies. Favorites survive. [Installation, limits and recovery](docs/RELEASE-3.0.0-beta.1.md).

**Standalone preview** · Run `./linux-live-wallpaper` from this branch to open the catalog without the Omarchy bar. See [installation and test limits](docs/STANDALONE.md).

Browse, download, and apply Wallpaper Engine wallpapers from your Omarchy bar.

https://github.com/user-attachments/assets/9eeb9e22-c62f-4191-a70e-7ea2d26ed87e

[Download the trailer in Full HD](https://github.com/userghosty/omarchy-steam-wallpaper/releases/download/v2.0.0/Flow-Rice-Polished.mp4)
[Marketplace](https://plugins.omarchy.org/plugin.html?id=kaba4ok.live-wallpaper) · [Releases](https://github.com/userghosty/omarchy-steam-wallpaper/releases) · [Changelog](CHANGELOG.md)

**Development snapshot:** 3.0.0-beta.1 (unreleased). See [handoff](docs/HANDOFF.md).

**Stable release:** v2.0.0. Multi-monitor layouts remain experimental and currently support Workshop scenes and videos. See [testing notes](docs/TESTING.md) for verified scenarios and remaining hardware and clean-OS coverage.

![Steam Workshop Wallpaper catalog](docs/images/catalog.png)

*The screenshots use original demo artwork. Workshop results vary.*

## Features

- Open **Monitors** to assign downloaded Workshop scenes or Workshop videos to individual displays using linux-wallpaperengine. Unassigned and newly connected displays use the first selected wallpaper. Global renderer settings apply to the layout. Apply a regular wallpaper to exit the layout. Automatic playlist and schedule rotation pauses while the layout is active.
- Open **Scene properties** from a scene’s individual settings to edit author-defined booleans, sliders, choices and colors supported by the renderer. Save and reapply. Reset restores the authored defaults.
- In a wallpaper’s individual settings, choose **Bind to current theme**. The wallpaper will be restored when that Omarchy theme is activated again. Use **Unbind from theme** to remove the association.
- Browse and search the Steam Workshop by name, link, or ID.
- Filter by type, age rating, genre, and resolution, or sort by popularity and date.
- Download wallpapers with SteamCMD and see estimated progress when available.
- Apply video and scene wallpapers from your local library.
- In Collections, open **Schedule**, select a daily time and a wallpaper or collection, save each entry, and enable the schedule. Collection entries select the first available member. Scheduled changes take priority over playlist rotation and wait until fullscreen playback ends.
- Choose a playback profile in Settings. Gaming unloads wallpapers in fullscreen at a 30 FPS desktop limit. Balanced caps playback at 30 FPS and Performance at 60 FPS. Battery uses 15 FPS at medium quality and pauses scenes on battery. Save and reapply. Per-wallpaper FPS and quality take precedence. Choose **No profile** to restore your previous settings, even after switching profiles or restarting.
- Click the gear beside a downloaded wallpaper title to set its FPS and quality. Reapply the wallpaper to use the new values. Click the FPS label and select **Use global settings** to remove the override.
- Run a 15-second benchmark from the catalog to see average and peak CPU, RAM, GPU and VRAM usage. Whole-device readings include other applications.
- Try suggested FPS or quality changes for the current playback, compare averages automatically and restore the original settings. Suggestions use at least five wallpaper-specific readings averaging 20% CPU (one core) or 25% GPU. Reapplying from the catalog uses global settings.
- In **My wallpapers**, open **Trim** on a scene recording and choose a **Loop crossfade** of 250, 500 or 1000 ms. Save a separate copy to see the blend. The selection must be at least three times the transition length and the copy is shorter by about one transition.
- After benchmarking a scene, select its recording, trimmed clip or extracted video and choose **Compare with video**. The plugin switches temporarily, samples for 15 seconds and restores the scene. Keep other applications unchanged during both measurements.
- Adjust quality and FPS, and toggle back to your previous background from the bar.

Tested on Omarchy 4.6.1 with Hyprland (x86_64). The installation command below installs the current `main` branch.

Mark downloaded wallpapers with a star to collect them in the **Favorites** tab. Favorites are saved locally.

![My wallpapers with favorites and the active wallpaper](docs/images/personal.png)

## Install

The widget requires Qt Multimedia to load the widget. On Arch, install `qt6-multimedia` and a playback backend such as `qt6-multimedia-ffmpeg` if missing.

On Omarchy, run

```bash
omarchy plugin add https://github.com/userghosty/omarchy-steam-wallpaper.git --enable
```

Omarchy asks for confirmation and, when run interactively, offers a position on the bar. The command refuses to install if a plugin with the same ID already exists. For an existing git-managed installation, use `omarchy plugin update kaba4ok.live-wallpaper`. If the existing plugin was installed manually, back up its files and settings before replacing it; see the upgrade notes below.

If the catalog does not open after an update, run `omarchy restart shell` to reload the installed QML.

For a local checkout, copy the plugin files, including the `core/`, `ui/` and `i18n/` directories, to `~/.config/omarchy/plugins/kaba4ok.live-wallpaper/` and run

```bash
omarchy plugin validate ~/.config/omarchy/plugins/kaba4ok.live-wallpaper
omarchy-shell shell rescanPlugins
omarchy plugin enable kaba4ok.live-wallpaper --section right
```

The widget's scripts use Python 3.9 or later, curl, and inotifywait. Omarchy and SteamCMD have their own dependencies, including Bash. Steam is needed for opening a Workshop page from the widget.

The widget checks for Python, curl, and inotifywait when opened. On Omarchy, install the widget's dependencies with `sudo pacman -S python curl inotify-tools`. Python runs the widget scripts, curl loads the catalog, and inotifywait detects background changes. SteamCMD and the scene renderer are optional and are only needed for their respective features, as described below.

Open **Settings → Diagnostics → Check dependencies** to see missing tools for the catalog, local video, Workshop downloads, scenes and recording. Local video needs FFmpeg and FFprobe. Downloads need SteamCMD. If the assets folder is missing, check your Wallpaper Engine installation and the **Custom paths** section.

From the plugin directory, run `python plugin.py dependencies --json`. An empty list means the checked tools were found. The recording check runs the renderer with `--help`. It does not test Steam login, licensing, playback or GPU compatibility.

### Install tools from the wizard

Choose Workshop or downloaded scenes in **Get started**. When the relevant program is missing, open its setup preview to review the archive URL, size, destination and command. Only **Download and install** starts the transfer. This requires Linux x86_64, curl and Python with `tarfile.data_filter`. No administrator privileges are needed.

- The [Valve SteamCMD bootstrapper](https://developer.valvesoftware.com/wiki/SteamCMD) goes in `~/.local/opt/steam-workshop-steamcmd`. It needs 32-bit libraries. SteamCMD handles first-run updates and sign-in.
- [linux-wallpaperengine v0.9.12 Generic Portable](https://github.com/WallpaperEngineLover/linux-wallpaperengine-kde/releases/tag/v0.9.12) goes in `~/.local/opt/steam-workshop-renderer`. Install Wallpaper Engine through Steam separately to supply scene assets.

The wizard checks a pinned SHA-256 digest before extraction. A changed archive requires a new digest in the plugin. Existing directories and custom paths are preserved. Removing the plugin leaves these tools and SteamCMD data in place.

### Upgrading from an older custom installation

This version uses its own playback and SteamCMD account state; it does not automatically import settings or the last selection from older custom versions. After upgrading, choose a wallpaper from **Downloaded** before using the left-click toggle, and sign in to SteamCMD again if prompted. Downloaded Workshop files remain in their Steam library. Hard-coded renderer paths may need to be configured again. Custom mappings from a Workshop item to a separate local video are not supported by this version.

## Use

Choose **Settings → General → Interface scale** (80–125%) and save. Select 100% to reset. The catalog limits zoom on smaller screens to keep controls in view. Wallpaper size and the Omarchy bar are unaffected.

When you first open the catalog, **Get started** offers three starting tabs. Local videos open **My wallpapers**, Workshop opens **Catalog**, and installed scenes open **Downloaded**. The wizard checks dependencies without installing packages or signing in to Steam.

**Save and open** remembers the starting tab for the first visit after each shell restart. **Skip** keeps the catalog as the default. Esc closes the wizard without saving. If you already have settings or a library, select **Get started** in the catalog header to change the starting tab.

1. **Right-click** the picture icon in the top bar to open the Steam Workshop catalog in a separate window.
2. Open **Downloaded** for items in your Steam library, or **Catalog** to browse and search Steam. The search field also accepts a Workshop URL or item ID. Press **Ctrl+F** to focus it or **Esc** to close the window.
3. Choose **Apply** for a downloaded item. **Left-click** the bar icon to switch between the last wallpaper you applied with the widget and the wallpaper it replaced.
4. **Middle-click** the bar icon to play a random downloaded favorite. The current wallpaper stays in place if it is the only available favorite.

5. **Scroll up or down** over the bar icon to cycle forward or backward through favorites in the order you starred them. The list wraps at both ends.

**Download queue** — start a download, then use **Queue** on more cards or paste a Workshop ID or link. Downloads run one at a time in selection order. Select a waiting title to remove it, or clear all waiting items without interrupting the current download. On failure, retry or skip the current item. After SteamCMD sign-in, reopen the catalog and press **Retry**. Closing the catalog keeps the queue running. The queue survives shell restarts and reboots. It waits for an existing SteamCMD operation, skips installed items and resumes unfinished downloads in order. Failed jobs stay paused until you retry or skip them.

**Collections** opens your saved groups. Use **+** on a downloaded or personal wallpaper to add it to one or more groups, or create a group with that wallpaper. Open a collection to search and filter it. Select any other tab to leave it. Deleting a collection requires a second click and keeps your files and favorites intact.

**Preview** requires Qt Multimedia (`qt6-multimedia` on Arch) and its playback backend. Visible Workshop thumbnails animate by default when the author supplied a GIF. Choose **Settings → Thumbnail animation** to switch between Always, On hover (350 ms) and Off. Local videos only play silently on hover unless previews are off. The separate 128 MiB thumbnail cache stores images up to 8 MiB each without downloading Workshop projects. Click the thumbnail to open it full screen. Click again or press Esc to return. Scenes and Workshop items without a local video use their preview image, which can be static. Previewing leaves your desktop background unchanged.

**My wallpapers → Add video** imports MP4, WebM and MKV files without Steam. FFmpeg creates a still and a silent preview of up to six seconds. Re-import older entries to enable animated previews. Playback uses a cached video-only copy, even without custom quality settings. Without those settings the stream is copied without re-encoding. Allow extra disk space for the copy. The library stores a reference to the original, so keep the file in place. Use **×** on a local card to remove the reference and preview. Switch away from an active video first. The original file stays on disk. Favorites, history, quality and FPS work with personal videos too.

**History** shows the last 50 distinct wallpapers applied through the widget, newest first. Only items still in your local library appear.

The catalog supports sorting by newest or popularity over the last day, week, month, or year, along with genre and resolution filters. Use the type and age-rating controls above the catalog to narrow Steam results. The Downloaded tab supports filtering by type. Age ratings use Steam's tags and are unavailable for local items. Steam may restrict results according to its own content policies. Each rating selects that exact Steam tag, and tag accuracy depends on Workshop metadata.

### Quality and frame rate

Open **Settings** in the catalog header, choose quality and an FPS limit, and select **Save**. Use **Reapply** on the active card to use the new settings. Cancel or Esc discards unsaved edits. Clearing the video cache takes effect immediately. Videos require `ffmpeg` and `ffprobe`: the first application creates a transcoded copy in the plugin state directory (`~/.local/state/omarchy/kaba4ok.live-wallpaper/video-cache`). This takes time and disk space; the original Steam file is unchanged. Reapplying the same settings reuses the copy. Unused copies can be removed manually when not in use. Quality reduces video dimensions, and the frame rate is never raised above the source. During conversion the catalog shows an estimated percentage and a cancel button. Conversion stops after two minutes without progress or 30 minutes total; the original wallpaper remains unchanged. The settings window shows the video cache size and can clear unused copies; the active and previous wallpaper copies are kept. The optional **Cache limit** defaults to **Unlimited**. Choose 512 MiB or 1, 2, 5 or 10 GiB. Saving a limit or successfully applying a wallpaper removes the oldest unused converted copies first. Protected files can keep the cache above the limit, and conversion may temporarily require more space.

When possible, the widget estimates download progress by comparing temporary file sizes with the size reported by Steam. If the data is missing or ambiguous, it only shows the downloading status.

### Download in the widget

Install [Valve SteamCMD](https://developer.valvesoftware.com/wiki/SteamCMD) and make the `steamcmd` executable available on your session's PATH, or configure its absolute path below. The official Linux archive provides a launcher named `steamcmd.sh`.

When prompted, choose **Sign in to SteamCMD**. Enter your login and any Steam Guard confirmation in the SteamCMD terminal. Use a Steam account that owns Wallpaper Engine. The widget checks for an active license for app `431960` before each download. Newly downloaded files appear in **Downloaded**. You can also subscribe on an item's page in the Steam client.

The plugin checks whether the selected scene options are supported before switching wallpapers. If they are unavailable, choose full quality and default scene options or install a compatible renderer.

The **Scene settings** section in **Settings** controls fullscreen and battery pause, post-processing, shadows, volumetric lighting, and anti-aliasing. Reapply the scene after saving. These options do not control videos, and individual options depend on the linux-wallpaperengine version.

### Apply scene wallpapers

Omarchy plays supported video files directly. Scenes and still-background switching require the built-in Omarchy Background service (omarchy.background) to be enabled. For Workshop scenes, install the [generic portable release of linux-wallpaperengine](https://github.com/WallpaperEngineLover/linux-wallpaperengine-kde/releases) and install Wallpaper Engine in Steam so its assets are present. The generic portable renderer has been tested at version `v0.9.12`. Put its launcher on your session's PATH or configure the absolute path to the launcher. Keep the release files next to it as packaged.

Scene rendering depends on graphics drivers and the effects the Linux renderer supports. The widget handles scene and video projects. Web and application projects are outside its scope.

The renderer is also detected at `~/.local/opt/steam-workshop-renderer/linux-wallpaperengine`. A configured renderer path takes priority, followed by PATH and this location. Other installation locations require an explicit path in the configuration below.

### Recordings and optimized videos

**Settings → Recordings and optimized videos** shows the total size of MP4 files in `optimized`. The video cache limit does not apply to these files.

Remove unwanted recordings, cuts or extracted videos from the library first. Open Settings, select **Free** and check the amount. **Delete from disk** permanently removes all eligible copies immediately. Cancelling Settings cannot undo this action.

Library files, current and restore wallpapers, modified exports and older files without plugin metadata stay on disk. If the selection changes, select **Refresh** and review the amount again.

## Uninstall

Restore your previous background with the widget if a Workshop wallpaper is active. Then run `omarchy plugin remove kaba4ok.live-wallpaper`. Steam retains the downloaded Workshop items.

## Custom paths

Steam libraries from the standard native, Flatpak and Snap directories and Steam's `libraryfolders.vdf` are discovered automatically. To override paths, create `${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/steam-wallpaper.json`. All keys are optional.

```json
{
  "steamcmd": "/absolute/path/to/steamcmd.sh",
  "renderer": "/absolute/path/to/linux-wallpaperengine",
  "assets": "/absolute/path/to/steamapps/common/wallpaper_engine/assets",
  "steam_roots": ["/mnt/games/SteamLibrary"],
  "fallback": "/absolute/path/to/static-wallpaper.jpg"
}
```

Each `steam_roots` entry contains a `steamapps` directory. When a scene needs a still background, the widget uses your current still, the configured fallback, or a still from the active Omarchy theme.

The plugin saves the SteamCMD account name and its playback state in the user state directory. SteamCMD manages its own login session. The source distribution contains the widget and its scripts. The Steam tools, Wallpaper Engine assets, and Workshop items are obtained separately.

## Development

[Architecture](docs/ARCHITECTURE.md) · [Testing](docs/TESTING.md) · [Roadmap](docs/ROADMAP.md) · [Handoff](docs/HANDOFF.md)
