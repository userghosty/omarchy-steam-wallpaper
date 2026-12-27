# Historical standalone public beta review · 2026-12-28
> Follow-up: [completed v2 integration and current build instructions](V2-INTEGRATION.md). The package results below describe the original snapshot.

**Hold the public beta.** The private Hyprland snapshot is suitable for more isolated testing. Do not advertise an Omarchy 2.0 upgrade. Both local development refs pointed to 1b84181c0558b9de1bf1eaa15bb131cf1399f630 at checkout. Only committed standalone files were used. The remote did not advertise feature/standalone.

## Verification matrix

| Area | Evidence from this run | Remaining risk |
| --- | --- | --- |
| Clean Arch and Hyprland | Blocked. /dev/kvm exists, but no qemu-system-x86_64, VBoxManage, virsh or local QEMU system package in the pacman cache. Only user-mode QEMU binaries found. No host packages installed. | Shared host libraries and copied pacman metadata can mask missing dependencies. No guest boot, login, menu, service or uninstall result. |
| Arch packaging | makepkg with dependency checks and check() passed. pacman -U in a Bubblewrap user namespace with private root, copied local database and local unsigned package. pacman -Qk reported 71 entries, zero missing. | User namespace could not set group 0 on extraction. Ownership and normal system hooks need guest validation. |
| Installed UI | Read-only overlay of package over /usr. CLI help, offscreen Quickshell configuration and IPC quit succeeded. Suite also tests reactivation. | No interactive Wayland catalog or actual menu activation. |
| Workshop | Installed CLI requested page 1, video, everyone. Live Steam response yielded 30 entries. | No account, license, download, queue or real project playback test. |
| Video | Imported a generated 320×180 H.264 MP4 and listed it in offline profile. Packaged wallpaper.qml played moving testsrc2 frames in headless Sway. | Direct renderer only. No Hyprland service startup, GPU acceleration or load measurements. |
| Scenes | Synthetic Workshop scene discovered. Scene options and startup tests passed. | Dummy scene.pkg is not renderable. No isolated licensed assets and target session. |
| Gaming Mode | Automated fullscreen, poster and recovery cases passed. | No live fullscreen transitions or proof of decoder shutdown in a guest. |
| Removal | pacman -R succeeded. No files or links left under the private root's /usr. Original MP4 remained. | Stop playback and quit before removal. Package owns no home files and does not remove a separate bar plugin. |

137 unittest cases passed with private HOME and runtime directory, including Qt Quick and offscreen tests. Python compileall, Bash syntax, desktop-file-validate, Omarchy plugin validation, QML formatting parse and Qt 6 plugin lint passed. No project type checker configured. Use the Qt 6 bin directory in [testing instructions](TESTING.md). The standalone lint warning below remains.

## Package reproduction

Run from the worktree root with an empty build directory. The private archive is pinned to the tested code. Its checksum covers the exact compressed bytes. Git or compression version differences can change them.

```sh
build=$(mktemp -d)
cp packaging/arch/PKGBUILD "$build/"
git archive --prefix=linux-live-wallpaper/ --format=tar.gz 1b84181c0558b9de1bf1eaa15bb131cf1399f630 > "$build/standalone.tar.gz"
(cd "$build" && makepkg --printsrcinfo && makepkg)
```

The Python and QML payload is architecture independent. Only x86_64 host dependencies were exercised. Keep Ui and ui distinct. The package installs the manager under /usr/lib, a symlink under /usr/bin and a desktop entry. It does not update the Omarchy plugin directory. Check for older user launchers shadowing the package. Hyprland is required for supported playback. Optional SteamCMD needs a terminal and license. Verify optional package providers (tested host has linux-wallpaperengine-git), multilib and renderer flags before publishing.

Before AUR submission choose a release version, replace the local archive with a public immutable source URL, verify its digest, regenerate .SRCINFO and build in a clean Arch environment. This snapshot version is a revision identifier, not a release number. No AUR upload.

## Upgrade experiment

Compared [v2.0.0](https://github.com/userghosty/omarchy-steam-wallpaper/releases/tag/v2.0.0) at 0d3b2d7ec74ba51c35fa915b9eb7e6127ecec199 against the installed launcher. A private HOME contained a configured Steam library with scene 123, a dummy project and a seeded playback.json history of ["123"]. Used v2 plugin.py to add favorite 123, create collection Test, set global 30 FPS/full and item 123 to 15 FPS/half. Simulated session variables and current theme directory selected Omarchy automatically. No real bar or background was changed.

* Both readers returned item 123, the same favorite, collection, history and global FPS/quality. Checksums of configuration, settings, overrides, favorites, collections, history and project files matched after reads. Adding favorite 456 through the package was visible to v2.
* The standalone list omitted renderSettings for 123. The override file survived but the setting was ignored. The global settings response also omitted configured. No claim of lossless writes to newer schemas. Hyprland/offline uses separate XDG storage with no automatic import.
* Manifest ID and bar declaration match, but version drops from 2.0.0 to 1.8.0. BarWidget delegates to Controller. Static validation cannot prove live clicks, wheel, panel placement or synchronization with a second catalog. The package leaves the v2 widget running its own code.
* v2 modules for automation, playlist, schedule, persistent queue, export, recovery and per-item settings are absent. Reconcile branches, review shared state writers, align versions and test round trips on cloned profiles before recommending replacement. Keep backups of plugin, configuration, state and library references. Stop both controllers before switching versions.

## PanelWindow

Qt 6.12.1 and Quickshell 0.3.2.r7.g2b4501a-15. Qt 6 qmllint exits 0 but flags wallpaper.qml line 29 as uncreatable-type. Installed Quickshell/_Window/quickshell-window.qmltypes exports PanelWindowInterface as PanelWindow with isCreatable false. Actual Quickshell loaded the component. Do not suppress the diagnostic globally.

With private XDG runtime, headless Sway at 640×360, pixman compositor and software OpenGL (LIBGL_ALWAYS_SOFTWARE=1, QSG_RHI_BACKEND=opengl), grim PPM hash prefixes 400 ms apart were 5dfbda43/98ba3bb2 during playback, 1d96c95c/1d96c95c on video.pause(true), a805cfe1/0274ea5e after resume. Forcing QT_QUICK_BACKEND=software gave six identical frames despite successful IPC. Avoid promising that backend. Repeat pixel checks on target Qt updates.

## Desktop feasibility · research only

The [Wayland layer protocol](https://wayland.app/protocols/wlr-layer-shell-unstable-v1) orders surfaces but does not manage wallpaper selection, icons or fullscreen policy. [Compositor support](https://github.com/wmww/gtk4-layer-shell#supported-desktops) varies. Today core/desktop.py gates playback on Hyprland variables, core/hyprland.py scopes units and queries outputs, fullscreen.py queries visible clients and workspaces, resources.py inspects layers and renderer.py builds --screen-root per output. Abstract these operations and Controller event sources first. Preserve the Python catalog, storage, FFmpeg preparation and session ownership checks. Define a per-session D-Bus service for selection, pause, poster, ready/error and teardown. Treat estimates as engineering weeks for one developer, excluding upstream review.

| Scope | Proposed design and acceptance criteria | Estimate |
| --- | --- | --- |
| Shared | Capability detection, event and output interfaces, IPC lifecycle, failure rollback and contract tests. Catalog must open without Hyprland imports or services. | 1–2 weeks |
| Plasma 6 | KWin supports layer shell. Test stacking first because a bottom surface could cover desktop icons or be hidden by Plasma. Prefer a native [WallpaperItem](https://github.com/KDE/plasma-workspace/blob/master/wallpapers/image/imagepackage/contents/ui/main.qml) per containment. Reuse Qt Multimedia video and still logic. Preserve activity and monitor selection, restore previous wallpaper, track visible fullscreen windows via [KWin scripting](https://develop.kde.org/docs/plasma/kwin/api/) and D-Bus. Test desktop clicks, widgets, overview and hotplug. | 3–5 additional weeks for video and Gaming |
| GNOME Wayland | Mutter lacks the required wlr layer shell path. A [Shell extension](https://gjs.guide/extensions/overview/architecture.html) must integrate a Clutter actor with background groups and monitor lifecycle. Keep decoding out of Shell, prototype an external frame producer and texture import. Use [Meta.Display fullscreen state](https://mutter.gnome.org/meta/method.Display.get_monitor_in_fullscreen.html) and its change signal. Restore original background on disable, handle lock, overview and Shell upgrades. Static wallpaper settings alone cannot host video. | 5–8 additional weeks for video and Gaming |
| Scenes | [linux-wallpaperengine](https://github.com/Almamu/linux-wallpaperengine) Wayland output does not establish native texture embedding. Prove a single-output render path first. Test Plasma stacking and investigate offscreen rendering with frame transport for both desktops. Require bounded copies, frame pacing, release on Gaming and crash recovery. | 4–8+ further weeks shared, contingent on renderer changes |

No KDE or GNOME implementation or runtime verification. Prioritize Plasma video after Hyprland validation. Treat scenes as a separate feasibility decision.

## Release gate

1. Boot a clean Arch guest with Hyprland, systemd user session, Wayland graphics and no Omarchy. Snapshot before installation. Verify dependencies, package ownership, menu launch, reopen and quit.
2. Browse Workshop, authenticate with a test license and download a video and a scene. Verify moving pixels, output changes, pause, Gaming still, decoder release, resume and toggle off. Check service logs and stale units after logout.
3. Remove the package, verify launcher removal and data retention, then reinstall. Separately test a cloned Omarchy 2.0 installation including panel interactions, overrides, collections, history and rollback. Resolve feature regression before announcing upgrade compatibility.
