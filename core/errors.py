"""Exit codes shared by the command interface and the QML widget."""

from enum import IntEnum


class ExitCode(IntEnum):
    SUCCESS = 0
    FAILURE = 1
    UNSUPPORTED = 2
    SIGN_IN_REQUIRED = 3
    NO_LICENSE = 4
    STEAMCMD_MISSING = 5
    RENDERER_MISSING = 6
    NO_SELECTION = 7
    BUSY = 8
    INVALID_CONFIG = 9
    RENDERER_OPTIONS_UNSUPPORTED = 10
    CANCELLED = 11
    CONVERSION_TIMEOUT = 12
    NO_FAVORITES = 13
    PLAYBACK_FAILED = 14
    OMARCHY_UNAVAILABLE = 15
    WALLPAPER_MISSING = 16

    BACKGROUND_DISABLED = 17
