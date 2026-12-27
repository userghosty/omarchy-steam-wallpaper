# Omarchy 2.0 integration review · 2026-12-28
> The later [controller audit](CONTROLLER-AUDIT.md) supersedes the concurrency findings and private package instructions below.

## Result

Branch `integration/standalone-v2` contains both `90c5941` and the stable v2.0.0 commit `0d3b2d7` as ancestors. The return point is `backup/pre-v2-integration` at `90c5941`. Switch to the separate original worktree to inspect that version. This reference restores source only. Never roll back live data by checking out a different branch.

The integrated code is ready for controlled guest validation. Live upgrade and public distribution remain unverified. No host installation, live profile migration, publication or decoder experiment was performed.

### Changes in first-parent order

| Commit | Scope |
| --- | --- |
| 28feb05 | Two-parent merge. Resolved 17 conflicted paths. Combined the stable CLI, shared controller, renderer checks, cache, persistent downloads and desktop adapters. |
| 5f901b0 | Preserve saved setup tabs and local launcher default. Check both shell configurations and correct QML type diagnostics. |
| 4b4b52b | Add a two-way upgrade probe, Gaming scene, layout ownership and cache preservation tests. |
| 826071f | Build and test the first integrated private package. Superseded below. |
| 52f94de | Fix a reproduced restart of an intentionally stopped Omarchy scene after a history-only edit and status query. |
| b730f83 | Pin the final tested private Arch build to 52f94de. |

### Feature comparison with v2.0.0

| Area | Integrated behavior and evidence |
| --- | --- |
| CLI and identity | Same plugin ID, manifest and Python project version 2.0.0. All 46 literal action names compared against core/cli.py in the tag are present, as are all 23 from the pre-merge branch. Favorite actions are dispatched separately. Both locales contain all 353 stable keys plus the standalone toggle. No runtime module or test file was deleted from either source tree. |
| UI | Bar gestures delegate to Controller.qml. Both entry points share setup, diagnostics, optional installation, tabs, filter/search, preview, rename, storage, settings and per-item controls. The launcher retains IPC, the local default, an explicit playback toggle and private Ui/Commons modules. Verified offscreen loading, reactivation and exit. Live bar clicks and compositor placement remain open. |
| Steam | Durable FIFO, pause/retry and interrupted-transfer handling retained. Child inherits the download lock. Cancellation reaps its process group. Installed CLI returned 30 Workshop video results. No real sign-in or download. |
| User state | Stable Omarchy paths retained. Hyprland and offline use separate XDG storage. No bulk rewrite or credential import. Profile restore, overrides, named collections, favorites, personal videos, preview, scroll and language settings covered by tests. |
| Playback | Omarchy uses its shell, OWE and layer verification, rollback and status recovery. Standalone uses session-specific services, non-mirrored outputs, IPC pause, stale link and interrupted startup recovery. Direct apply paths check ownership, including monitor layout changes. |
| Gaming | Omarchy requires all visible independent outputs covered. Standalone retains its any-output trigger. The wallpaper.qml renderer is unchanged from 90c5941, including deferred media initialization and first-frame pause. Selection comparison ignores history while retaining generation identity. The new status regression failed before 52f94de and passed after it. |
| Scenes and media | Scene properties, monitor assignments, recording, optimization, trim, loop, exports, benchmark, comparison and undo retained. FFmpeg tests use generated input. Licensed scene rendering and hardware performance require a guest. |
| Automation | Schedule and playlist logic use the shared playback boundary. Theme ticks and background watcher are restricted to Omarchy. Queue and state writes use separate locks. Two simultaneous resident controllers sharing an Omarchy profile have not been qualified for timer coordination. |

### Regression evidence

* Isolated baselines were 262 stable and 141 pre-merge tests. Successful intermediate runs covered data/downloads (71), playback (124), automation and tools (50), merge checks (31), standalone boundaries (25), setup/UI (10 and 6) and final Gaming recovery (85). These overlap. The first combined run passed 283 cases. Additional coverage brought the final discovery run to **288 passed**.
* Qt Quick reported **17 passed**, zero failures or skips. Python compilation, QML parsing, plugin validation, desktop-file validation and whitespace checks passed. Qt 6 plugin lint is clean. Standalone lint retains the known PanelWindow uncreatable-type warning. No project type checker is configured.
* `python tests/check_v2_upgrade.py /path/to/clean-v2.0.0` ran both CLIs in a temporary home. 15 query results matched before and after writes. Snapshots covered 23 fixture files, excluding locks. Only render-overrides.json and download-queue.json changed after edits. Stable read back both changes. History, scene properties and layout were seeded. The dummy scene was not rendered. This checks representative state, not every possible real installation.
* In headless Sway with software OpenGL, six captured frame hash prefixes were 87fa180b63/3d189e4616, a16505b749/a16505b749 and cd554b79c0/5dfbda4373 for play, IPC pause and resume. The separate still case changed the blank screen from 875ae034f6 to 8dfdb24bc4, then held that frame without the FFmpeg initialization log. This is a direct surface test, not a decoder memory benchmark or live Hyprland service test.

### Arch package

The following reproduces the local build from the integration worktree. Generate the archive from the specified commit to match the digest. The recipe and .SRCINFO are maintained outside the source snapshot.

```sh
build=$(mktemp -d)
cp packaging/arch/PKGBUILD "$build/"
git archive --prefix=linux-live-wallpaper/ --format=tar.gz 52f94de > "$build/standalone.tar.gz"
(cd "$build" && makepkg --printsrcinfo && makepkg)
```

The final package is `linux-live-wallpaper-2.0.0.r158.g52f94de-1-any.pkg.tar.zst`. SHA-256 for the tested binary is `7812d063e29c549e2227b745ebb26f72c3a176da029f2349e520699bedf63518`.

Existing dependencies cover the integrated imports and host binaries. No new dependency was added. makepkg passed dependency checks and check(). Bubblewrap mapped UID/GID 0 in a private namespace with a separate root, minimal pacman configuration and copied host package metadata. pacman -U succeeded and -Qk reported 104 entries with zero missing. All 85 runtime files matched the extracted sources. A read-only /usr overlay ran the packaged launcher, catalog, IPC, local H.264 import and 15 FPS/half override. A long temporary XDG_RUNTIME_DIR exceeded the IPC socket path limit on the first attempt. A short private mount fixed it. pacman -R left no files or links under the test root's /usr and verified checksums of the application state and original video were unchanged. The package does not install or replace the bar plugin.

### Remaining release checks

A copied pacman database cannot prove a minimal dependency closure. Test clean Arch/Hyprland and a disposable upgraded Omarchy profile with real per-user systemd, GPU, monitors, SteamCMD and licensed assets. Verify first login, panel actions, native fullscreen, dual-controller timing, battery transitions, physical hotplug, rollback and uninstall. Diagnostics reported SteamCMD and assets absent from the isolated profile. No host packages were installed. The private snapshot uses a local source and must not be submitted to AUR as-is.

## History

The merge base is b6d840d (2026-12-18). The stable tag v2.0.0 resolves to 0d3b2d7 (2026-12-22), with 35 unique commits and 96 changed paths. The tested feature/standalone tip 1b84181 (2026-12-27) has 19 unique commits and 58 changed paths. The two diffs touch 21 common paths. Counts exclude the packaging work. The snapshot inherited version 1.8.0. The stable release was developed independently after the split. No evidence of an intentional removal of per-item settings.

| Concern | Stable development | Standalone contract to preserve |
| --- | --- | --- |
| UI and startup | First-run setup, diagnostics, portable tools, richer widget | Shared Controller and thin BarWidget, resident shell, IPC, launcher Python, local Ui and Commons |
| State and playback | 6bb66f1 cache and locking, ca72f52 verification/recovery, fc58516 item settings, 205fd96 profiles and 7608b0f profile restore | XDG separation, legacy paths, safe locks, offline operations, session ownership and rollback |
| Rendering | Recording, exports, comparisons, benchmarks, scene properties 7264d21 and layouts e060e9d | Per-session media and scene services, hotplug, pause, Gaming posters, deferred decoder startup |
| Background work | Persistent queue fe0d433, rotation b2337b7, schedules d2741dc, themes fbf9ecd and recovery c1c24fb | One event handler, cancellable SteamCMD process group and no forced Omarchy commands outside Omarchy |

## Pre-merge compatibility trial at 90c5941

Adapted the fc58516 data format and dialog without merging history. Existing render-overrides.json is used in place. The selected ID overrides global FPS and quality before scene validation or video preparation. Missing overrides retain the original passthrough behavior. Reset removes only the selected entry. A global edit retains beforeProfile. No cross-profile import or version bump. Reapply the wallpaper after edits.

141 tests passed including four new cases. Qt 6 lint still reports the known PanelWindow warning. Offscreen shell startup passed. Interactive controls and live bar gestures remain unverified.

An isolated home used the real v2 CLI to write a Workshop override (15/half), favorites, collection and global preferences. History was seeded. Both CLIs agreed on favorites, collections, history and global settings. Checksums of fixture files matched after reads. Stable read back 60/quarter and reset from the new launcher. A separate FFmpeg conversion with no global settings produced 160×90 at 15 FPS from 320×180 at 30 FPS per ffprobe.

Regression tests check fixture bytes including library files, configuration, local ID, profile metadata and unrelated JSON files. Queue, playlist, schedule, layout, names, properties, themes, setup, scroll speed, cache limit and scene options use opaque sentinels. Unchanged bytes do not establish feature support. No real user files, authentication data or live session were accessed. Full v2 playback writes, automatic switching, exports, cache pruning and simultaneous controllers still require validation. The older private package remains pinned to the original snapshot.

## Original integration sequence (approved)

1. Freeze both commit IDs and branch from the tested compatibility commit in a new worktree. Bring the stable tag into the integration repository only after approval. Keep the current worktree available for rollback. Inventory all shared paths and establish independent test baselines.
2. Port shared storage and schema readers first. Use one lock order, atomic updates and unknown-field preservation. Keep legacy paths and existing standalone XDG paths separate. Test cloned, credential-free profiles in both directions. Block destructive cleanup until active, previous, exported and local files are accounted for.
3. Reconcile playback verification, recovery, profiles, scene properties and layouts with the desktop adapter. Preserve service scoping and ownership checks. Test failure rollback, fullscreen recovery, multiple outputs, stale sessions and Gaming without decoder startup.
4. Integrate persisted downloads and automation with a single writer and scheduler per profile. Gate theme operations on Omarchy. Add recording, export, diagnostics and benchmark modules in independent commits. Keep installers opt-in. Test queue restart, cancellation and competing controllers.
5. Adapt widget features to Controller and reusable components. Keep the standalone shell independent of Omarchy modules. Verify both UI entry points, bar gestures, translated settings, IPC and login restart.
6. Run both test suites, Qt lint and interactive tests in isolated Hyprland and upgraded Omarchy guests. Compare pre/post inventories and test rollback. Align version metadata only after feature parity. Review the integration diff before promotion. No changes to main, publication or package update are part of this plan.
