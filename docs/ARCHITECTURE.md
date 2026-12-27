# Architecture and migration audit

```mermaid
flowchart TD
    Bar[Omarchy BarWidget] --> C[Controller.qml]
    App[Standalone shell.qml + IPC] --> C
    C <--> UI[Catalog, settings, queue and previews]
    C --> CLI[plugin.py / core.cli]
    Terminal[linux-live-wallpaper] --> CLI
    Terminal --> App
    CLI --> Steam[Steam discovery, catalog and downloads]
    CLI --> Media[Personal media, optimization and cache]
    CLI --> P[Wallpaper transaction and fullscreen sync]
    P --> O[Omarchy theme and OWE]
    P --> H[Hyprland adapter]
    P --> S[SceneRenderer]
    H --> V[systemd user unit / wallpaper.qml]
    S --> R[systemd user unit / linux-wallpaperengine]
```

## Audit of b6d840d and migration decisions

| Existing dependency | Isolation and remaining constraints |
| --- | --- |
| Manifest, plugin installation, bar geometry, gestures, screen and lifetime | Keep plugin ID and BarWidget. Controller owns CLI processes, queue and window state. The independent ShellRoot supplies a screen and IPC. |
| qs.Ui, qs.Commons, translation watchers, palette, font and formatting | Quickshell resolves these modules relative to the host. The standalone config supplies local implementations. The widget uses the shell's modules. Preview and queue stay shared. |
| Config, state, SteamCMD directory, thumbnails and current background symlink | core.paths selects storage by profile. Favorites, collections, history and downloaded items follow that state root. Omarchy keeps its original paths. |
| Theme setter, observed link, static fallback, inotifywait, terminal and notifications | core.desktop owns the setter and fallback. Controller gates the directory watcher and commands. Standalone stops its own layer to reveal the previous desktop. |
| OWE status, always-animate, owed.service, procfs, pidfd | Restricted to Omarchy fullscreen handling. Standalone addresses its own media unit and Quickshell PID. |
| Hyprland monitors, clients, layers, raw events, Wayland session variables | Shared by both desktop profiles. Monitor names feed scene arguments. Fullscreen events are debounced and retried on lock contention. Resource reporting recognizes layer namespaces and optionally NVIDIA pmon. |
| User systemd services, renderer flags, Steam assets and first-frame checks | The plugin retains its unit name. Standalone scopes services to the Hyprland signature. Scene startup requires a screenshot and stable polls. Video requires a first-frame signal on all surfaces. |

## State transitions

1. Validate media and scene flags before stopping the previous scene. FFmpeg prepares local media under the playback lock. Imported sources stay outside manager ownership.
2. Start the selected renderer. Commit playback, history and scene settings using atomic replacement after readiness. On failure, attempt to restore the previous media and saved scene configuration.
3. Protect playback targets, restore paths, current links and imported references during cache cleanup. Independent locks serialize SteamCMD, collections and favorites. The persistent Workshop FIFO uses its own lock. The SteamCMD child inherits the download lock.
4. Save the playback snapshot before a fullscreen transition. Restore only if the poster and snapshot still match. Standalone generations distinguish repeated applications of the same ID. Omarchy status also reconciles external theme changes.

## Next release gates

The first five migration steps cover the original CLI contract, host selection, standalone UI, Hyprland playback and isolated regression tests. Before release, repeat the matrix on clean installations and verify package layout, desktop PATH, codecs, fonts, suspend/resume and competing wallpaper services. Scene hotplug and independent session automation without the resident controller remain open.

A future desktop port must supply background ownership, output discovery, window events, resource accounting and safe restoration. Isolate the Hyprland-specific Quickshell event source and scene flags for that port. Offline library access alone cannot establish desktop playback compatibility.

## Integrated components

- `core/config.py`, `core/paths.py`, `core/constants.py` and `core/errors.py` hold shared configuration, paths, identifiers and exit codes.
- `core/steam/` reads the catalog and local libraries and manages SteamCMD authentication and downloads.
- `core/wallpaper/` controls playback, the scene renderer and persistent state. `desktop.py` is a thin adapter over Omarchy shell IPC, OWE status/render status and Hyprland monitor/layer queries; it does not own those services. Playback coordinates rollback when an operation fails and verifies real state before reporting success or saving playback state. Verification checks the background link target, every active monitor's Hyprland layers, OWE readiness for videos, native theme intro/loop clips for animated theme stills, and the scene service plus renderer layer (`linux-wallpaperengine`, or `desktop` from the portable release). `video.py` creates and reuses transcoded video copies for the selected FPS and quality; the original Steam files are unchanged. Copies are stored in the plugin state directory. `cache.py` measures usage and manages eviction. `state.py` provides the shared non-blocking lock for cache, exports, local video and fullscreen operations. The optional limit in `cache-limit.json` is enforced under the playback lock after a successful switch or a limit change. Manual and automatic cleanup protect current, restore and imported files.
- `playback.py` exposes `Wallpaper` to the CLI and fullscreen handler. It owns selection, activation, saved state and command dispatch. The renderer, verification and recovery methods share this single player instance and its desktop adapter.
- `verification.py` checks the current background, monitor layers, OWE playback, native theme clips and scene service readiness. Its polling methods only observe playback.
- `recovery.py` restores previous playback after a failed switch and performs one lock-protected reconciliation pass in `status`. A manual external background change stops only the plugin's scene renderer and releases a parked shell suspension without overwriting the chosen background, while a matching saved wallpaper recovers missing layers or suspension after a shell restart or OWE outage. Scene activation copies a theme still that has native intro/loop clips into the plugin state directory (`scene-backdrop.*`) so `omarchy theme bg set` does not start a theme intro that conflicts with the scene renderer. Playback, Omarchy and missing-source failures use dedicated exit codes (14, 15, 16) and translated widget messages.
- `ui/components/VideoStorage.qml` owns the video-cache and scene-storage commands. The bar and catalog share one instance so status messages, limits and pending refreshes stay in sync.
- `ui/components/CatalogWindow.qml` displays the catalog and local library in a Quickshell window. It sends search, download and apply requests to `BarWidget.qml`, which stays on the bar. `PreviewWindow.qml` loads media only while the fullscreen viewer is visible. `RenameWindow.qml` owns the rename command and asks the catalog to refresh after a successful save or reset.
- `tests/` contains isolated Python tests. External systems are simulated where possible.

The interface to Omarchy and the paths under the user state directory remain unchanged. The renderer, SteamCMD and Omarchy are separate programs; this repository does not bundle them.

Fullscreen policy uses Hyprland events, a 250 ms debounce and a fresh snapshot
of monitors and clients. Omarchy requires a mapped, non-hidden fullscreen
client (mode 2) on every visible independent output. Standalone Hyprland
reacts when any such output is covered. A special workspace takes
precedence over the regular one. Native pause remains under OWE and the scene
renderer; their per-output decisions are independent of this global guard.
A failed snapshot does not clear a saved game poster. The bar coalesces changes
during sync and retries contention or unavailable playback/IPC at most three
times per event burst (0.5, 1, 2 seconds).
