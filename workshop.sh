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
  local configured
  configured=$(setting "$1") || return 1
  if [[ -n $configured ]]; then
    [[ $configured == /* && -x $configured && ! -d $configured ]] || return 1
    printf '%s\n' "$configured"
  elif [[ $1 == renderer ]] && command -v "$2" >/dev/null 2>&1; then
    command -v "$2"
  elif [[ $1 == renderer && -x $HOME/.local/opt/steam-workshop-renderer/linux-wallpaperengine && ! -d $HOME/.local/opt/steam-workshop-renderer/linux-wallpaperengine ]]; then
    printf '%s\n' "$HOME/.local/opt/steam-workshop-renderer/linux-wallpaperengine"
  else
    command -v "$2"
  fi
}

library() { python "$plugin_dir/library.py" "$config_file" "$@"; }

current_background() { readlink -f "$background" 2>/dev/null || true; }

set_background() {
  local target
  target=$(realpath -e -- "$1") || return 1
  [[ $(current_background) != "$target" ]] || return 0
  timeout 12 omarchy theme bg set "$target" || return 1
  for ((sample = 0; sample < 50; sample++)); do
    if [[ $(current_background) == "$target" ]]; then return 0; fi
    sleep 0.1
  done
  return 1
}

static_background() {
  local current="$1" fallback file
  case "${current,,}" in
    *.jpg|*.jpeg|*.png|*.webp) [[ ! -f $current ]] || { printf '%s\n' "$current"; return; } ;;
  esac
  fallback=$(setting fallback) || return 1
  if [[ $fallback == /* && -f $fallback && ${fallback,,} =~ \.(jpe?g|png|webp)$ ]]; then
    printf '%s\n' "$fallback"
    return
  fi
  while IFS= read -r -d '' file; do
    if [[ ${file,,} =~ \.(jpe?g|png|webp)$ ]]; then
      printf '%s\n' "$file"
      return
    fi
  done < <(find -L "$omarchy_state/theme/backgrounds" -maxdepth 1 -type f -print0 2>/dev/null | sort -z)
  return 1
}

stop_scene() {
  if systemctl --user is-active --quiet "$unit"; then
    systemctl --user stop "$unit"
  fi
}

playback_field() {
  [[ -f $playback ]] || return 0
  jq -er --arg field "$1" '.[$field] // "" | strings' "$playback"
}

active_id() {
  local target kind
  target=$(playback_field target) || return 1
  kind=$(playback_field kind) || return 1
  if [[ -n $target && $(current_background) == "$target" ]]; then
    if [[ $kind == video ]] || systemctl --user is-active --quiet "$unit"; then
      playback_field id
    fi
  fi
}

sync_background() {
  local target
  target=$(playback_field target) || return 1
  if [[ -n $target && $(current_background) != "$target" && -d $state_dir ]]; then
    (
      flock -n 8 || exit 0
      [[ $(current_background) == "$(playback_field target)" ]] || stop_scene
    ) 8>"$state_dir/lock"
  fi
  active_id
}

start_scene() (
  local scene="$1" renderer="$2" assets="$3" monitor trial
  local -a output_args=()
  while IFS= read -r monitor; do
    output_args+=(--screen-root "$monitor" --bg "$scene" --scaling fill --render-scale 0.75)
  done < <(hyprctl -j monitors | jq -r '.[].name')
  (("${#output_args[@]}" > 0)) || return 1

  trial=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/steam-wallpaper-ready.XXXXXXXX")
  trap 'rm -f -- "$trial/frame.png"; rmdir -- "$trial"' EXIT
  systemd-run --user --quiet --collect --unit "$unit" --property=Type=exec \
    --setenv="WAYLAND_DISPLAY=$WAYLAND_DISPLAY" --setenv="HYPRLAND_INSTANCE_SIGNATURE=$HYPRLAND_INSTANCE_SIGNATURE" \
    "$renderer" --assets-dir "$assets" --layer bottom --fps 30 --fps-battery 15 \
    --silent --disable-mouse --screenshot "$trial/frame.png" "${output_args[@]}" || return 1

  local sample
  for ((sample = 0; sample < 80; sample++)); do
    if [[ -s $trial/frame.png ]]; then return 0; fi
    if ! systemctl --user is-active --quiet "$unit"; then return 1; fi
    sleep 0.15
  done
  stop_scene
  return 1
)

apply_item() {
  local id="$1" item kind path target current restore renderer assets pending previous_id previous_kind
  [[ $id =~ ^[0-9]{1,20}$ ]] || return 1
  item=$(library find "$id") || return 1
  kind=$(jq -r '.kind' <<<"$item")
  current=$(current_background)
  restore="$current"
  previous_id=$(active_id) || return 1
  if [[ -n $previous_id ]]; then
    previous_kind=$(playback_field kind) || return 1
    restore=$(playback_field restore) || return 1
  fi
  if [[ ! -f $restore ]]; then
    restore=$(static_background "$current") || return 1
  fi

  case "$kind" in
    video)
      target=$(jq -er '.file' <<<"$item") || return 1
      stop_scene
      if ! set_background "$target"; then
        restore_previous "$current" "$previous_id" "${previous_kind:-}" || printf 'Could not restore previous wallpaper.\n' >&2
        return 1
      fi
      ;;
    scene)
      renderer=$(find_tool renderer linux-wallpaperengine) || return 6
      assets=$(setting assets) || return 6
      if [[ -z $assets ]]; then assets=$(library assets) || return 6; fi
      [[ $assets == /* && -d $assets ]] || return 6
      path=$(jq -er '.dir' <<<"$item") || return 1
      target=$(static_background "$current") || return 1
      stop_scene
      if ! start_scene "$path" "$renderer" "$assets" || ! set_background "$target"; then
        stop_scene
        restore_previous "$current" "$previous_id" "${previous_kind:-}" || printf 'Could not restore previous wallpaper.\n' >&2
        return 1
      fi
      ;;
    *) return 2 ;;
  esac

  pending=$(mktemp "$state_dir/playback.XXXXXXXX")
  jq -nc --arg id "$id" --arg kind "$kind" --arg target "$(current_background)" \
    --arg restore "$restore" '{id:$id, kind:$kind, target:$target, restore:$restore}' >"$pending"
  mv -f -- "$pending" "$playback"
}

restore_previous() {
  local background_path="$1" previous_id="$2" previous_kind="$3" item path renderer assets
  set_background "$background_path" || return 1
  [[ $previous_kind == scene ]] || return 0
  item=$(library find "$previous_id") || return 1
  path=$(jq -er '.dir' <<<"$item") || return 1
  renderer=$(find_tool renderer linux-wallpaperengine) || return 1
  assets=$(setting assets) || return 1
  if [[ -z $assets ]]; then assets=$(library assets) || return 1; fi
  [[ $assets == /* && -d $assets ]] || return 1
  start_scene "$path" "$renderer" "$assets"
}

steam_user_file="$state_dir/steam-user"

steam_ready() {
  umask 077
  mkdir -p "$state_dir"
  exec 9>"$state_dir/download.lock"
  flock -n 9 || return 1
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
    for tool in python jq curl inotifywait; do
      if ! command -v "$tool" >/dev/null 2>&1; then printf '%s\n' "$tool"; fi
    done
    ;;
  list) library list ;;
  download) download_item "${2:-}" ;;
  steam-signin) steam_signin ;;
  steam-session) if [[ -s $steam_user_file ]]; then stat -c %y -- "$steam_user_file"; fi ;;
  status) sync_background ;;
  apply|toggle)
    mkdir -p "$state_dir"
    exec 9>"$state_dir/lock"
    flock -n 9 || exit 1
    if [[ $1 == apply ]]; then
      apply_item "${2:-}"
    elif id=$(active_id) && [[ -n $id ]]; then
      previous_kind=$(playback_field kind)
      current=$(current_background)
      restore=$(playback_field restore)
      if [[ ! -f $restore ]]; then restore=$(static_background "$(current_background)"); fi
      stop_scene
      if ! set_background "$restore"; then
        restore_previous "$current" "$id" "$previous_kind" || printf 'Could not restore previous wallpaper.\n' >&2
        exit 1
      fi
    else
      id=$(playback_field id)
      [[ -n $id ]] || exit 7
      apply_item "$id"
    fi
    ;;
  *) exit 2 ;;
esac
