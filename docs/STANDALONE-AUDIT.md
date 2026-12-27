# Standalone pre-release audit · 2026-12-27

**Decision: keep the development preview.** The audited range is main `b6d840d` through `2a66035`, 12 commits, 45 changed files, 1,727 additions and 838 deletions. The fixes follow that range on feature/standalone. No clean, fully booted Arch + Hyprland installation was validated.

## Findings

Severity refers to the observed failure before correction. Critical means destructive loss or compromise, High means loss of playback control or process isolation, Medium means incorrect recoverable behavior, Low means a limited installation or diagnostic issue.

| Severity | Finding and reproduction | Resolution or remaining exposure |
| --- | --- | --- |
| Critical | No confirmed critical defect in the exercised paths | This is not a security certification. |
| High | H1. Terminate the download CLI with SIGTERM while its new-session child is sleeping. The child survived after the lock holder exited. The old timeout test only checked mocked kill calls. | Fixed in 02266bb. Reap the group on cancellation and exceptional exits. A real substitute child and pidfd verify process death. Inherited from main. SIGKILL of the Python parent cannot run cleanup. |
| High | H2. Simulate interruption between successful service startup and first playback commit by moving the test playback file aside. Toggle exited 7 and left the live service running. | Fixed in 68a5a0a. Toggle stops the current session's owned units even without a committed selection. Reproduced on a real transient unit. Recovery requires user action. |
| High | H3. Remove a different personal video from history during Gaming mode. A full snapshot comparison invalidated the pending restore, leaving a still or paused video. | Fixed in 467f6d3. Exclude only history when checking selection identity. A new generation of the same wallpaper still invalidates restoration. The snapshot comparison existed on main. |
| Medium | M1. Add an output during video pause. The new player missed the earlier pause signal and animated continuously. | Fixed in 436b9e6. Pause on its first frame. Three distinct virtual-output frame hashes before, three equal hashes after, then movement on resume. |
| Medium | M2. Kill the video unit. Status became inactive, but the current link blocked removal of the imported item. | Fixed in 68a5a0a. Check the owning session and live media service under lock. A dead service's stale link no longer blocks removal. The original clip survived. |
| Medium | M3. Put a JSON array in fullscreen.json and toggle. An unchecked dictionary access emitted a traceback. | Fixed in 68a5a0a. Validate marker structure and return a controlled error. No silent rewriting of corrupt records. |
| Medium | M4. Fullscreen handling depends on a resident controller. A stopped controller leaves the current poster or paused playback in place until restart. | Documented lifecycle constraint. Reopening the catalog reconciled a real parked scene. CLI-only playback does not run an event listener. |
| Medium | M5. Scenes enumerate outputs on startup. They do not automatically retarget on hotplug. | Documented limitation. Reapply after a topology change. No physical display or hybrid GPU coverage. |
| Low | L1. The original desktop installation used install without a collision check. It could replace another desktop file with the same name. | The revised instructions use two non-overwriting links and check their targets on removal. Desktop menu discovery still depends on graphical PATH. |
| Low | L2. Qt lint marks PanelWindow uncreatable. The Arch package also warned that Quickshell was built for Qt 6.12.0 while runtime Qt was 6.12.1. | The renderer loaded in both runtime fixtures. Retain the diagnostics and retest after distribution upgrades. |

## Commit review and desktop boundary

| Commit | Review result |
| --- | --- |
| 3a22504 | Real subprocess and symlink test, fake Omarchy setter. No theme transition timing or shell service coverage. |
| 5adcde3 | Profile-specific XDG roots preserve legacy defaults. Direct plugin.py defaults to Omarchy. Detection depends on environment, command presence and an existing theme directory. |
| cb81a8a | Compared the moved controller directly against main's widget. Bar gestures stay in the widget. Controller retains Hyprland imports and host command decisions. |
| 586f559 | Local Commons and Ui satisfy the standalone catalog. A case-sensitive checkout, matching Qt modules and a usable terminal for interactive login remain assumptions. |
| 48d523b | Session-specific units and first-frame signaling work. Service startup, current link and JSON are distinct operations. See H2 and M1–M2. |
| 5d73647 | OWE calls are gated. The regular Hyprland path uses IPC, poster files and the same event timer. See H3 and M4. |
| 31efe35 | O_NOFOLLOW lock opens and atomic replacement improve safety. They do not sandbox parent directories or external renderers. Cache cleanup must operate in a dedicated directory. |
| 0639bbe | Settings dimensions no longer bind minimum height back to the compositor-controlled height. No complete interactive layout matrix. |
| d4ce7b1 | Session guard protects committed selection changes. Real multi-login races and simultaneous catalog instances sharing one configuration remain unverified. |
| 8eb3274 | Launcher passes the interpreter and discovers terminals. The first matching terminal may not implement the expected -e convention. |
| b29b35a | The window test waits for a favorites lock and checks process lifetime. It cannot prove focus, visible pixels or working controls. |
| 2a66035 | Checkout-based installation works with a suitable PATH. Package upgrade and clean desktop discovery remain outside the evidence. |

The desktop adapter is partial. Wallpaper still inherits SceneRenderer, which imports Hyprland output discovery. Controller handles raw Hyprland events, the Omarchy watcher, notifications and terminal selection. Fullscreen sync still branches on the profile. Resource attribution uses layer namespaces, not strict service membership. A second wallpaper program can distort totals. The legacy widget loaded its catalog in a disposable Quickshell instance with copied Omarchy shell modules. No user plugin was installed or upgraded. The original paths and plugin manifest remain intact.

## Test evidence

The original 131 cases passed twice, once in the checkout and once from an archive of 2a66035 with a per-test Python audit hook for subprocess.Popen and instrumentation of unittest.mock._patch.__enter__. These observations count top-level test cases. They exclude grandchildren and do not recognize hand-written fakes as patches.

| Observed in the parent test process | Cases |
| --- | ---: |
| Patch, no process | 72 |
| Process, no patch | 27 |
| Both | 7 |
| Neither | 25 |

All 18 CLI cases launched processes. They exercise argument handling, locks and real temporary files. Some external programs are test doubles. All 12 scene startup and five fullscreen cases used patches without launching a process. Local media and preview tests include real FFmpeg and Qt execution. Catalog parsing, path containment, option validation and state tests provide useful deterministic coverage. Mocking Steam sign-in, network failures and service failures does not verify Steam credentials, the actual compositor or GPU behavior.

After corrections, 137 unittest cases passed. Six added cases cover child termination, stale links, interrupted first apply, malformed markers, unrelated history edits and generation changes. The separate opt-in check `bash tests/live_hyprland.sh` passed. It launches a nested compositor, verifies its PID and socket, uses a disposable home and tests real layer pixels, IPC, hotplug, stop and crash recovery. It requires the existing Hyprland, systemd user manager, Quickshell, FFmpeg and grim tools. It leaves the printed temporary directory for inspection. Compilation, both QML format checks, plugin validation, desktop-file-validate and git diff checks passed. See L2 for lint diagnostics. No Python static type checker is configured.

## Environment boundaries

1. **Isolated Arch userspace without Omarchy.** A temporary root was assembled from 312 packages selected against Arch core and extra databases, using matching package cache entries or mirror downloads checked against repository SHA-256 values. Bubblewrap used a read-only root and checkout, private home, runtime and network namespace, and a headless Sway Wayland socket. The launcher detected offline mode. Shortcut setup, launch outside the checkout, catalog load, import, list, IPC quit, reference removal, original preservation and shortcut removal worked. Direct wallpaper.qml playback loaded H.264 with software decoding and accepted pause/resume IPC. Hyprland 0.57.2 failed at CBackend::create() inside this namespace. There was no booted user systemd instance. This is partial userspace validation only.
2. **Nested Hyprland 0.57.2 on Omarchy.** Separate display, signature and temporary profile. Tested actual systemd units, video and monitor changes. On two virtual outputs, Workshop scene 1910162117 switched to scene-frame.png when mpv became fullscreen. The scene unit went inactive. After killing the catalog, closing mpv and restarting the catalog, status again reported the scene. Toggle cleared it. This does not establish support on clean Arch.
3. **Unverified.** Real SteamCMD login and downloads, clean Omarchy upgrades, desktop launcher visibility across shells, long-duration leakage, physical monitor docking, battery transitions, Plasma and GNOME.

## Short resource sample

Nested Hyprland, RTX 3060 Ti, generated 1280×720 H.264 at 30 FPS. CPU uses process tick deltas over three seconds as a percentage of one core. RSS and descriptor counts come from procfs. GPU framebuffer values are individual NVIDIA pmon samples. They exclude the catalog and compositor.

| Corrected video process | CPU | RSS MiB | GPU FB MiB | Open descriptors |
| --- | ---: | ---: | ---: | ---: |
| Playing | 3.0% | 494 | 252 | 116 |
| Paused | 0.7% | 494 | 252 | 116 |
| Paused with second output | 0.7% | 692 | 482 | 146 |
| After removing it and five more add/remove cycles | 3.3% | 512 | 254 | 116 |

Before M1 was fixed, attaching the second output raised CPU from 0.3% to 3.3% while paused, with a 4% decoder sample. The fixed run reported unavailable decoder values. Do not interpret them as zero. Each output creates a separate player, so pausing retains memory. A single scene resource sample reported 230 MiB RSS, 271 MiB GPU framebuffer and 6% SM. The video descriptor count returned to baseline, RSS ended 18 MiB higher and GPU framebuffer 2 MiB higher. These short samples neither establish a leak nor rule one out. No test wallpaper units remained active after teardown.
