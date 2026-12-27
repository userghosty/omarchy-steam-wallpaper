# Testing

From the project directory, run:

```bash
python -m unittest discover -s tests -v
python -m compileall -q core plugin.py
bash tests/run-qml.sh
omarchy plugin validate .
```

The GitHub Actions workflow runs Python compilation, unit tests and the QML script on Arch Linux for pushes and pull requests. The script checks QML syntax with qmlformat, generates a short MP4 and animated GIF in a temporary directory, then runs Qt Quick Test offscreen. Set QT_BIN to override /usr/lib/qt6/bin. Running qmltestrunner directly on a clean checkout misses both fixtures.

The recording tests feed synthetic BMP frames from a stand-in renderer to real FFmpeg, import two recordings, generate a preview strip and verify the duration of repeated cuts using FFprobe. Other tests simulate a blocked encoder, a stalled renderer, cancellation, insufficient disk space, an import error and name collisions. Run them with `python -m unittest discover -s tests -p test_recording.py -v`.

Omarchy validation, shell-aware qmllint and live desktop scenarios require a local installation. Before release, test real scene recording and cancellation with the supported renderer, inspect disk and memory use, and verify recovery after shell restart and reboot. The isolated suite does not exercise those scenarios.

The automated tests use temporary directories and simulated processes; video preparation tests also run ffmpeg and ffprobe when available. They do not require a Steam account and must not change the desktop wallpaper. Favorites tests cover persistence, duplicate handling, invalid IDs and concurrent updates of the CLI command. Video conversion tests simulate ffmpeg progress, unknown duration, a stalled process, SIGTERM cancellation and cleanup of the partial cache file. Video cache tests count disk usage, protect the active copy from playback state or the current background, remove stale files and report a busy state; the CLI test covers cache info and clean. A manual cache check should create several cached videos, apply one, confirm the shown size, clear the cache, and verify that the background still plays. A manual conversion check should apply a large video, confirm the percentage and cancel button, cancel once, and then let a conversion finish.

Use the Qt 6 tools on Omarchy to check QML without rewriting source files. The temporary import path lets the linter resolve the shell's `qs.Commons` and `qs.Ui` modules.

```bash
(
  set -e
  imports=$(mktemp -d)
  ln -s /usr/share/omarchy/shell "$imports/qs"
  trap 'unlink "$imports/qs" && rmdir "$imports"' EXIT
  for file in BarWidget.qml Controller.qml ui/components/*.qml; do
    /usr/lib/qt6/bin/qmlformat "$file" >/dev/null
  done
  /usr/lib/qt6/bin/qmllint -I "$imports" BarWidget.qml Controller.qml ui/components/*.qml
)
```

### Verified playback and recovery (unreleased)

`tests/test_playback_regressions.py` adds 54 isolated regression tests using
temporary directories and the in-memory `tests/fake_desktop.py` adapter. They
cover successful video apply and readiness polling; static/video conflicts;
renderer and pause fields; multi-monitor conflicts; static layer cleanliness;
native Omarchy theme intro/loop verification; rollback for static, video and
scene failures; missing sources and prepared copies; Omarchy IPC, shell and OWE
unavailability; shell-restart reconciliation; temporary unavailability; scene
restart; manual background changes (including animated theme stills keeping
the shell suspended and a plain still releasing suspension once); lock
contention and no repeated reconciliation; reapply; the static/video/scene
transition matrix; fullscreen game, pause, continue and manual-change handling;
CLI exit-code mapping; translations and widget error mappings; and imported or
optimized local videos. The full suite runs 174 tests:

```bash
python -m unittest discover -s tests -v
```

On 2026-12-18 the same checkout was checked live against Omarchy with a single
eDP-1 monitor and a baseline Steam video (3700102515):

- Toggling to the theme still `1-totoro.webp` waited for and accepted its native
  OWE intro and loop clips, then applying the video again restored verified
  playback.
- Applying scene `3151551777` succeeded with `linux-wallpaperengine`'s portable
  `desktop` layer, the scene service active and a plain `scene-backdrop.webp`
  behind it. Reapplying the scene succeeded; toggling off restored the theme
  still (with its intro/loop) and toggling back reactivated the scene.
- A separate native `omarchy theme bg set` to `2-waves.webp` was left untouched
  by `plugin.py status`, kept its intro playing and kept the shell suspended.
  Switching manually to the plain `omarchy.webp` was also left untouched and
  released suspension without repeated calls.
- Clearing shell suspension and later running `omarchy restart shell` left the
  video layer behind the shell layer; `plugin.py status` reconciled suspension
  and reported 3700102515 again. The original background link and
  `playback.json` were restored byte-for-byte afterwards.

Still unverified live after these changes: an actual multi-monitor conflict,
power-saving/battery and fullscreen game/pause transitions (covered by the
automated suite), temporary OWE/Omarchy outages during an active switch, and an
optimized scene copy or imported local video cycle (covered by tests and
earlier manual checks). The installed plugin was not replaced; live checks ran
the checkout directly and the installed plugin remains unchanged.

Before a release, also check the interface in Omarchy, a clean installation, SteamCMD sign-in and downloading, and applying and restoring both videos and scenes. For favorites, star a downloaded wallpaper, reopen the catalog, and restart the shell to confirm the star and the Favorites tab still reflect the saved list. These manual checks require a suitable Omarchy environment and Steam account; they are not covered by the automated suite.

On Omarchy 4.6.1, the public catalog returned real Workshop items and the
local library listed six scenes. A generated MP4 applied successfully and
remained active after a deliberately failed scene launch. Three local
Workshop scenes (3521337568, 3585875739, and 3151551777) launched with the
system renderer (linux-wallpaperengine-git r643.a0ddce58). Toggling off each
scene and the MP4 restored the original background. The renderer service
used approximately 288–509 MiB of memory just after startup across the
three scenes.

On the same machine, SteamCMD verified the Wallpaper Engine license and
downloaded the Minimal Clock scene (1910162117). The installed plugin
listed the new scene, applied it, and restored the previous background
when toggled off. Applying an invalid scene while Minimal Clock was active
restarted Minimal Clock after the new renderer failed.

A separate 12-second sample per scene at 30 FPS on a GeForce RTX 3060 Ti
gave the following results. GPU utilization covers the whole desktop
(10.2% average and 11% peak at idle). CPU and memory are for the renderer
service. These are short samples on one machine.

| Workshop item | GPU average / peak | CPU, one core | Memory |
| --- | ---: | ---: | ---: |
| 1910162117 | 11.3% / 13% | 1.4% | 84 MiB |
| 3585875739 | 18.4% / 21% | 3.7% | 498 MiB |
| 3151551777 | 19.8% / 22% | 4.3% | 213 MiB |

A staged copy also passed Omarchy validation and rendered its bar widget
without existing plugin settings or playback state. A clean Omarchy
installation on a separate system still needs verification.

For the separate catalog window, also check that right click opens a floating
window, Esc closes it, and left click still toggles playback. Verify a Steam
search and its next page, filter downloaded items, and apply one item.
For the download flow, verify both the prompt when SteamCMD needs a new
sign-in and that a successful download refreshes the downloaded tab.

On the laptop, a 4K Workshop video was prepared with the half-size and 15 FPS settings. ffprobe reported 1920×1080 at 15 FPS, and the previous scene was restored. Two scenes also started with different FPS and quality settings. This verifies the generated video and renderer arguments, not measured display FPS or long-term disk usage.

Regression tests verify that a failed scene switch restarts the previous scene with the FPS, quality and scene options saved for it, rather than the current on-disk settings. Older playback state without a saved snapshot falls back to the current settings. A manual check should change scene settings, try a scene that fails to start, and confirm the previous scene returns with its original settings.

Video cache cleanup has unit and CLI coverage only; the cache size label and Clear button still need a live check in Omarchy with several converted videos and one active video.

Scene settings were checked on the laptop with Workshop scenes 3585875739 and 3151551777. Both launched with the selected post-processing, shadow, volumetric and MSAA arguments. On battery power, an initial test exposed a startup timeout when pause was enabled before the first frame. After changing the order, the scene started and the renderer journal reported `Hotswap: applied fps-battery 0 live` and `Paused: battery`. The previous background and default settings were restored. Fullscreen pause was tested using a fullscreen test window: the renderer logged `Paused: windows` and `Resumed` after leaving fullscreen. With fullscreen pause disabled, the renderer received `--no-fullscreen-pause` and did not report a window pause during the short test. The visual effect of each quality option was not independently verified.

On the Ryzen 5 PRO 5650U laptop while discharging, two scenes were sampled at 15 FPS for eight seconds per setting. Post-processing was disabled, shadows and volumetrics were low, and MSAA was disabled. The GPU percentage is the whole desktop, not the renderer alone; CPU is the renderer process as a percentage of one core. Other applications remained open.

| Scene | Resolution setting | GPU average / peak | Renderer CPU |
| --- | --- | ---: | ---: |
| 3585875739 | full | 72.6% / 75% | 11.9% |
| 3585875739 | quarter | 52.8% / 54% | 12.1% |
| 3151551777 | full | 69.9% / 72% | 17.1% |
| 3151551777 | quarter | 48.6% / 51% | 17.5% |

These are short observations, not controlled benchmarks; visual quality and long-term temperature were not measured. The previous background and the 15 FPS / half-resolution settings were restored.

On the desktop PC with linux-wallpaperengine-git r643.a0ddce58, a scene
started in a separate test service with default rendering options. The same
renderer stopped before startup when half-resolution was requested; its
`--help` output does not list the new `--resolution` and advanced scene
quality flags. Compatibility with that renderer must be addressed before
claiming those settings work on this PC. The user's existing scene stayed
active throughout this check.

A generated 1280×720, 30 FPS video was prepared at half resolution and
15 FPS. ffprobe confirmed 640×360 at 15 FPS and the second preparation
reused the cached file. This check did not change the desktop wallpaper.
Steam returned the item size for a previously downloaded Workshop item;
the new progress UI has not yet been verified with a real download on this PC.

On the desktop PC, the system renderer was checked before replacing an active
scene. Selecting half quality returned the unsupported-options exit code and
left the previous scene service active. Default scene settings were tested
separately. A real Workshop download emitted estimated progress values from
28% through 98% and completed successfully. A real 120 MB Workshop download was then tested through the new catalog
window on the desktop PC: estimated progress appeared on the wallpaper button
and in the status, reached 99%, and cleared after the success status. The
window was run from the project checkout as an isolated Quickshell instance.

The current GitHub checkout was installed into an isolated configuration on
the desktop PC. Manifest validation, default settings, Steam library discovery
and the bar widget preview passed. The test used the host system, Steam library
and dependencies, and simulated the shell rescan. It does not replace a clean
Omarchy installation and a live enablement test.

### Personal videos and bar controls (v1.7.0)

On a test desktop, open **My wallpapers → Add video** and choose a local video.
Check the thumbnail and apply it. Star two videos, then use the middle button
and scroll in both directions on the bar icon. Verify that History lists the
last selection first after reopening the window. Toggle back to the original
background, remove the video from My wallpapers, and verify that the source
still plays from its original location. Repeat for MP4, WebM and MKV.

The automated tests use FFmpeg to generate small clips and exercise import,
preview generation and removal. They simulate desktop playback. An isolated
bar preview does not exercise the native file chooser or actual wallpaper changes.

### Media previews

With the Qt 6 Quick Test runner and FFmpeg installed, unittest discovery also
runs the offscreen hover tests with short generated MP4 and GIF fixtures.
Check the full-screen viewer separately by clicking a thumbnail, pressing Esc,
and repeating with a click to dismiss. Confirm the catalog remains open,
audio stays silent and the desktop background stays in place.

### Download queue

The Qt Quick Test suite simulates download exit codes without calling SteamCMD.
It checks serial execution, duplicate rejection, unsupported projects, retry,
skip and removal of waiting items. For a live check, queue two different items,
close and reopen the catalog and confirm that the second starts after the first.
A shell restart clears the in-memory queue.

### Interface polish (unreleased)

The catalog and settings windows were rendered in an isolated Quickshell
instance with the shell's `qs` import path and checked at `1366x768` and
`1920x1080`. The fixture covered online and offline tabs, active wallpaper
badge and border, long card titles, light and dark previews, the Optimize and
info overlay buttons, resource chips with an overlap warning, and the grouped
settings sections. The isolated config only displays the windows and does not
touch the desktop wallpaper.

For a manual check, apply a wallpaper and confirm its card is highlighted with
the badge, hover a card for the border and scale feedback, and verify that
Optimize and info remain readable over both light and dark thumbnails. Switch
between Catalog, Downloaded, Favorites, History and My wallpapers and check the
active tab. In Settings, read the hints for FPS, quality, fullscreen/gaming
mode and the cache; save, reopen, and verify the values persist. Clear the
cache from Settings and confirm unused copies disappear while the active video
keeps playing.

### Settings window

Open Settings from My wallpapers, change FPS and a scene option, then cancel.
Reopen Settings and confirm the old values. Change both again, save, and
verify the values after reopening the catalog. Check that the selected tab
and search text survive closing Settings. Use Reapply on an active card to
test the new values. Clearing unused cache files is an immediate action
independent of Save and Cancel.

## Standalone preview

Baseline at b6d840d was 120 passing tests. The standalone branch passed 131, including the Qt Quick wrapper and an offscreen Quickshell launch from a temporary copy. The latter waits for a CLI action, invokes the launcher a second time and shuts down through IPC. It skips if qs or an XDG runtime directory is unavailable. Python compilation, plugin validation, desktop-file-validate and QML formatting checks passed. The project declares no Python type checker.

Include Controller.qml when running the plugin lint command above. Lint the standalone modules separately from the Omarchy modules.

```sh
desktop-file-validate linux-live-wallpaper.desktop
(
  set -e
  imports=$(mktemp -d)
  ln -s "$PWD" "$imports/qs"
  trap 'unlink "$imports/qs" && rmdir "$imports"' EXIT
  for file in shell.qml wallpaper.qml Commons/*.qml Ui/*.qml; do
    /usr/lib/qt6/bin/qmlformat "$file" >/dev/null
  done
  /usr/lib/qt6/bin/qmllint -i Commons/qmldir -i Ui/qmldir -I "$imports" \
    shell.qml wallpaper.qml Commons/*.qml Ui/*.qml Controller.qml ui/components/*.qml
)
```

The local linter reports `Type PanelWindow is not creatable` for wallpaper.qml. Quickshell instantiated the surfaces during the following live checks. Keep the runtime test when updating Qt or Quickshell.

### Observations and reproduction

Use an isolated compositor with its own Wayland display and Hyprland signature, temporary HOME, XDG_STATE_HOME and XDG_CONFIG_HOME, and `LWM_DESKTOP=hyprland`. Ensure the display and signature belong to the test process before starting any renderer. Use an existing user systemd manager. For the scene check, point XDG_DATA_HOME at a Steam library containing the test scene and assets.

- Nested Hyprland 0.57.2 on an Omarchy host, empty compositor config, no Omarchy bar inside the nested session. Generated a two-second 320×180 MP4 at 15 FPS with FFmpeg. Imported, applied, checked JSON status, issued pause/resume IPC and toggled off. Adding a virtual output produced one linux-live-wallpaper layer on each output. Removing it kept the video active.
- Ran the standalone catalog, enabled Gaming mode and opened mpv fullscreen. The current link switched to game-frame.png and returned to the prepared video after mpv exited. With Workshop scene 1910162117, the link switched to scene-frame.png and the original scene became active again. Repeated the scene cycle with WAYLAND-1 and a headless output. The resource command reported one renderer. Checked that no test units remained active afterwards.
- An isolated Quickshell config with Omarchy shell modules loaded BarWidget.qml. This covers component creation, not a full plugin upgrade. A separate two-output headless Sway fixture used simulated hyprctl replies to exercise media startup and shutdown only.

Before a release, check a clean Hyprland machine without Omarchy packages, a fresh and upgraded Omarchy plugin, desktop menu discovery, real sign-in and queue processing, visual quality, physical display changes, battery behavior and prolonged operation. Repeat the failure checks with the user manager unavailable and with a renderer lacking advanced flags. No release compatibility claim follows from the nested tests.

For the independent review of the original 131 cases, post-fix measurements, known gaps and the opt-in nested compositor regression, see the [standalone audit](STANDALONE-AUDIT.md).

For the renderer comparison, diagnostic sources and memory measurements, see [Standalone video performance](../PERFORMANCE-STANDALONE.md).
### Laptop fullscreen measurements, 2026-12-18

One eDP-1 output, 15 FPS/full settings, fullscreen foot window. Each sample
lasted 15 seconds. CPU is per core, GFX and DEC are AMD DRM engine time
deltas over wall time, deduplicated by client ID for background-layer PIDs.
RSS and DRM VRAM are end snapshots in MiB. A parked OWE layer was also
present during the first scene runs. Dashes mean no renderer layer to sample.

| Media and mode | PIDs | CPU % | GFX % | DEC % | RSS | VRAM |
|---|---:|---:|---:|---:|---:|---:|
| Optimized 3585875739 visible | 1 | 3.93 | 4.73 | 4.96 | 192.5 | 39.5 |
| Video pause | 1 | 0 | 0 | 0 | 192.2 | 39.5 |
| Video continue | 1 | 1.60 | 0 | 1.67 | 186.1 | 47.0 |
| Video game | 0 | — | — | — | — | — |
| Video restored | 1 | 6.26 | 4.11 | 4.76 | 182.0 | 94.2 |
| Scene 3151551777 visible | 2 | 17.11 | 47.23 | 0 | 490.0 | 157.5 |
| Scene pause | 2 | 1.27 | 0 | 0 | 501.5 | 165.1 |
| Scene continue | 2 | 15.51 | 43.68 | 0 | 497.3 | 189.0 |
| Scene game | 0 | — | — | — | — | — |
| Scene restored | 1 | 17.25 | 47.49 | 0 | 333.3 | 160.1 |

These compare modes, not a speedup attributable to the patch. Native pause
already stopped decoding. The installed widget remained unchanged; checkout
CLI sync was also invoked during mode tests. OWE resumed on switching away
from the covered workspace. Game restore checks succeeded after about 2 s
(video) and 5.6 s (scene), including test delays and CLI checks. Multiple
monitors and IPC failures were simulated. Test the updated QML in a live bar
after installation.


### Scene export storage

The `scene-storage` CLI reports total bytes, file count, eligible bytes and a selection token. The settings dialog sends `scene-storage clean TOKEN` only after confirmation. The backend checks the selection under the playback lock. Tests use temporary state, including a real FFmpeg import followed by library removal and cleanup. For a live check, use a disposable recording. Verify that library removal alone keeps the file, that cancelling leaves the file intact and that confirming updates the displayed size. Keep valuable recordings out of the eligible set.


### Process lifetime and recovery

Run `python -W always::ResourceWarning tests/stress_lifecycle.py 10` on Linux with FFmpeg and FFprobe installed. Round zero warms up the test process. Each later round repeats recording, trimming, cancellation, disk and process failures, simulated shell and renderer recovery, and fullscreen transitions in the same interpreter. The runner checks direct children and open descriptor counts after garbage collection. It reports resident memory and live Python allocations in KiB. Allocator caching can increase RSS even when live allocations are stable.

The cold-start test uses a new playback controller, a temporary background symlink and the saved playback file. A missing shell should produce an optional `retry: true` field in `status --json` when the saved target still matches. A healthy desktop, a manual background change or an intentional game-mode pause should omit that field. The widget uses a 30-second recovery interval and a 10-second normal active interval.

For live verification, test shell restart, compositor reconnection, renderer failure, reboot and a manual switch during recovery. Monitor Quickshell, GPU and renderer memory separately. The isolated test does not measure those processes or exercise the live widget timer.

Local run on 2026-12-19 covered 200 unittest cases and 10 Qt Quick Test results. The 10 measured rounds of 30 cases after warm-up kept five descriptors and no direct children at each checkpoint. From round 1 to 10 the test interpreter RSS rose from 35,824 to 35,976 KiB and traced Python allocations from 6,582 to 6,586 KiB. No ResourceWarning was logged. Omarchy validation passed. Shell-aware qmllint retained six existing QObject property warnings in OptimizeWindow and TrimWindow.


### First catalog visit

Run `python -m unittest discover -s tests -p test_setup.py` for fresh-state detection, upgrade detection and preference validation. In an isolated offscreen Quickshell window, all three choices and Skip emitted the expected tab on both completion and the next launch. Back returned to the choices. An isolated configuration without SteamCMD reported it missing for downloads. The live bar and a clean OS install still need a separate check.


### Portable tool setup

Run `python -m unittest discover -s tests -p test_installer.py`. Tests use temporary homes and substitute downloads. The preview command `python plugin.py install-tool renderer` or `python plugin.py install-tool steamcmd` does not install software. The wizard adds `--confirm` only after the user confirms the displayed plan.

Both real archives were checked and unpacked into temporary directories. The renderer digest came from GitHub release metadata. The SteamCMD digest was calculated from the Valve CDN download and pins that exact bootstrapper. Offscreen checks used a local copy of the SteamCMD archive and a simulated stalled renderer transfer. Cancellation before download and during transfer left no installation. First-run updates, login, GPU playback and a clean machine install remain unverified.

### Offscreen Omarchy checks

Run `python -m unittest discover -s tests -p test_quickshell.py -v` on Omarchy. The tests launch an isolated Quickshell with temporary home and state directories and the installed Omarchy QML modules. The storage case checks repeated refresh, usage, limit changes, clearing and empty-cache messages. It verifies that a scene export survives a video-cache cleanup. The window case loads the bundled preview image, checks that closing releases it, and exercises rename, reset and failure with a temporary names file. These checks are skipped on machines without Quickshell or the Omarchy modules.

### 2.0.0 release candidate checks (2026-12-22)

Candidate code: `c1c24fb`, tested on Omarchy 4.6.1 with Hyprland.

- **Real interrupted Workshop download.** Started Minimal Clock (Workshop ID 1910162117, approximately 322 KB) through the persistent queue after refreshing the SteamCMD session. Terminated the Python download controller after SteamCMD launched the Workshop transfer. A new controller returned BUSY (8) while the child held the lock. After the child exited, the queued command returned success (0), the item was visible in the local library and the queue was empty. The preceding expired-session attempt correctly persisted a sign-in pause. No Steam credentials are recorded in the queue.
- **Fresh plugin install.** Ran the actual Omarchy plugin installer against the public repository with an isolated home directory. Checked out the candidate in that installation, validated its manifest, launched its widget and setup window using the host's Omarchy QML modules in an offscreen Quickshell, and confirmed the first-run wizard persisted the Personal tab. Empty state queries did not suppress the wizard.
- **Upgrade from 1.8.0.** In another isolated home, checked out the actual v1.8.0 tag and used its CLI to create favorites, a collection and render settings. Ran the Omarchy plugin updater against the candidate checkout. The update succeeded, existing state files remained byte-for-byte identical and the new CLI returned the saved values.
- The isolated installer and updater use a stand-in for shell reload IPC to avoid touching the running desktop. They exercise actual Omarchy install/upgrade scripts and the installed QML modules. A clean OS installation and physical multi-monitor verification remain open. Separate-output layouts stay experimental.
