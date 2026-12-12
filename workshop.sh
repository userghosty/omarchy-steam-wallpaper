#!/usr/bin/env bash
set -euo pipefail

plugin_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
config_file="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/steam-wallpaper.json"
state_dir="${XDG_STATE_HOME:-$HOME/.local/state}/omarchy/kaba4ok.live-wallpaper"
playback="$state_dir/playback.json"
omarchy_state="$HOME/.local/state/omarchy/current"
background="$omarchy_state/background"
unit=kaba4ok-steam-wallpaper.service

library() { python "$plugin_dir/library.py" "$config_file" "$@"; }

steam_user_file="$state_dir/steam-user"

case "${1:-}" in
  dependencies)
    if command -v python >/dev/null 2>&1; then
      python "$plugin_dir/backend.py" dependencies
    else
      for tool in python jq curl inotifywait; do
        if ! command -v "$tool" >/dev/null 2>&1; then printf '%s\n' "$tool"; fi
      done
    fi
    ;;
  list) library list ;;
  download) python "$plugin_dir/steam_download.py" "$config_file" "${2:-}" ;;
  steam-signin) python "$plugin_dir/steam_signin.py" "$config_file" ;;
  steam-session) if [[ -s $steam_user_file ]]; then stat -c %y -- "$steam_user_file"; fi ;;
  status|apply|toggle) python "$plugin_dir/backend.py" "$1" "$config_file" "${2:-}" ;;
  *) exit 2 ;;
esac
