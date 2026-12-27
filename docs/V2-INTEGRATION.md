# Omarchy 2.0 compatibility and proposed integration

## History

The merge base is b6d840d (2026-12-18). The stable tag v2.0.0 resolves to 0d3b2d7 (2026-12-22), with 35 unique commits and 96 changed paths. The tested feature/standalone tip 1b84181 (2026-12-27) has 19 unique commits and 58 changed paths. The two diffs touch 21 common paths. Counts exclude the packaging work. The snapshot inherited version 1.8.0. The stable release was developed independently after the split. No evidence of an intentional removal of per-item settings.

| Concern | Stable development | Standalone contract to preserve |
| --- | --- | --- |
| UI and startup | First-run setup, diagnostics, portable tools, richer widget | Shared Controller and thin BarWidget, resident shell, IPC, launcher Python, local Ui and Commons |
| State and playback | 6bb66f1 cache and locking, ca72f52 verification/recovery, fc58516 item settings, 205fd96 profiles and 7608b0f profile restore | XDG separation, legacy paths, safe locks, offline operations, session ownership and rollback |
| Rendering | Recording, exports, comparisons, benchmarks, scene properties 7264d21 and layouts e060e9d | Per-session media and scene services, hotplug, pause, Gaming posters, deferred decoder startup |
| Background work | Persistent queue fe0d433, rotation b2337b7, schedules d2741dc, themes fbf9ecd and recovery c1c24fb | One event handler, cancellable SteamCMD process group and no forced Omarchy commands outside Omarchy |

## Scoped fix already tested

Adapted the fc58516 data format and dialog without merging history. Existing render-overrides.json is used in place. The selected ID overrides global FPS and quality before scene validation or video preparation. Missing overrides retain the original passthrough behavior. Reset removes only the selected entry. A global edit retains beforeProfile. No cross-profile import or version bump. Reapply the wallpaper after edits.

141 tests passed including four new cases. Qt 6 lint still reports the known PanelWindow warning. Offscreen shell startup passed. Interactive controls and live bar gestures remain unverified.

An isolated home used the real v2 CLI to write a Workshop override (15/half), favorites, collection and global preferences. History was seeded. Both CLIs agreed on favorites, collections, history and global settings. Checksums of fixture files matched after reads. Stable read back 60/quarter and reset from the new launcher. A separate FFmpeg conversion with no global settings produced 160×90 at 15 FPS from 320×180 at 30 FPS per ffprobe.

Regression tests check fixture bytes including library files, configuration, local ID, profile metadata and unrelated JSON files. Queue, playlist, schedule, layout, names, properties, themes, setup, scroll speed, cache limit and scene options use opaque sentinels. Unchanged bytes do not establish feature support. No real user files, authentication data or live session were accessed. Full v2 playback writes, automatic switching, exports, cache pruning and simultaneous controllers still require validation. The older private package remains pinned to the original snapshot.

## Plan awaiting approval

1. Freeze both commit IDs and branch from the tested compatibility commit in a new worktree. Bring the stable tag into the integration repository only after approval. Keep the current worktree available for rollback. Inventory all shared paths and establish independent test baselines.
2. Port shared storage and schema readers first. Use one lock order, atomic updates and unknown-field preservation. Keep legacy paths and existing standalone XDG paths separate. Test cloned, credential-free profiles in both directions. Block destructive cleanup until active, previous, exported and local files are accounted for.
3. Reconcile playback verification, recovery, profiles, scene properties and layouts with the desktop adapter. Preserve service scoping and ownership checks. Test failure rollback, fullscreen recovery, multiple outputs, stale sessions and Gaming without decoder startup.
4. Integrate persisted downloads and automation with a single writer and scheduler per profile. Gate theme operations on Omarchy. Add recording, export, diagnostics and benchmark modules in independent commits. Keep installers opt-in. Test queue restart, cancellation and competing controllers.
5. Adapt widget features to Controller and reusable components. Keep the standalone shell independent of Omarchy modules. Verify both UI entry points, bar gestures, translated settings, IPC and login restart.
6. Run both test suites, Qt lint and interactive tests in isolated Hyprland and upgraded Omarchy guests. Compare pre/post inventories and test rollback. Align version metadata only after feature parity. Review the integration diff before promotion. No changes to main, publication or package update are part of this plan.
