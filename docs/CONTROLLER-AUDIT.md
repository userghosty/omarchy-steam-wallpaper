# Controller audit for 3.0.0-beta.1

**Decision: ready for controlled guest validation. Hold public distribution until live desktop checks pass.** Tested code f308e68 on integration/standalone-v2, starting from fe40f6d. The version number remains 2.0.0. No release or remote changes.

## Reproductions and fixes

| Boundary | Failure or risk | Result |
| --- | --- | --- |
| Playlist | Two controllers ticked one second apart and selected 1 then 2 in a one-minute playlist. A lock serialized the writes but did not enforce the interval. | Under the same lock, record the successful rotation time and reject an early second tick. A new playlist resets the timestamp. Two ticks at 1000 and 1001 produced one selection, and the next tick at 1061 advanced. |
| Schedule and themes | Automatic jobs can wake independently. A timer may hold an old in-memory schedule after another controller edits it. | Existing per-slot and theme generation checks remain under the state lock. Two schedule ticks for one slot produced one apply. Both UI instances follow atomic schedule and playlist replacements. Timers may still wake twice. |
| Shared UI state | Two real offscreen Quickshell processes kept the first queue head, playlist and schedule after replacements. | FileView now coalesces changes and rereads the CLI for these files and playback. The test checks initial creation, replacement, killing one controller and another update in the survivor. |
| Downloads | A stale queue completion must never remove a different head. | Tested stale completion, two entry points enqueueing duplicates, paused queue restore, concurrent mutations, interrupted parent and surviving child. Existing download and queue locks protect the shared profile. No real Steam credentials or licensed transfers were used. |
| Profile writes | A scene-options write succeeded during a held playback lock. A killed two-file save yielded game mode with the old FPS. | Scene writes share the playback lock. The controller reads the pair together, rejects stale saves and reloads. A temporary journal rolls back interrupted writes on the next protected read or mutation. |
| Renderer ownership | The explicit Hyprland profile could proceed to item resolution while Omarchy owned a video. Separate state roots had no common exclusion. | Per-session runtime leases exclude the other adapter during CLI renderer operations. Known live peer media, scene services and parked Omarchy posters cause a busy response. Existing per-profile and cross-session checks remain. A held lease and state lock were released after SIGKILL. |
| Gaming | Death after writing a pause marker but before sending IPC, or after showing the poster but before stopping the scene, made a second sync incorrectly report completion. | Mark the transition pending and acknowledge after the side effect. A subsequent sync retries the unfinished step. Sample fullscreen inside the lock. Existing generation, history-only, rollback and status checks pass. No change to wallpaper.qml or the decoder experiment. |
| Process lifetime | A directly observed inotifywait child survived killing its Quickshell parent. | The Linux watcher arms a parent-death signal before exec and checks the parent again. The test verifies exit using a pidfd. The original isolated probe's leftover watchers were stopped by verified process identity. |
| Downgrade | A naive journal rollback overwrote a 60 FPS change made by the old CLI between a crash and a restart. | Recovery only undoes values matching the interrupted write. The real v2 CLI edit survived and the incomplete scene change was restored. |

## Validation

* 302 unittest cases passed, including 14 new controller tests. 17 Qt Quick tests passed. These counts overlap in UI coverage. Compileall, desktop-file validation, Omarchy plugin validation, QML parsing, plugin lint and whitespace checks passed. No project type checker is configured. Standalone lint still reports the known PanelWindow uncreatable-type warning.
* The two-process harness runs Controller.qml in bar and standalone modes with the same temporary Omarchy state, local compatibility modules, offscreen Qt and disabled real desktop access. It does not host the real Omarchy panel. Renderer, pause and automatic selection tests use controlled substitutes.
* A separate CPU-only Wayland probe ran real wallpaper.qml with a generated video on headless Sway in a private PID and network namespace. A foot window entered and left fullscreen. Two Wallpaper instances in one Python process handled each observed state in succession. Pause produced one real IPC pause and one resume. Gaming Mode switched once to a generated poster and once back to video. Screen captures 400 ms apart differed during playback, matched while parked or paused with the window removed, and differed after restoration. The harness supplied Sway fullscreen state and managed renderer launches directly. Nested Hyprland failed backend initialization on the software display without DMA-BUF, so this does not verify Hyprland event detection or systemd supervision.
* Ten extra atomic replacement cycles sampled controller FD counts at 58/58/58 and 58/58/59 with one watcher child each. No sustained growth was observed in this short run. One hundred failed lock acquisitions left the descriptor count unchanged. This is not a long-duration leak test.
* The v2 comparison used tag commit 0d3b2d7, 23 fixture files and 15 queries. It checked ordinary reads, writes from the new launcher, reads by v2, interrupted profile save, edits by v2 and recovery by the new launcher. Configuration, media and synthetic metadata remained isolated. No credential migration was attempted.
* The local package 2.0.0.r161.gf308e68-1 passed makepkg and a private pacman install. All 105 entries were present, including the watcher. CLI favorites and profile reads, offscreen startup, IPC reactivation and exit passed. Removal left no files or links under the test root's /usr. Profile checksums were unchanged. The namespace used copied host package metadata, so a clean dependency closure remains unproven.

## Historical reproduction at e2baa57 (see HANDOFF.md for the current package)

Run in a disposable profile with a short, private XDG_RUNTIME_DIR, no host session sockets and a separate checkout of the exact old tag.

```sh
python -m unittest discover -s tests -v
bash tests/run-qml.sh
python tests/check_v2_upgrade.py /path/to/v2.0.0
build=$(mktemp -d)
cp packaging/arch/PKGBUILD "$build/"
git archive --prefix=linux-live-wallpaper/ --format=tar.gz f308e68 > "$build/standalone.tar.gz"
(cd "$build" && makepkg --printsrcinfo && makepkg)
```

## Upgrade and rollback limits

Stop both controllers, finish or pause downloads and release playback before changing versions. Keep a private backup of the installation, XDG profile, media references and Workshop library. After a crash, let the integrated CLI finish profile recovery before downgrading. Check playback and pending jobs before enabling automation. Restore the backup if a prior release cannot read the resulting state. The journal addresses process interruption, not filesystem failure or power loss.

The old binary cannot honor new leases or pending operations. Do not mix resident versions. Runtime leases require the same XDG runtime directory and Hyprland session signature. Independent profiles do not share SteamCMD queue locks. Simultaneous downloads into one Steam library from independently configured profiles are unqualified. The controller guard covers ordinary shared-profile operation, not arbitrary external processes. Timer deduplication uses wall-clock time and does not provide exactly-once execution if a process dies between an external effect and its state commit.

Before public beta, run clean Arch and upgraded Omarchy guests with the actual panel and standalone manager together, real systemd user services, SteamCMD, licensed scenes and physical monitor changes. Exercise service death during poster activation and restoration, logout, mixed GPU load, battery use and long-duration FD/process monitoring. No live desktop upgrade, full-system rollback or release was performed.
