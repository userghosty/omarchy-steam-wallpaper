# 3.0.0-beta.1 handoff · unpublished

Branch integration/standalone-v2-main includes audited 8b3ef5b and upstream 4202477. Source 06a7d09b5e2fac48c6af12c1d87f6794fd2ab892 includes the draft changelog and manifest. Later commits pin the package and update instructions only. Stable remains v2.0.0. Python uses 3.0.0b1 and Arch uses 3.0.0beta1-1 for the same prerelease. No tag or public package.

## Run in a disposable guest

Follow [owner acceptance](OWNER-ACCEPTANCE.md) for prerequisite checks, archive verification and video generation. From the extracted candidate in a Hyprland login run

    cd ~/qa/candidate
    ./linux-live-wallpaper --help
    ./linux-live-wallpaper
    ./linux-live-wallpaper status --json
    ./linux-live-wallpaper --quit

Use a second terminal for status and quit. Closing the window keeps the controller resident. Toggle playback off before quitting to release the layer. With the package installed use linux-live-wallpaper without ./ instead. On Omarchy use automatic detection so the panel and catalog share state. Never run old and new resident versions together.

## Local artifacts and rebuild

The build directory on the QA machine is ~/Codex-проекты/wallpaper-beta-qa/integration/beta-06a7d09/. It contains standalone.tar.gz, linux-live-wallpaper-3.0.0beta1-1-any.pkg.tar.zst and transaction logs. Transfer only owner/candidate.tar.gz, owner/v2.tar.gz and owner/SHA256SUMS to ~/qa for source tests. Use the current branch's acceptance instructions rather than older documentation embedded in the fixed source archive.

From the branch checkout, as an unprivileged user with build dependencies already installed, run

    build=$(mktemp -d)
    cp packaging/arch/PKGBUILD "$build/"
    git archive --prefix=linux-live-wallpaper/ --format=tar.gz 06a7d09b5e2fac48c6af12c1d87f6794fd2ab892 > "$build/standalone.tar.gz"
    (cd "$build" && makepkg --printsrcinfo > .SRCINFO && makepkg)
    cmp "$build/.SRCINFO" packaging/arch/.SRCINFO

Only in a disposable guest approved for package transactions, with no existing installation or conflicting launcher links, run

    sudo pacman -U "$build/linux-live-wallpaper-3.0.0beta1-1-any.pkg.tar.zst"
    pacman -Qk linux-live-wallpaper
    linux-live-wallpaper --help
    linux-live-wallpaper

After exercising playback and toggling it off, run

    linux-live-wallpaper --quit
    sudo pacman -R linux-live-wallpaper

Verify the launcher is gone and the guest library and profile remain. Restore the snapshot.

## Evidence and outstanding gates

- 304 Python and 17 Qt Quick tests passed. Two-way v2 comparison passed on 23 fixture files from the verified archives. Plugin validation, compilation and desktop validation passed. Standalone qmllint still warns about PanelWindow at wallpaper.qml:29.
- Private pacman root with copied host package metadata verified 106 entries, zero missing. Offscreen catalog launch, IPC reopen, quit, CLI favorites and scale passed with an absolute short XDG_RUNTIME_DIR. Removal left no files or links under the private /usr and retained state checksums. Clean dependency resolution is unverified.
- Run [A and B](OWNER-ACCEPTANCE.md) before distribution. Record results for clean Arch, actual Omarchy panel upgrade and rollback, systemd services, licensed downloads and scenes, real fullscreen transitions, monitor changes and extended process/descriptor checks. The software Wayland probe used Sway. Independent profiles sharing one Steam library remain unqualified. See [audit](CONTROLLER-AUDIT.md) and [historical notes](HANDOFF-LEGACY.md).
