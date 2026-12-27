# Linux Live Wallpaper Manager · development preview

This branch keeps the Omarchy plugin and adds a standalone catalog. It runs from the working tree. Keep that directory in place while using the launcher. No Steam account is needed for personal videos.

## Start from a terminal

Use Python 3.9+, Quickshell (`qs`), Qt 6 Quick Controls, Dialogs and Multimedia with working codecs. Video playback needs FFmpeg and ffprobe, a running Hyprland Wayland session with hyprctl, layer shell, and a systemd user manager with systemd-run and systemd-notify. Use a case-sensitive filesystem for the separate `Ui` and `ui` directories.

```sh
./linux-live-wallpaper --help
./linux-live-wallpaper
```

The default launcher tab is local. A saved setup choice takes precedence. Open **My wallpapers → Add video**, choose an MP4, MKV or WebM, and apply it. **Toggle playback** releases the manager's layer or starts the last selection again. A different animated background service may keep consuming resources underneath. The manager does not stop it.

Closing the window keeps the queue and fullscreen event handler alive. Launch again to reopen it. Use `./linux-live-wallpaper --quit` to exit the catalog process. Toggle playback off first if you also want to stop rendering. Queue entries persist in download-queue.json. Reopen the manager to resume pending work. Running CLI commands alone does not start the resident event handler.

## Desktop entry

From the checkout, install a user launcher and menu entry. The graphical session must include `$HOME/.local/bin` on PATH. Both links refuse to overwrite existing files. Run the commands from the same checkout when uninstalling.

```sh
mkdir -p "$HOME/.local/bin" "${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ln -sT "$PWD/linux-live-wallpaper" "$HOME/.local/bin/linux-live-wallpaper"
ln -sT "$PWD/linux-live-wallpaper.desktop" "${XDG_DATA_HOME:-$HOME/.local/share}/applications/linux-live-wallpaper.desktop"
```

To uninstall, stop playback and quit the manager. These checks remove only links pointing at this checkout. A desktop file copied using earlier instructions requires separate inspection. The checkout, cache and personal data remain untouched.

```sh
launcher="$HOME/.local/bin/linux-live-wallpaper"
entry="${XDG_DATA_HOME:-$HOME/.local/share}/applications/linux-live-wallpaper.desktop"
if [ "$(readlink "$launcher")" = "$PWD/linux-live-wallpaper" ]; then unlink "$launcher"; fi
if [ "$(readlink "$entry")" = "$PWD/linux-live-wallpaper.desktop" ]; then unlink "$entry"; fi
```

## Profiles and data

The launcher detects Omarchy by its command and current theme directory in a Hyprland session. Otherwise it selects Hyprland when both session variables are present, or offline for library operations. Override detection for an individual launch with `LWM_DESKTOP=hyprland`, `omarchy` or `offline`. Quit a resident catalog before changing profiles. Direct `python plugin.py` calls default to Omarchy. Existing plugin settings and the bar manifest are unchanged.

Standalone uses `$XDG_CONFIG_HOME/linux-live-wallpaper/config.json`, `$XDG_STATE_HOME/linux-live-wallpaper/` and `$XDG_CACHE_HOME/linux-live-wallpaper/thumbnails/`. Defaults are under `~/.config`, `~/.local/state` and `~/.cache`. No automatic migration or credential copying occurs. The optional JSON keys `steam_roots`, `steamcmd`, `renderer` and `assets` follow the plugin configuration. The theme fallback belongs to Omarchy.

```sh
./linux-live-wallpaper list
id=$(./linux-live-wallpaper import-video "/absolute/path/to/clip.mp4")
./linux-live-wallpaper apply "$id"
./linux-live-wallpaper status --json
./linux-live-wallpaper toggle
```

Workshop browsing uses curl. Downloads require SteamCMD and a valid Wallpaper Engine license. Set TERMINAL to an executable accepting `-e` or use `./linux-live-wallpaper steam-signin` interactively. Steam links require Steam. Notifications use notify-send if installed. Scenes need linux-wallpaperengine and Wallpaper Engine assets. Options depend on the renderer build. Web and application projects are unsupported.

## Current boundaries

- A single selection spans the outputs by default. Per-output Workshop assignments use the scene renderer. Video follows Quickshell screens. Scenes use the output list at startup. Reapply a scene after monitor changes.
- In standalone Hyprland, fullscreen on any visible output affects all outputs. The Omarchy profile waits for all visible independent outputs. Video pause uses Quickshell IPC. Gaming replaces video or a prepared scene with a still and restores it on exit. Reapply scenes after changing quality or fullscreen settings. Battery controls apply to scenes.
- The standalone profile shares history across sessions and rejects playback changes while another session owns an active renderer. It does not automatically start after login. Reopen the catalog and toggle to restart a stopped selection.
- Tests used nested Hyprland on an Omarchy host. Clean distribution installs, physical multi-GPU setups, KDE Plasma and GNOME remain unverified. See [test evidence](TESTING.md#standalone-preview).
