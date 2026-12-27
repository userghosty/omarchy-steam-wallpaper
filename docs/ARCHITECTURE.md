# Architecture and migration audit

```mermaid
flowchart TD
    Bar[Omarchy BarWidget] --> C[Controller.qml]
    App[Standalone shell.qml + IPC] --> C
    C <--> UI[Catalog, settings, queue and previews]
    C --> CLI[plugin.py / core.cli]
    Terminal[linux-live-wallpaper] --> CLI
    Terminal --> App
    CLI --> Steam[Steam discovery, catalog and downloads]
    CLI --> Media[Personal media, optimization and cache]
    CLI --> P[Wallpaper transaction and fullscreen sync]
    P --> O[Omarchy theme and OWE]
    P --> H[Hyprland adapter]
    P --> S[SceneRenderer]
    H --> V[systemd user unit / wallpaper.qml]
    S --> R[systemd user unit / linux-wallpaperengine]
```

## Audit of b6d840d and migration decisions

| Existing dependency | Isolation and remaining constraints |
| --- | --- |
| Manifest, plugin installation, bar geometry, gestures, screen and lifetime | Keep plugin ID and BarWidget. Controller owns CLI processes, queue and window state. The independent ShellRoot supplies a screen and IPC. |
| qs.Ui, qs.Commons, translation watchers, palette, font and formatting | Quickshell resolves these modules relative to the host. The standalone config supplies local implementations. The widget uses the shell's modules. Preview and queue stay shared. |
| Config, state, SteamCMD directory, thumbnails and current background symlink | core.paths selects storage by profile. Favorites, collections, history and downloaded items follow that state root. Omarchy keeps its original paths. |
| Theme setter, observed link, static fallback, inotifywait, terminal and notifications | core.desktop owns the setter and fallback. Controller gates the directory watcher and commands. Standalone stops its own layer to reveal the previous desktop. |
| OWE status, always-animate, owed.service, procfs, pidfd | Restricted to Omarchy fullscreen handling. Standalone addresses its own media unit and Quickshell PID. |
| Hyprland monitors, clients, layers, raw events, Wayland session variables | Shared by both desktop profiles. Monitor names feed scene arguments. Fullscreen events are debounced and retried on lock contention. Resource reporting recognizes layer namespaces and optionally NVIDIA pmon. |
| User systemd services, renderer flags, Steam assets and first-frame checks | The plugin retains its unit name. Standalone scopes services to the Hyprland signature. Scene startup requires a screenshot and stable polls. Video requires a first-frame signal on all surfaces. |

## State transitions

1. Validate media and scene flags before stopping the previous scene. FFmpeg prepares local media under the playback lock. Imported sources stay outside manager ownership.
2. Start the selected renderer. Commit playback, history and scene settings using atomic replacement after readiness. On failure, attempt to restore the previous media and saved scene configuration.
3. Protect playback targets, restore paths, current links and imported references during cache cleanup. Independent locks serialize SteamCMD, collections and favorites. The UI queue is in memory.
4. Save the playback snapshot before a fullscreen transition. Restore only if the poster and snapshot still match. Standalone generations distinguish repeated applications of the same ID. Omarchy status also reconciles external theme changes.

## Next release gates

The first five migration steps cover the original CLI contract, host selection, standalone UI, Hyprland playback and isolated regression tests. Before release, repeat the matrix on clean installations and verify package layout, desktop PATH, codecs, fonts, suspend/resume and competing wallpaper services. Scene hotplug and independent session automation without the resident controller remain open.

A future desktop port must supply background ownership, output discovery, window events, resource accounting and safe restoration. Isolate the Hyprland-specific Quickshell event source and scene flags for that port. Offline library access alone cannot establish desktop playback compatibility.
