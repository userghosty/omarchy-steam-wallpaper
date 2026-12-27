"""Preconditions shared by automatic wallpaper switches."""

from core.wallpaper.state import read_state


def layout_active(player):
    playback = read_state(player.state / "playback.json")
    return bool(playback.get("scene", {}).get("layout")
                and playback.get("target") and player.current_is(playback["target"]))


def apply_guard(player, fullscreen_visible, *, theme=None):
    """Recheck the desktop just before activating a prepared wallpaper."""
    from core.wallpaper.theme_bindings import current_theme

    current = player.current()
    generation = current_theme()

    def ready():
        return (player.current() == current
                and current_theme() == generation
                and not fullscreen_visible()
                and not read_state(player.state / "fullscreen.json")
                and (theme is None or theme()))

    return ready


def theme_pending(state):
    from core.wallpaper.theme_bindings import status

    return (state / "theme-bindings.json").is_file() and status(state)["pending"]
