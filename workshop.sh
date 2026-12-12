#!/usr/bin/env bash
set -euo pipefail

plugin_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
config_file="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/steam-wallpaper.json"
state_dir="${XDG_STATE_HOME:-$HOME/.local/state}/omarchy/kaba4ok.live-wallpaper"
playback="$state_dir/playback.json"
omarchy_state="$HOME/.local/state/omarchy/current"
background="$omarchy_state/background"
unit=kaba4ok-steam-wallpaper.service

setting() {
  [[ -f $config_file ]] || return 0
  jq -er --arg key "$1" '.[$key] // "" | strings' "$config_file"
}

find_tool() {
  python "$plugin_dir/backend.py" find-tool "$config_file" "$1" "$2"
}

library() { python "$plugin_dir/library.py" "$config_file" "$@"; }

steam_user_file="$state_dir/steam-user"

steam_ready() {
  umask 077
  mkdir -p "$state_dir"
  exec 9>"$state_dir/download.lock"
  flock -n 9 || return 8
  steamcmd=$(find_tool steamcmd steamcmd) || return 5
  export LC_ALL=C
  cd "$state_dir"
}

verify_steam_license() {
  local user="$1" log="$2"
  timeout 35 "$steamcmd" +@ShutdownOnFailedCommand 1 +login "$user" \
    +licenses_for_app 431960 +quit </dev/null >"$log" 2>&1 || return 3
  if grep -aqF 'No active license found for appID 431960.' "$log"; then
    return 4
  fi
  grep -aqE 'License packageID [0-9]+:' "$log" || return 3
}

steam_signin() (
  local user log result=0
  steam_ready || { printf 'SteamCMD is unavailable or already in use.\n'; exit 1; }
  printf 'Steam account login (the account that owns Wallpaper Engine): '
  IFS= read -r user
  if [[ ! $user =~ ^[A-Za-z0-9_.-]{2,64}$ || ${user,,} == anonymous ]]; then
    printf 'Enter your Steam account login name.\n'
    exit 1
  fi
  log=$(mktemp "${XDG_RUNTIME_DIR:-/tmp}/steam-workshop-auth.XXXXXXXX")
  trap 'rm -f -- "$log"' EXIT
  printf '\nSteamCMD will ask for your password and Steam Guard if needed.\n\n'
  if timeout --foreground 300 "$steamcmd" +@ShutdownOnFailedCommand 1 +login "$user" +quit; then
    verify_steam_license "$user" "$log" || result=$?
  else
    result=3
  fi
  case "$result" in
    0)
      printf '%s\n' "$user" >"$steam_user_file"
      printf '\nWallpaper Engine license verified. Return to the catalog and press Download.\n'
      omarchy-notification-send 'Steam Workshop' 'Wallpaper Engine license verified' || true
      ;;
    4) printf '\nThis Steam account has no active Wallpaper Engine (431960) license.\n' ;;
    *) printf '\nCould not verify the Steam session. Sign in again and check Steam Guard.\n' ;;
  esac
  flock -u 9
  printf 'Press Enter to close this window. '
  IFS= read -r _
  return "$result"
)

download_item() (
  local id="$1" user log item kind
  [[ $id =~ ^[0-9]{1,20}$ ]] || return 1
  steam_ready || return $?
  [[ -s $steam_user_file ]] || return 3
  user=$(<"$steam_user_file")
  [[ $user =~ ^[A-Za-z0-9_.-]{2,64}$ && ${user,,} != anonymous ]] || return 3
  log=$(mktemp "${XDG_RUNTIME_DIR:-/tmp}/steam-workshop-download.XXXXXXXX")
  trap 'rm -f -- "$log"' EXIT

  verify_steam_license "$user" "$log" || return $?
  printf '%s\n' license-verified
  timeout 600 "$steamcmd" +@ShutdownOnFailedCommand 1 +login "$user" \
    +workshop_download_item 431960 "$id" +quit </dev/null >"$log" 2>&1 || return 1
  grep -aqF "Success. Downloaded item $id to" "$log" || return 1
  item=$(library find "$id") || return 1
  kind=$(jq -er '.kind | select(. == "video" or . == "scene")' <<<"$item") || return 2
  if [[ $kind == scene ]]; then
    [[ -s $(jq -er '.dir' <<<"$item")/scene.pkg ]] || return 1
  else
    [[ -s $(jq -er '.file' <<<"$item") ]] || return 1
  fi
)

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
  download) download_item "${2:-}" ;;
  steam-signin) steam_signin ;;
  steam-session) if [[ -s $steam_user_file ]]; then stat -c %y -- "$steam_user_file"; fi ;;
  status|apply|toggle) python "$plugin_dir/backend.py" "$1" "$config_file" "${2:-}" ;;
  *) exit 2 ;;
esac
