# Architecture

Omarchy loads `BarWidget.qml` through `manifest.json`. The widget invokes `plugin.py`, a thin entry point for `core.cli`. Commands retain their existing exit codes and output formats; catalog and library commands return JSON, and downloads emit `license-verified` after the license check.

- `core/config.py`, `core/paths.py`, `core/constants.py` and `core/errors.py` hold shared configuration, paths, identifiers and exit codes.
- `core/steam/` reads the catalog and local libraries and manages SteamCMD authentication and downloads.
- `core/wallpaper/` controls playback, the scene renderer and persistent state. Playback coordinates rollback when an operation fails. `video.py` creates and reuses transcoded video copies for the selected FPS and quality; the original Steam files are unchanged. Copies are stored in the plugin state directory. The optional limit in `cache-limit.json` is enforced under the playback lock after a successful switch or a limit change. Manual and automatic cleanup protect current, restore and imported files.
- `ui/components/CatalogWindow.qml` displays the catalog and local library in a Quickshell window. It sends search, download and apply requests to `BarWidget.qml`, which owns the command processes and stays on the bar.
- `tests/` contains isolated Python tests. External systems are simulated where possible.

The interface to Omarchy and the paths under the user state directory remain unchanged. The renderer, SteamCMD and Omarchy are separate programs; this repository does not bundle them.
