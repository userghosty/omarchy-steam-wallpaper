# Linux Live Wallpaper Manager 3.0.0-beta.1

This beta brings the Workshop catalog to standalone Hyprland and keeps the Omarchy bar plugin. It adds local video imports, persistent downloads, playlists, schedules and per-wallpaper rendering settings.

## Remove a download

Right-click a downloaded Workshop card and choose **Delete download**. Check the title and total bytes, including matching video conversions. Cancel to leave the files in place. Confirming permanently deletes the managed copy. An active layout stops on all displays. Omarchy switches to a still image and standalone releases its layer. If switching fails, the download stays on disk.

Favorites, collection membership and schedules survive. Missing entries are skipped. Find the item online and download it again with SteamCMD. Shared Steam libraries, custom external roots, imported sources, linked paths and queued transfers are protected. Only the current profile's private steamapps directory and the bundled portable SteamCMD directory are eligible. Shared network thumbnails are retained.

## Install and update

Verify SHA256SUMS in the download directory with `sha256sum -c SHA256SUMS --ignore-missing`. Install or update the unsigned Arch package with `sudo pacman -U ./linux-live-wallpaper-3.0.0beta1-2-any.pkg.tar.zst`. Run `linux-live-wallpaper` in Hyprland. For Omarchy use the [plugin instructions](../README.md) with the beta source. Back up the current plugin and profile before upgrading. Stop playback and quit before package removal with `sudo pacman -R linux-live-wallpaper`. User data and separate plugin installs remain.

## Known limits and manual verification

Multi-monitor layouts are experimental. A live Steam account, licensed scenes and a full v2 upgrade on stock Omarchy still require confirmation. See [earlier guest results](BETA-ACCEPTANCE.md).

1. In a disposable Omarchy profile, upgrade v2 with a favorite and custom FPS. Verify both values, reopen the bar and repeat the download checks in standalone.
2. Sign in with a licensed Steam account. Download a video and a scene to managed storage. Confirm that a queued transfer and a shared Steam item cannot be deleted.
3. Favorite the video, add it to a playlist and schedule, assign it to the second screen and enter Gaming Mode. Cancel deletion once, then confirm. Exit fullscreen and verify a stable desktop, no replay of the missing item, updated storage and retained favorite.
4. Download the same ID again and play it. Check the licensed scene, playlist rotation and next scheduled slot. Verify that an imported original is unchanged.
