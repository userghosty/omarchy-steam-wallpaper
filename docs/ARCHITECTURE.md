# Architecture

Omarchy loads `BarWidget.qml` through `manifest.json`. The widget invokes `plugin.py`, a thin entry point for `core.cli`. Commands retain their existing exit codes and output formats; catalog and library commands return JSON, and downloads emit `license-verified` after the license check.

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
of monitors and clients. Global actions require a mapped, non-hidden fullscreen
client (mode 2) on every visible independent output. A special workspace takes
precedence over the regular one. Native pause remains under OWE and the scene
renderer; their per-output decisions are independent of this global guard.
A failed snapshot does not clear a saved game poster. The bar coalesces changes
during sync and retries contention or unavailable playback/IPC at most three
times per event burst (0.5, 1, 2 seconds).
