# Linux Live Wallpaper Manager 3.0.0-beta.1 acceptance

**Decision — hold public distribution.** Local video and the main desktop flows worked on software-rendered Hyprland. The online Workshop, licensed scenes and a full Omarchy upgrade still need qualification.

Run date 2026-12-29 in Novosibirsk. Guest journal timestamps use UTC. Branch qa/beta-acceptance starts at integration/standalone-v2-main 0dcd068. Tested source 06a7d09, package 3.0.0beta1-1, previous plugin v2.0.0 at 0d3b2d7. No changes to application code or dependencies.

## Lab and provenance

KVM API 12 was accessible. QEMU, VirtualBox and libvirt executables were absent from the host PATH. QEMU 11.2.0 and its missing libraries were unpacked privately. Each VM used two virtual CPUs, 2100 MiB RAM, Q35, virtio video, software Mesa, a disposable overlay over a 4 GiB ext4 disk, a read-only input disk and an independent output disk. No network adapter, host home mount, shared desktop socket or Steam credentials. Only the guest had access to the test input device.

The Arch root was assembled from signed core/extra packages with an isolated pacman database. Linux 7.3.11, systemd 263, Hyprland 0.57.2, Quickshell 0.3.2 and Qt 6.12.1 ran in the guest. The standalone guest contained no Omarchy package. This was a minimal custom boot image. Host-side chroot hooks could not run during root assembly. Module dependencies, system users and loader cache were prepared separately. The guest reported a missing hardware database in systemd-imds-generator. Quickshell warned about its Qt 6.12.0 build, absent desktop portal and VDPAU. These warnings did not prevent the tested video path. File picker integration remains unqualified.

The second guest used the same clean base with the real Omarchy 4.6.1 shell, commands and settings extracted from signed packages, a test profile and a symbols font. It ran the actual panel and plugin with the upstream Arch Quickshell build. Missing optional shell components and services limit conclusions about a stock Omarchy installation.

## Standalone results

The final regression run passed 304 Python tests and 17 Qt Quick tests. Compilation, Omarchy plugin validation and desktop-file validation passed. Standalone qmllint still reports the known PanelWindow uncreatable-type warning at wallpaper.qml:29. The full suites include simulated cases. Guest findings below use actual processes.

[Guest CLI, service and reboot evidence](evidence/beta1/arch.txt)

| Scenario | Observation |
| --- | --- |
| Package | makepkg passed desktop validation and compilation. Generated .SRCINFO matched. Rebuilt /usr payload and symlinks matched the prepared package. Guest pacman installed both builds in separate runs. Each check found 106 entries and zero missing. Dependencies resolved against the prepared desktop, which already included test tools. Minimal dependency closure and a menu click remain unverified. |
| UI and crash | A virtual mouse opened [Settings](evidence/beta1/settings.png). Repeated invocation returned success. The resident catalog was killed with SIGKILL and relaunched. The catalog was visible again. CLI scale 110 and a local favorite persisted through a real guest reboot. The probe explicitly launched the manager after login. |
| Video and Gaming Mode | Imported two generated MP4s, applied the first, and observed an active transient media unit. In the explicit sync test a fullscreen foot client triggered a [poster](evidence/beta1/poster.png). The probe removed the window and held sync until after sampling. An early 600 ms capture included compositor animation. After two seconds the poster was stable. A separate resident run detected fullscreen state 2 and switched the media service twice around the fullscreen interval, without calling fullscreen-sync externally. |
| Pixel comparison | At 1280×720, 238,186 pixels changed between moving frames, zero between settled poster frames and 263,073 after automatic resume. Counts compare decoded RGB triples from grim captures. |
| Outputs | Adding QA2 produced [two 1280×720 outputs](evidence/beta1/dual.png) with moving video content visible on both. The displayed frames differed in playback position. No synchronization guarantee, physical hotplug or multi-GPU inference. |
| Automation | Two consecutive playlist ticks moved from A to B once. Two schedule ticks for the current minute returned to A and recorded the slot. These were real backend invocations. Long-running timer cadence remains unverified. |
| Service death | The user systemd manager sent SIGKILL to the transient media unit. Status became inactive. Explicit reapply returned zero and restored video. Automatic service restart was not asserted. |
| Removal | After reboot the guest removed the package. The launcher disappeared and checksums of the saved profile files matched. |

## Omarchy upgrade and rollback

[Version and data log](evidence/beta1/omarchy.txt) · [Widget catalog](evidence/beta1/panel-open.png) · [Standalone with panel](evidence/beta1/both.png) · [Rollback](evidence/beta1/rollback.png)

The original plugin was enabled on the right. The probe stopped the shell, replaced the plugin directory while retaining state and launched the beta. Right-clicking the bar icon opened its catalog. The standalone launcher detected Omarchy, and both controllers had background watchers. A favorite added from standalone appeared in the plugin CLI and survived rollback. The original collection, original favorite and 60 FPS/half quality survived both swaps. The shell answered all three IPC pings. Playback history was empty in this VM. The separate 23-file two-way fixture check covers more data, without proving migration of an existing licensed library.

**Reproduced lifecycle issue.** Killing just the shell process left an [orphaned v2 watcher and shell plugin scanner](evidence/beta1/old-stop.txt). The v2 watcher survived the upgrade. The beta controller watchers exited when their parents stopped. A historical plugin process cannot be repaired by replacing its files. The repeat run launched the panel through a dedicated user service with KillMode=control-group, stopped that unit before each directory swap, and checked for surviving watchers. No inotifywait remained at the stop checkpoints. The regression checker rejects the original capture. On a real installation use a complete logout and verify old processes have exited before swapping versions. Do not terminate unrelated watchers. The temporary qa-panel service belongs only to the VM.

## Repeat locally

The runner uses the prepared local lab, not a portable VM download. From the repository root run one scenario at a time. Each command prints its own output directory. Review evidence/*.png, results, user.log and serial.log even when automated assertions pass.

    lab="$HOME/Codex-проекты/wallpaper-beta-qa/integration/lab"
    tests/acceptance/run.sh "$lab" arch
    tests/acceptance/run.sh "$lab" omarchy
    python tests/acceptance/check.py "$lab/arch-bjugGrQX/evidence"
    python tests/acceptance/check.py "$lab/omarchy-9Gm8tquk/evidence"

An optional third argument selects a rebuilt package. The recorded final runs used build-qA9bhL under the lab directory. The earlier parent-only shutdown capture is omarchy-NwDbraXB. The runner stages guest scripts, fixtures and package, boots from arch.img with the matching kernel under boot/, collects evidence and verifies the results. The lab also contains tools/, checked package cache, guest root, input fixtures under payload/ and om/ and preliminary diagnostics. Keep these private. Use only tests/acceptance/run.sh as the host entry point. The guest scripts operate on disposable disks.

For independent manual qualification use [owner acceptance](OWNER-ACCEPTANCE.md) and [package rebuild instructions](HANDOFF.md). Before public beta, run a stock Omarchy upgrade with a nonempty library, actual session lifecycle and licensed assets. Test online search, downloads, queue interruption, scenes, portal import, physical displays, sustained timers and long-duration process monitoring. No online catalog results, Steam authentication, host installation or release were performed.
