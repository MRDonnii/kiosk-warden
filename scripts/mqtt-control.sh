#!/usr/bin/env bash
set -uo pipefail
source "$HOME/kiosk/mqtt-lib.sh"
export DISPLAY="${DISPLAY:-:0}"
export XAUTHORITY="${XAUTHORITY:-$HOME/.Xauthority}"

MODE_FILE="$HOME/kiosk/window_mode"
SCREEN_FILE="$HOME/kiosk/screen_state"
WAKE_FILE="$HOME/kiosk/wake_pending"
THEME_FILE="$HOME/kiosk/theme"
ZOOM_FILE="$HOME/kiosk/page_zoom"
KEYBOARD_FILE="$HOME/kiosk/keyboard_state"
VERSION_FILE="$HOME/kiosk/version"
ERROR_FILE="$HOME/kiosk/errors"
CHROME_LIFECYCLE="$HOME/kiosk/chrome-lifecycle.py"
UPDATE_CHANNEL_FILE="$HOME/kiosk/update_channel"
POWER_PROFILE_FILE="$HOME/kiosk/power_profile"
# 1 in "mqtt-control.sh do": the functions then report failures. The listener ignores their exit codes.
DO_MODE=0

kiosk_output() {
  xrandr --query 2>/dev/null | awk '/ connected/ {print $1; exit}'
}

chrome_window() {
  wmctrl -lx | awk 'tolower($0) ~ /google-chrome|chromium/ {print $1; exit}'
}

focus_chrome() {
  local win
  win="$(chrome_window || true)"
  [[ -n "$win" ]] && wmctrl -ia "$win" || true
  sleep 0.2
}

restart_kiosk() {
  systemctl --user restart kiosk-chrome.service || "$HOME/kiosk/start-kiosk.sh" >/dev/null 2>&1 &
}

publish_state() {
  mqtt_pub "$BASE_TOPIC/state/$1" "$2" -r || true
}

publish_smartdash_state() {
  local status_file="$HOME/kiosk/smartdash_status.json" payload supported state
  "$CHROME_LIFECYCLE" status >/dev/null 2>&1 || true
  payload="$(jq -c '.' "$status_file" 2>/dev/null)" || payload='{"supported":false,"error":"status_unavailable"}'
  mqtt_pub "$BASE_TOPIC/smartdash/status" "$payload" -r || true
  supported="$(jq -r '.supported // false' <<<"$payload")"
  state="$(jq -r '.state // empty' <<<"$payload")"
  if [[ "$supported" == true ]]; then
    mqtt_pub "$BASE_TOPIC/smartdash/availability" "online" -r || true
    [[ "$state" == active ]] && publish_state smartdash_rendering "ON" || publish_state smartdash_rendering "OFF"
  else
    mqtt_pub "$BASE_TOPIC/smartdash/availability" "offline" -r || true
    mqtt_pub "$BASE_TOPIC/state/smartdash_rendering" "" -r || true
  fi
}

set_smartdash_rendering() {
  local requested="${1,,}"
  case "$requested" in
    active|on|1|true) requested=active ;;
    idle|off|0|false) requested=idle ;;
    *) return 0 ;;
  esac
  "$CHROME_LIFECYCLE" "$requested" >/dev/null 2>&1 || true
  publish_smartdash_state
}

smartdash_status_loop() {
  while true; do publish_smartdash_state; sleep 15; done
}

set_update_channel() {
  local channel="${1,,}" state
  [[ "$channel" == beta ]] || channel=stable
  printf '%s\n' "$channel" > "$UPDATE_CHANNEL_FILE"
  publish_state update_channel "${channel^}"
  state="$("$HOME/kiosk/self-update.sh" check "$channel" 2>/dev/null)" || return 0
  mqtt_pub "$BASE_TOPIC/update/state" "$(jq -c '{installed_version,latest_version,title,release_url,release_summary,in_progress} | with_entries(select(.value != null))' <<<"$state")" -r || true
}

set_power_profile() {
  local profile="${1,,}"
  case "$profile" in
    "strømbesparelse"|"power saver"|power-saver) profile="power-saver"; state="Strømbesparelse" ;;
    balanceret|balanced) profile="balanced"; state="Balanceret" ;;
    ydelse|performance) profile="performance"; state="Ydelse" ;;
    *) return 0 ;;
  esac
  powerprofilesctl set "$profile" >/dev/null 2>&1 || return 0
  printf '%s\n' "$profile" > "$POWER_PROFILE_FILE"
  publish_state power_profile "$state"
}

restart_warden() {
  systemd-run --user --collect --on-active=1s --unit="kiosk-warden-restart-$(date +%s)" \
    /bin/sh -c 'systemctl --user restart kiosk-mqtt-stats.service kiosk-mqtt-control.service kiosk-watchdog.service kiosk-health.service kiosk-capabilities.service kiosk-input-guardian.service kiosk-adaptive-brightness.service kiosk-chrome.service kiosk-webui.service; systemctl --user disable --now kiosk-vnc.service kiosk-novnc.service' \
    >/dev/null 2>&1 || true
}

set_conf_value() {
  local key="$1" value="$2"
  python3 - "$HOME/kiosk/kiosk.conf" "$key" "$value" <<'PY'
from pathlib import Path
import re
import sys

path = Path(sys.argv[1])
key = sys.argv[2]
value = re.sub(r"[\r\n\0]", "", sys.argv[3])
# Same rules as write_conf in webui/server.py: bash sources the file, sed reads these keys raw.
if key in ("KIOSK_URL", "WEBUI_USERNAME", "WEBUI_PASSWORD_HASH") and re.search(r'[\\$`"]', value):
    sys.exit(f'{key} må ikke indeholde " $ ` eller \\.')
entry = key + '="' + re.sub(r'([\\$`"])', r"\\\1", value) + '"'
lines = path.read_text().splitlines()
out = []
seen = False
for line in lines:
    if line.startswith(key + "="):
        out.append(entry)
        seen = True
    else:
        out.append(line)
if not seen:
    out.append(entry)
path.write_text("\n".join(out) + "\n")
PY
}

set_kiosk_url() {
  local url="$1"
  python3 - "$url" <<'PY' >/dev/null 2>&1 || return 1
import re, sys
raise SystemExit(0 if re.fullmatch(r"https?://[^\s\"'\\]+", sys.argv[1]) else 1)
PY
  local profile
  profile="$(python3 - "$url" <<'PY'
import json, pathlib, sys
url = sys.argv[1]
try:
    profiles = json.loads((pathlib.Path.home() / "kiosk/profiles.json").read_text())["profiles"]
except (OSError, ValueError, KeyError):
    raise SystemExit(0)
for item in profiles:
    if item.get("url") == url:
        print(item["name"])
        break
PY
)" || return 1
  if [[ -n "$profile" ]]; then
    "$HOME/kiosk/profile-manager.py" switch "$profile" >/dev/null 2>&1 || return 1
  elif (( DO_MODE )); then
    return 3
  fi
  source "$HOME/kiosk/kiosk.conf"
  publish_state url "$KIOSK_URL"
}

set_window_mode() {
  local mode="$1"
  case "$mode" in
    kiosk|Kiosk|Maximized|maximized) mode="Kiosk" ;;
    fullscreen|Fullscreen) mode="Fullscreen" ;;
    windowed|Windowed) mode="Windowed" ;;
    *) return 0 ;;
  esac
  printf '%s\n' "$mode" > "$MODE_FILE"
  publish_state window_mode "$mode"
  restart_kiosk
}

set_zoom() {
  local zoom="$1"
  zoom="${zoom%%%}"
  if ! [[ "$zoom" =~ ^[0-9]+$ ]]; then return 0; fi
  case "$zoom" in
    50|75|90|100|110|125|150|175|200) ;;
    *) return 0 ;;
  esac
  printf '%s%%\n' "$zoom" > "$ZOOM_FILE"
  publish_state page_zoom "${zoom}%"
  focus_chrome
  if ! xdotool key ctrl+0; then
    (( DO_MODE )) && return 1
  fi
  case "$zoom" in
    50) keys=5; key="ctrl+minus" ;;
    75) keys=3; key="ctrl+minus" ;;
    90) keys=1; key="ctrl+minus" ;;
    100) keys=0; key="" ;;
    110) keys=1; key="ctrl+plus" ;;
    125) keys=2; key="ctrl+plus" ;;
    150) keys=4; key="ctrl+plus" ;;
    175) keys=6; key="ctrl+plus" ;;
    200) keys=7; key="ctrl+plus" ;;
  esac
  if (( keys > 0 )); then
    for _ in $(seq 1 "$keys"); do xdotool key "$key" || true; sleep 0.05; done
  fi
}

screen_on() {
  local rc=0 state="ON"
  "$HOME/kiosk/warden-state.sh" on || rc=1
  publish_smartdash_state
  # A failed "do" must not tell Home Assistant that the screen changed.
  (( DO_MODE && rc )) && state="$(cat "$SCREEN_FILE" 2>/dev/null || echo ON)"
  publish_state screen "$state"
  publish_state warden_state "$(cat "$HOME/kiosk/warden_state" 2>/dev/null || echo UNKNOWN)"
  return "$rc"
}

screen_off() {
  local rc=0 state="OFF"
  "$HOME/kiosk/warden-state.sh" off || rc=1
  publish_smartdash_state
  # A failed "do" must not tell Home Assistant that the screen changed.
  (( DO_MODE && rc )) && state="$(cat "$SCREEN_FILE" 2>/dev/null || echo ON)"
  publish_state screen "$state"
  publish_state warden_state "$(cat "$HOME/kiosk/warden_state" 2>/dev/null || echo UNKNOWN)"
  return "$rc"
}

# On-screen keyboard (Claude AI, 2026-11-21): Chrome runs fullscreen under Openbox, which stacks a fullscreen window
# above docked windows, so a docked Onboard stayed hidden behind the page. Onboard is therefore shown undocked and
# forced to the top, over the bottom third of the screen. The X keymap follows /etc/default/keyboard, because the X
# server can start with "us" even when the system layout is e.g. "dk" (then Onboard had no æ, ø and å).
apply_system_keymap() {
  local want
  command -v setxkbmap >/dev/null 2>&1 || return 0
  want="$( . "${KIOSK_KEYBOARD_DEFAULTS:-/etc/default/keyboard}" 2>/dev/null; printf '%s' "${XKBLAYOUT%%,*}" )"
  [[ -n "$want" ]] || return 0
  if xkbcomp "${DISPLAY:-:0}" - 2>/dev/null | grep -m1 xkb_symbols | grep -Eq "\+${want}([+(:\"]|$)"; then
    return 0
  fi
  setxkbmap "$want" 2>/dev/null || true
}

prepare_onboard() {
  local geo w h kb_h orient
  geo="$(xdotool getdisplaygeometry 2>/dev/null)" || return 0
  w="$(awk '{print $1}' <<<"$geo")"
  h="$(awk '{print $2}' <<<"$geo")"
  [[ -z "$w" || -z "$h" ]] && return 0
  kb_h=$(( h / 3 ))
  orient=landscape
  (( h > w )) && orient=portrait
  gsettings set org.onboard.window docking-enabled false 2>/dev/null || true
  gsettings set org.onboard.window force-to-top true 2>/dev/null || true
  gsettings set "org.onboard.window.$orient" x 0 2>/dev/null || true
  gsettings set "org.onboard.window.$orient" y "$(( h - kb_h ))" 2>/dev/null || true
  gsettings set "org.onboard.window.$orient" width "$w" 2>/dev/null || true
  gsettings set "org.onboard.window.$orient" height "$kb_h" 2>/dev/null || true
}


keyboard_on() {
  apply_system_keymap
  if command -v onboard >/dev/null 2>&1; then
    if ! pgrep -x onboard >/dev/null; then
      prepare_onboard
      onboard >/dev/null 2>&1 &
    fi
  elif command -v gnome-extensions >/dev/null 2>&1; then
    gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled true || true
  fi
  printf 'ON\n' > "$KEYBOARD_FILE"
  publish_state keyboard "ON"
}

keyboard_off() {
  pkill -x onboard >/dev/null 2>&1 || true
  gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled false || true
  printf 'OFF\n' > "$KEYBOARD_FILE"
  publish_state keyboard "OFF"
}

set_theme() {
  local theme="$1"
  local rc=0
  case "$theme" in
    Dark|dark) theme="Dark"; gsettings set org.gnome.desktop.interface color-scheme prefer-dark || rc=1 ;;
    Light|light) theme="Light"; gsettings set org.gnome.desktop.interface color-scheme prefer-light || rc=1 ;;
    Auto|auto) theme="Auto"; gsettings reset org.gnome.desktop.interface color-scheme || rc=1 ;;
    *) return 0 ;;
  esac
  (( DO_MODE && rc )) && return 1
  printf '%s\n' "$theme" > "$THEME_FILE"
  publish_state theme "$theme"
}

set_volume() {
  local volume="$1"
  volume="${volume%%%}"
  if ! [[ "$volume" =~ ^[0-9]+$ ]]; then return 0; fi
  if (( volume > 100 )); then volume=100; fi
  local rc=0
  if command -v pactl >/dev/null 2>&1; then
    pactl set-sink-volume @DEFAULT_SINK@ "${volume}%" >/dev/null 2>&1 || rc=1
  else
    rc=1
  fi
  (( DO_MODE && rc )) && return 1
  printf '%s\n' "$volume" > "$HOME/kiosk/volume"
  publish_state volume "$volume"
}

set_brightness() {
  local value="${1%%%}"
  [[ "$value" =~ ^[0-9]+$ ]] || return 0
  value="$($HOME/kiosk/hardware-control.py brightness-set "$value" 2>/dev/null)" || return 1
  publish_state brightness "$value"
}

set_microphone() {
  local value="${1%%%}"
  [[ "$value" =~ ^[0-9]+$ ]] || return 0
  value="$($HOME/kiosk/hardware-control.py microphone-set "$value" 2>/dev/null)" || return 1
  publish_state microphone "$value"
}

set_profile() {
  local name="$1"
  "$HOME/kiosk/profile-manager.py" switch "$name" >/dev/null 2>&1 || return 0
  source "$HOME/kiosk/kiosk.conf"
  publish_state kiosk_profile "$name"
  publish_state url "$KIOSK_URL"
}

set_profile_url() {
  "$HOME/kiosk/profile-manager.py" set-active-url "$1" >/dev/null 2>&1 || return 0
  source "$HOME/kiosk/kiosk.conf"
  publish_state url "$KIOSK_URL"
}

set_profile_zoom() {
  "$HOME/kiosk/profile-manager.py" set-active-zoom "${1%%%}" >/dev/null 2>&1 || return 0
  publish_state page_zoom "$(cat "$ZOOM_FILE" 2>/dev/null || echo 100)"
  publish_state url "$(sed -n 's/^KIOSK_URL="\(.*\)"$/\1/p' "$HOME/kiosk/kiosk.conf")"
}

backup_kiosk() {
  "$HOME/kiosk/backup-kiosk.sh" >/dev/null 2>&1 || true
}

restart_codex_remote() {
  systemctl --user restart codex-remote-control.service
}

handle_update_install() {
  systemd-run --user --collect --unit="kiosk-self-update-$(date +%s)" \
    "$HOME/kiosk/self-update.sh" >/dev/null 2>&1 || true
}

# Operating system updates (Home Assistant's Install button on System Updates); system-updates.sh reports the progress.
handle_system_updates_install() {
  systemd-run --user --collect --unit="kiosk-system-update-$(date +%s)" \
    "$HOME/kiosk/system-updates.sh" install >/dev/null 2>&1 || true
}

# Claude Code CLI (Home Assistant's Install button on Claude Code); claude-code-update.sh reports the progress.
handle_claude_code_install() {
  systemd-run --user --collect --unit="kiosk-claude-code-update-$(date +%s)" \
    "$HOME/kiosk/claude-code-update.sh" install >/dev/null 2>&1 || true
}

# Codex CLI (Home Assistant's Install button on Codex CLI); codex-update.sh reports the progress.
handle_codex_cli_install() {
  systemd-run --user --collect --unit="kiosk-codex-update-$(date +%s)" \
    "$HOME/kiosk/codex-update.sh" install >/dev/null 2>&1 || true
}

handle_codex_remote_command() {
  case "$1" in
    restart) restart_codex_remote ;;
  esac
}

handle_command() {
  case "$1" in
    # Through Chrome's debug port: a key press only reaches a focused window, and in the X11 kiosk session (Openbox)
    # F5 never reloaded the page, so Home Assistant's Refresh button did nothing. The keys stay as a fallback.
    reload|refresh) "$CHROME_LIFECYCLE" reload >/dev/null 2>&1 || { focus_chrome; xdotool key F5 || true; } ;;
    hard_reload) "$CHROME_LIFECYCLE" hard-reload >/dev/null 2>&1 || { focus_chrome; xdotool key ctrl+F5 || true; } ;;
    restart_chrome|home) restart_kiosk ;;
    screen_off|OFF) screen_off ;;
    screen_on|ON) screen_on ;;
    keyboard_on) keyboard_on ;;
    keyboard_off) keyboard_off ;;
    fullscreen) focus_chrome; xdotool key F11 || true ;;
    Kiosk|Fullscreen|Windowed|Maximized|kiosk|fullscreen|windowed|maximized) set_window_mode "$1" ;;
    Dark|Light|Auto|dark|light|auto) set_theme "$1" ;;
    http://*|https://*) set_kiosk_url "$1" ;;
    backup) backup_kiosk ;;
    self_test) "$HOME/kiosk/kiosk-self-test.sh" >/dev/null 2>&1 || true ;;
    diagnostics) "$HOME/kiosk/create-diagnostics.sh" >/dev/null 2>&1 || true ;;
    recover) "$HOME/kiosk/warden-state.sh" recover "MQTT command" >/dev/null 2>&1 || true ;;
    restart_warden) restart_warden ;;
    reboot) sudo /sbin/reboot ;;
    shutdown) sudo /sbin/poweroff ;;
  esac
}

listen_topic() {
  local topic="$1" handler="$2"
  while true; do
    mqtt_sub "$topic" | while IFS= read -r payload; do
      "$handler" "$payload"
    done
    sleep 5
  done
}

# --- Direct control without MQTT: "mqtt-control.sh do <verb> [value]" and "mqtt-control.sh state". -----------------

fail() { printf '%s\n' "$1" >&2; exit 1; }

screen_is_off() { [[ "$(cat "$SCREEN_FILE" 2>/dev/null)" == OFF ]]; }

# One-shot calls publish in the background: a missing or dead broker must neither delay nor fail the action.
use_background_publish() {
  : "${BASE_TOPIC:=kiosk}"
  mqtt_pub() {
    [[ -n "${MQTT_HOST:-}" ]] || return 0
    local args=(-h "$MQTT_HOST" -p "${MQTT_PORT:-1883}" -t "$1" -m "$2" "${@:3}")
    [[ -n "${MQTT_USER:-}" ]] && args+=(-u "$MQTT_USER")
    [[ -n "${MQTT_PASS:-}" ]] && args+=(-P "$MQTT_PASS")
    timeout 5 mosquitto_pub "${args[@]}" </dev/null >/dev/null 2>&1 &
  }
  # Nothing started from here may hold on to the caller's pipes or make it wait for Chrome.
  restart_kiosk() {
    systemctl --user restart --no-block kiosk-chrome.service >/dev/null 2>&1 ||
      { "$HOME/kiosk/start-kiosk.sh" </dev/null >/dev/null 2>&1 & }
  }
}

reload_page() {
  local mode="$1" key="$2"
  "$CHROME_LIFECYCLE" "$mode" >/dev/null 2>&1 && return 0
  # A key press would wake a sleeping screen.
  screen_is_off && return 1
  focus_chrome
  xdotool key "$key"
}

do_action() {
  local verb="${1:-}" value="${2:-}" rc=0
  case "$verb" in
    screen_on|screen_off|keyboard_on|keyboard_off|reload|hard_reload)
      (( $# == 1 )) || fail "Handlingen tager ingen værdi." ;;
    brightness|volume|microphone)
      value="${value%\%}"
      (( $# == 2 )) && [[ "$value" =~ ^[0-9]{1,3}$ ]] && (( 10#$value <= 100 )) || fail "Værdien skal være et helt tal fra 0 til 100."
      value=$(( 10#$value )) ;;
    zoom)
      value="${value%\%}"
      (( $# == 2 )) && [[ "$value" =~ ^(50|75|90|100|110|125|150|175|200)$ ]] || fail "Zoom skal være 50, 75, 90, 100, 110, 125, 150, 175 eller 200." ;;
    url)
      (( $# == 2 )) && (( ${#value} <= 2000 )) && [[ "$value" =~ ^https?://[^[:space:]\"\'\\\$\`]+$ ]] || fail "Adressen skal starte med http:// eller https:// og må ikke indeholde mellemrum, ' \" \$ \` eller \\." ;;
    window_mode)
      (( $# == 2 )) && [[ "$value" =~ ^(Kiosk|Fullscreen|Windowed|Maximized)$ ]] || fail "Vinduestilstanden skal være Kiosk, Fullscreen eller Windowed." ;;
    theme)
      (( $# == 2 )) && [[ "$value" =~ ^(Dark|Light|Auto)$ ]] || fail "Temaet skal være Dark, Light eller Auto." ;;
    *) fail "Ukendt handling." ;;
  esac

  DO_MODE=1
  use_background_publish
  case "$verb" in
    screen_on) screen_on >/dev/null 2>&1 || fail "Skærmen kunne ikke tændes." ;;
    screen_off) screen_off >/dev/null 2>&1 || fail "Skærmen kunne ikke slukkes." ;;
    brightness) set_brightness "$value" >/dev/null 2>&1 || fail "Lysstyrken kunne ikke ændres." ;;
    volume)
      [[ "$(jq -r '.audio.output' "$HOME/kiosk/capabilities.json" 2>/dev/null)" != false ]] || fail "Maskinen har ingen lydudgang."
      set_volume "$value" >/dev/null 2>&1 || fail "Lydstyrken kunne ikke ændres." ;;
    microphone) set_microphone "$value" >/dev/null 2>&1 || fail "Mikrofonen kunne ikke justeres." ;;
    keyboard_on)
      has_keyboard || fail "Maskinen har intet skærmtastatur."
      keyboard_on >/dev/null 2>&1 || fail "Tastaturet kunne ikke vises." ;;
    keyboard_off) keyboard_off >/dev/null 2>&1 || fail "Tastaturet kunne ikke skjules." ;;
    zoom)
      # The zoom is set with key presses, which would wake a sleeping screen.
      screen_is_off && fail "Tænd skærmen, før zoom ændres."
      set_zoom "$value" >/dev/null 2>&1 || fail "Zoom kunne ikke ændres." ;;
    url)
      set_kiosk_url "$value" >/dev/null 2>&1 || rc=$?
      (( rc != 3 )) || fail "Adressen hører ikke til nogen kioskprofil."
      (( rc == 0 )) || fail "Siden kunne ikke skiftes." ;;
    window_mode) set_window_mode "$value" >/dev/null 2>&1 || fail "Vinduestilstanden kunne ikke ændres." ;;
    theme) set_theme "$value" >/dev/null 2>&1 || fail "Temaet kunne ikke ændres." ;;
    reload) reload_page reload F5 >/dev/null 2>&1 || fail "Siden kunne ikke genindlæses." ;;
    hard_reload) reload_page hard-reload ctrl+F5 >/dev/null 2>&1 || fail "Siden kunne ikke genindlæses." ;;
  esac
  exit 0
}

has_keyboard() { command -v onboard >/dev/null 2>&1 || command -v gnome-extensions >/dev/null 2>&1; }

file_value() { cat "$HOME/kiosk/$1" 2>/dev/null || printf '%s' "${2:-}"; }

# State files and capabilities.json only (plus quick reads of sysfs and PulseAudio). Never touches the display.
print_state() {
  local caps="$HOME/kiosk/capabilities.json" has_light has_output has_mic backend
  local screen=unknown brightness="" volume="" microphone="" keyboard=null zoom url
  IFS=$'\t' read -r has_light has_output has_mic backend < <(jq -r '[.display.brightness, .audio.output, .audio.microphone, .display.brightness_backend] | map(tostring) | @tsv' "$caps" 2>/dev/null)
  case "$(file_value screen_state)" in ON) screen=on ;; OFF) screen=off ;; esac
  if [[ "${has_light:-}" == true ]]; then
    if [[ "${backend:-}" == ddc ]]; then
      # DDC is slow: use the value hardware-control.py remembered, else fetch it for the next call.
      brightness="$(file_value brightness)"
      if [[ -z "$brightness" && "$screen" != off ]]; then
        timeout 10 "$HOME/kiosk/hardware-control.py" brightness-get </dev/null >/dev/null 2>&1 &
      fi
    else
      brightness="$(timeout 1 "$HOME/kiosk/hardware-control.py" brightness-get 2>/dev/null)" || brightness=""
    fi
  fi
  if [[ "${has_output:-}" != false ]] && command -v pactl >/dev/null 2>&1; then
    volume="$(file_value volume)"
    [[ -n "$volume" ]] || volume="$(timeout 1 pactl get-sink-volume @DEFAULT_SINK@ 2>/dev/null | grep -om1 '[0-9]*%' | tr -d %)"
  fi
  if [[ "${has_mic:-}" == true ]]; then
    microphone="$(timeout 1 "$HOME/kiosk/hardware-control.py" microphone-get 2>/dev/null)" || microphone=""
  fi
  if has_keyboard; then
    keyboard=false
    [[ "$(file_value keyboard_state)" != ON ]] || keyboard=true
  fi
  zoom="$(file_value page_zoom 100)"
  url="$(source "$HOME/kiosk/kiosk.conf" >/dev/null 2>&1; printf '%s' "${KIOSK_URL:-}")"
  jq -cn --arg screen "$screen" --arg brightness "$brightness" --arg volume "$volume" --arg microphone "$microphone" \
    --argjson keyboard "$keyboard" --arg zoom "${zoom%\%}" --arg url "$url" \
    --arg window_mode "$(file_value window_mode Kiosk)" --arg theme "$(file_value theme Dark)" --arg profile "$(file_value active_profile)" \
    'def num: if test("^[0-9]+$") then tonumber else null end;
     {screen:$screen, brightness:($brightness|num), volume:($volume|num), microphone:($microphone|num), keyboard:$keyboard,
      zoom:(($zoom|num) // 100), url:$url, window_mode:$window_mode, theme:$theme,
      profile:(if $profile == "" then null else $profile end)}'
}

if (( $# > 0 )); then
  case "$1" in
    do) shift; do_action "$@" ;;
    state) (( $# == 1 )) && { print_state; exit; }; fail "Brug: mqtt-control.sh state" ;;
    *) fail "Brug: mqtt-control.sh [do <handling> [værdi] | state]" ;;
  esac
fi

source "$HOME/kiosk/kiosk.conf"
mqtt_persistent_start control
publish_state url "$KIOSK_URL"
publish_state window_mode "$(cat "$MODE_FILE" 2>/dev/null || echo Kiosk)"
publish_state screen "$(cat "$SCREEN_FILE" 2>/dev/null || echo ON)"
publish_state warden_state "$(cat "$HOME/kiosk/warden_state" 2>/dev/null || echo UNKNOWN)"
publish_state keyboard "$(cat "$KEYBOARD_FILE" 2>/dev/null || echo OFF)"
publish_state theme "$(cat "$THEME_FILE" 2>/dev/null || echo Dark)"
publish_state page_zoom "$(cat "$ZOOM_FILE" 2>/dev/null || echo 100)"
publish_state version "$(cat "$VERSION_FILE" 2>/dev/null || echo 1.5.0)"
publish_state update_channel "$(sed 's/.*/\u&/' "$UPDATE_CHANNEL_FILE" 2>/dev/null || echo Stable)"
case "$(powerprofilesctl get 2>/dev/null || true)" in power-saver) publish_state power_profile "Strømbesparelse" ;; balanced) publish_state power_profile "Balanceret" ;; performance) publish_state power_profile "Ydelse" ;; esac

listen_topic "$BASE_TOPIC/set_url" set_kiosk_url &
listen_topic "$BASE_TOPIC/set_profile_url" set_profile_url &
listen_topic "$BASE_TOPIC/set_profile_zoom" set_profile_zoom &
listen_topic "$BASE_TOPIC/set_zoom" set_zoom &
listen_topic "$BASE_TOPIC/set_theme" set_theme &
listen_topic "$BASE_TOPIC/set_volume" set_volume &
listen_topic "$BASE_TOPIC/set_brightness" set_brightness &
listen_topic "$BASE_TOPIC/set_microphone" set_microphone &
listen_topic "$BASE_TOPIC/set_profile" set_profile &
listen_topic "$BASE_TOPIC/set_update_channel" set_update_channel &
listen_topic "$BASE_TOPIC/set_power_profile" set_power_profile &
listen_topic "$BASE_TOPIC/set_smartdash_rendering" set_smartdash_rendering &
smartdash_status_loop &
listen_topic "$CODEX_REMOTE_TOPIC/command" handle_codex_remote_command &
listen_topic "$BASE_TOPIC/update/install" handle_update_install &
listen_topic "$BASE_TOPIC/system_updates/install" handle_system_updates_install &
listen_topic "$BASE_TOPIC/claude_code/install" handle_claude_code_install &
listen_topic "$BASE_TOPIC/codex_cli/install" handle_codex_cli_install &
listen_topic "$BASE_TOPIC/command" handle_command
