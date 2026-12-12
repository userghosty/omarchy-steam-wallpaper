"""Read and validate the widget's optional configuration."""

import json
from pathlib import Path


class ConfigError(ValueError):
    pass


def load_settings(path):
    try:
        with Path(path).open(encoding="utf-8") as file:
            settings = json.loads(file.read(64_000))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ConfigError(f"Cannot read configuration: {error}") from error
    if not isinstance(settings, dict):
        raise ConfigError("Configuration must be a JSON object")
    for key in ("steamcmd", "renderer", "assets", "fallback"):
        if key in settings and not isinstance(settings[key], str):
            raise ConfigError(f"{key} must be a string")
    if "steam_roots" in settings and (not isinstance(settings["steam_roots"], list)
                                      or not all(isinstance(root, str) for root in settings["steam_roots"])):
        raise ConfigError("steam_roots must be a list of strings")
    return settings
