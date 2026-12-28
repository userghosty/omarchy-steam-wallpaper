# Owner acceptance for d11d91f

Use two disposable guests with separate writable disks, a Wayland login, default XDG paths and private snapshots. Never mount a live home or share a writable Steam library. Run as the guest user. Record PASS, FAIL or BLOCKED per step, display size, GPU, versions and elapsed time. Omit credentials, account names and raw user data.

## Exact sources

Transfer candidate.tar.gz, v2.tar.gz and SHA256SUMS to ~/qa in each guest. To recreate them in a new directory from the integration repository run

    out=$(mktemp -d)
    git archive --prefix=candidate/ --format=tar.gz d11d91f28b88d40f27eb3e116b5ccb0c4cfe70c7 > "$out/candidate.tar.gz"
    git archive --prefix=v2/ --format=tar.gz 0d3b2d7ec74ba51c35fa915b9eb7e6127ecec199 > "$out/v2.tar.gz"
    (cd "$out" && sha256sum *.tar.gz > SHA256SUMS)
    echo "$out"

Use source mode. The private PKGBUILD targets f308e68. In each guest stop on any failed prerequisite. Provision missing dependencies separately with owner approval.

    cd ~/qa
    sha256sum -c SHA256SUMS
    tar -xzf candidate.tar.gz
    tar -xzf v2.tar.gz
    cd candidate
    pacman -Q python curl quickshell qt6-declarative qt6-wayland qt6-multimedia qt6-multimedia-ffmpeg ffmpeg systemd hyprland
    hyprctl version
    hyprctl monitors
    systemctl --user show-environment | grep -q '^WAYLAND_DISPLAY='
    ffmpeg -v error -f lavfi -i testsrc2=size=640x360:rate=30 -t 12 -c:v mpeg4 ~/qa/probe.mp4
    python tests/check_v2_upgrade.py ../v2

Expect the two-way fixture check to pass. Use the same candidate path after every login.

## A. Clean Arch with Hyprland

1. Verify Omarchy is absent and no other wallpaper daemon is running. Follow the [desktop entry instructions](STANDALONE.md#desktop-entry) in ~/qa/candidate with empty launcher paths. Launch from the menu twice. Expect a single catalog and no Steam requirement for local playback.
2. Import probe.mp4, apply it and check visible motion behind windows. Record layers with hyprctl layers. Set interface scale to 125%, save, run ./linux-live-wallpaper --quit and reopen. Check persistence, cancel a change to 80%, then save 80%. Verify settings and preview controls remain reachable at both sizes.
3. For Pause and Gaming Mode separately, focus a terminal and use the Hyprland fullscreen binding to enter and leave fullscreen ten times. Expect paused playback or a static poster during fullscreen and one moving layer after exit. Check layers and systemctl --user list-units --type=service for duplicates. Count descriptors with ls /proc/PID/fd | wc -l for each verified controller PID before, midway and after. Investigate sustained growth.
4. Browse Workshop, search and preview. With a licensed test account and SteamCMD, queue two items, pause, reopen and resume. Apply a video and a supported scene with linux-wallpaperengine and licensed assets. Repeat fullscreen and restore for the scene. Record unavailable licensed checks as BLOCKED.
5. Toggle playback off, quit, follow the guarded unlink commands in STANDALONE.md and verify the menu entry and layer disappear. Verify the source video and saved library remain. Restore the guest snapshot.

## B. Upgrade the Omarchy 2.0 plugin

Use a private clone of a v2.0.0 guest with inotify-tools and Omarchy Background enabled. For a fresh fixture only, copy ~/qa/v2 to the absent plugin directory below and run omarchy plugin enable kaba4ok.live-wallpaper --section right. Verify the old version and panel placement.

1. In v2 create two favorites, a collection, history, a playlist, a schedule and distinct global and per-item FPS and quality. Record values, item IDs, bar position and checksums of selected downloaded media. Pause the queue and disable automation. Stop playback and log out. Snapshot the entire guest including configuration, state, plugin and media.
2. In a guest text console with the graphical session stopped, swap only the code directory. Confirm it contains no user media, custom configuration or local edits that need migration. Keep the old directory outside plugin discovery. Avoid the remote updater for this local candidate.

    ~~~sh
    set -eu
    p="$HOME/.config/omarchy/plugins/kaba4ok.live-wallpaper"
    test -d "$p" && test ! -L "$p" || exit 1
    test ! -e "$HOME/qa/plugin-before"
    omarchy plugin validate "$HOME/qa/candidate"
    mv -T "$p" "$HOME/qa/plugin-before"
    cp -aT "$HOME/qa/candidate" "$p"
    omarchy plugin validate "$p"
    ~~~

3. Log in and verify bar position, left/middle/right clicks and wheel. Compare recorded data before applying anything. Start ~/qa/candidate/linux-live-wallpaper with automatic detection. Both interfaces must see the same Omarchy library. Check scale after restarting each controller. Edit FPS from one while the other has stale settings open. The stale save must not overwrite the newer profile.
4. Enable one schedule slot and a one-minute playlist separately. Expect one application per slot and one change per interval. Enqueue the same item from both interfaces and verify a single download. Repeat A3 with both controllers. In the disposable guest only, terminate just the verified standalone catalog PID with SIGKILL during playback, check that its watcher exits, then reopen. Check recovery, queue order and absence of duplicate renderers.
5. Stop automation, pause downloads, release playback, quit standalone and complete a candidate profile read by reopening settings in the panel. Log out. In the text console reassign p as above, move the candidate directory to an unused ~/qa/plugin-after and move ~/qa/plugin-before back to p. Log in, verify v2 reads the updated values and compare media checksums and panel placement. Never run both versions together. Restore the full snapshot if anything differs unexpectedly.

Block public distribution on data loss, a duplicate action, unrecovered playback or missing required coverage. Record the failed step, expected and observed behavior, and sanitized diagnostics.
