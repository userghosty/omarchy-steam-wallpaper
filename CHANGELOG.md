# Changelog

## 3.0.0-beta.1 (unreleased)

- Delete managed Workshop downloads and related video conversions from the context menu. Keep favorites and skip missing playlist and schedule entries.
- Run the catalog on Hyprland without Omarchy or keep the existing Omarchy bar widget and profile.
- Import local videos, reopen the resident catalog and resume persistent download queues.
- Save interface scale from 80% to 125% and retain individual FPS and quality overrides from v2.
- Coordinate playlist rotation, scheduled actions and renderer ownership across controllers.
- Recover interrupted profile saves and Gaming Mode transitions and stop orphaned background watchers.
- Keep multi-monitor layouts experimental. Live upgrade and licensed Workshop checks remain pending. See [handoff](docs/HANDOFF.md).

## 2.0.0

- Recheck fullscreen mode, theme generation and manual background changes before applying prepared automatic wallpapers.
- Enforce schedule, theme-binding and monitor-layout priority in the backend, including when the UI has stale state.
- Back off repeated automatic playback failures and avoid duplicate error notifications.
- Resume Workshop downloads when staged files remain, even if the content directory already contains a nonempty package.
- Cover interrupted downloader recovery, first-run background queries and legacy 1.8 settings with regression tests.

- Verified real SteamCMD download recovery, isolated plugin installation and upgrade from 1.8.0.

All features introduced in 2.0.0-beta.1 are included. Multi-monitor layouts remain experimental.

## 2.0.0-beta.1

### Performance and customization

- Monitor wallpaper CPU, RAM, GPU and VRAM, including device-wide GPU usage where process-level readings are unavailable.
- Run 15-second benchmarks, try reversible FPS and quality recommendations, and compare scene performance with a recorded or extracted video.
- Record scenes, trim recordings and export loop crossfades while preserving original media.
- Save per-wallpaper FPS and quality, edit renderer-supported author-defined scene properties, and choose Gaming, Balanced, Performance or Battery profiles with a reversible No profile mode.
- Rotate collections with a sequential or random playlist, schedule daily wallpaper changes, and bind wallpapers to Omarchy themes.
- Assign Workshop scenes and Workshop videos to individual monitors using linux-wallpaperengine. This feature is experimental and uses shared render settings.
- Persist the Workshop download queue, pause state and ordering across shell restarts; skip installed items and wait for an existing SteamCMD operation.
- Detect disabled Omarchy Background service before switching to a scene, and preserve working video playback when the service is disabled.

### Setup, playback and reliability

- Preview and confirm per-user SteamCMD and portable scene renderer installs. Verify archives before extraction and preserve configured paths.

- Choose the starting tab and check required tools in the first-run wizard. Existing users can reopen it from the catalog header.

- Check tool availability by feature from Settings or with `python plugin.py dependencies --json`.

- Retry unconfirmed playback every 30 seconds when the saved wallpaper is still selected. Avoid restarting scenes during a monitor query outage and respect a manual switch during scene lookup.
- Bound renderer IPC calls, close probe pipes after cancellation and reap video conversions when their progress channel closes. Keep the stall deadline after FFmpeg closes stdout.

- Show scene export storage separately in Settings and confirm cleanup of unchanged plugin copies removed from the library.

- Bound scene capture to 30 minutes and each frame to 45 seconds, including writes to a stalled FFmpeg pipe. Stop capture process groups on cancellation or failure.
- Keep existing recordings, extracted videos and cuts when exporting again with identical settings. New copies get numbered filenames and can be imported separately.

- Confirm the requested still, video or scene is actually playing on every monitor before reporting success or saving state; roll back to the previous wallpaper after a failed switch and recover after a shell restart or temporary Omarchy/OWE outage.
- Reconcile manual external background changes without overwriting them, keep native Omarchy theme intro/loop playback working, and show translated errors for playback, missing Omarchy and missing wallpaper sources.
- Use a plain backdrop copy for scene wallpapers so native theme intros do not conflict with the scene renderer, and recognize the portable renderer's `desktop` layer namespace.
- Restrict FFprobe and FFmpeg to local video inputs on playback and import. Use generated clips for personal previews and video-only cache files for playback.
- Animate visible Workshop GIFs before download. Choose automatic, hover-only or static thumbnails in Settings.
- Refine the catalog and settings windows: readable overlay buttons on any preview, a separate title row and larger footer buttons on cards, hover feedback, an active wallpaper badge and accent border, clearer active tabs and grouped filters, resource usage chips, and settings sections with explanations for FPS, quality, gaming mode and the video cache.

## 1.8.0

- Optionally limit the video cache and remove oldest unused converted copies after saving a limit or applying a wallpaper.
- Edit FPS, quality and scene options in a separate Settings window, manage the video cache there and reapply the active wallpaper directly.
- Queue Workshop downloads in order, remove waiting items, and retry or skip failed downloads.
- Organize downloaded and personal wallpapers into named local collections.
- Hover over thumbnails to preview local videos silently or play animated images. Click for full-screen preview. Qt Multimedia is required.

## 1.7.0

- Import MP4, WebM and MKV videos in My wallpapers with FFmpeg previews, no Steam account required.
- Scroll up or down over the bar icon to cycle through downloaded favorites.
- Browse the 50 most recently applied wallpapers in the History tab.
- Middle-click the bar icon to play a random downloaded favorite without repeating the active wallpaper.

## 1.6.0

- Mark downloaded wallpapers as favorites and find them in a dedicated tab. Favorites are saved locally.
- Restore a previous scene with its saved FPS, quality and scene options after a failed switch.
- Show estimated video conversion progress, allow cancelling it, and stop ffmpeg after two minutes without progress or 30 minutes total.
- Show the video cache size and clear unused copies while keeping the active wallpaper's cached video.

## 1.5.0

- Add scene playback and rendering settings, including fullscreen and battery pause, post-processing, shadows, volumetric lighting and MSAA.
- Start rendering before activating battery pause so the first frame can confirm readiness.
- Check scene renderer support before switching wallpapers and keep the current scene running when settings are unsupported.
- Show an estimated Workshop download percentage when temporary file growth and item size are available.
- Configure FPS and quality for scene and video wallpapers. Video settings create a cached copy using ffmpeg.

## 1.4.0

- Filter the online Workshop catalog by genre and resolution alongside type and age-rating filters.

## 1.3.0

- Filter the Steam Workshop catalog by wallpaper type and age-rating tag, including combinations with search and pagination.
- Filter downloaded wallpapers by type. Age-rating filters apply to the online catalog.
- Preserve Steam's content restrictions and display only results returned by Steam.

## 1.2.0

- Open the Steam Workshop catalog in a separate window with large previews. Left-clicking the bar icon still toggles between the selected wallpaper and the previous desktop background.
- Search the catalog by name or enter a Workshop link or ID to download or apply an item. Use the Downloaded tab to filter wallpapers already in the local library.
- Show the currently active wallpaper in the window. Use Ctrl+F to focus the search field and Esc to close the window.
- Add a catalog screenshot and an update troubleshooting note to the English and Russian READMEs.

## 1.1.0

- First public release of the Omarchy bar widget, with Workshop browsing, SteamCMD downloads, and support for local video and scene wallpapers.
- Use default arguments when opening the Steam catalog without a query.
- Launch scenes with options supported by the system linux-wallpaperengine build.
- Report when Python is missing and document how to update and uninstall the plugin.
