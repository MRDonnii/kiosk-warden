#!/usr/bin/env bash
set -euo pipefail
source "$HOME/kiosk/mqtt-lib.sh"

# Screenshot capture was removed in v1.18.26. Discovery is executed from the
# freshly installed files even when an older updater owns the current process,
# so this is the reliable first-update migration point.
rm -f "$HOME/kiosk/take-screenshot.sh"
if [[ -d "$HOME/kiosk/screenshots" ]]; then
  find "$HOME/kiosk/screenshots" -maxdepth 1 -type f -delete
  rmdir "$HOME/kiosk/screenshots" 2>/dev/null || true
fi
# Services introduced after the updater itself was installed must be enabled
# from a freshly copied script during the first upgrade.
if [[ -f "$HOME/.config/systemd/user/kiosk-profile-scheduler.service" ]]; then
  systemctl --user enable --now kiosk-profile-scheduler.service >/dev/null 2>&1 || true
fi

hardware_model="$(cat /sys/devices/virtual/dmi/id/product_name 2>/dev/null || tr -d '\0' </proc/device-tree/model 2>/dev/null || uname -m)"
os_name="$(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-Linux}")"
device_json="$(jq -cn --arg id "$KIOSK_ID" --arg name "$KIOSK_NAME" --arg manufacturer "Linux Kiosk" \
  --arg model "$hardware_model" --arg sw "$os_name" \
  '{identifiers:[$id], name:$name, manufacturer:$manufacturer, model:$model, sw_version:$sw}')"
CAPABILITIES_FILE="$HOME/kiosk/capabilities.json"
[[ -f "$CAPABILITIES_FILE" ]] || "$HOME/kiosk/capability-probe.py" >/dev/null 2>&1 || true
capabilities="$(cat "$CAPABILITIES_FILE" 2>/dev/null || echo '{}')"

publish_config() {
  mqtt_pub "homeassistant/$1/${KIOSK_ID}/$2/config" "$3" -r
}

sensor() {
  local object="$1" name="$2" topic="$3" unit="${4:-}" icon="${5:-}" device_class="${6:-}" state_class="${7:-}" category="${8:-}"
  local payload
  payload="$(jq -cn --arg name "$name" --arg uniq "${KIOSK_ID}_${object}" --arg stat "$BASE_TOPIC/$topic" \
    --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" --arg unit "$unit" --arg icon "$icon" --arg dc "$device_class" --arg sc "$state_class" --arg cat "$category" \
    '{name:$name, unique_id:$uniq, state_topic:$stat, availability_topic:$av, payload_available:"online", payload_not_available:"offline", device:$dev}
     + (if $unit != "" then {unit_of_measurement:$unit} else {} end)
     + (if $icon != "" then {icon:$icon} else {} end)
     + (if $dc != "" then {device_class:$dc} else {} end)
     + (if $sc != "" then {state_class:$sc} else {} end)
     + (if $cat != "" then {entity_category:$cat} else {} end)')"
  publish_config sensor "$object" "$payload"
}

button() {
  local object="$1" name="$2" payload_press="$3" icon="${4:-}" command_topic="${5:-$BASE_TOPIC/command}"
  local payload
  payload="$(jq -cn --arg name "$name" --arg uniq "${KIOSK_ID}_${object}" --arg cmd "$command_topic" --arg payload "$payload_press" \
    --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" --arg icon "$icon" \
    '{name:$name, unique_id:$uniq, command_topic:$cmd, payload_press:$payload, availability_topic:$av, payload_available:"online", payload_not_available:"offline", device:$dev}
     + (if $icon != "" then {icon:$icon} else {} end)')"
  publish_config button "$object" "$payload"
}




light_entity() {
  local payload brightness
  brightness="$(jq -r '.display.brightness // false' <<<"$capabilities")"
  payload="$(jq -cn --arg name "Screen" --arg uniq "${KIOSK_ID}_screen_light" --arg cmd "$BASE_TOPIC/command" \
    --arg stat "$BASE_TOPIC/state/screen" --arg brightness_cmd "$BASE_TOPIC/set_brightness" --arg brightness_stat "$BASE_TOPIC/state/brightness" \
    --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" --argjson brightness "$brightness" \
    '{name:$name, unique_id:$uniq, command_topic:$cmd, state_topic:$stat, payload_on:"ON", payload_off:"OFF", availability_topic:$av, payload_available:"online", payload_not_available:"offline", icon:"mdi:monitor", device:$dev}
    + (if $brightness then {brightness_command_topic:$brightness_cmd,brightness_state_topic:$brightness_stat,brightness_scale:100,supported_color_modes:["brightness"]} else {supported_color_modes:["onoff"]} end)')"
  publish_config light screen "$payload"
}

capabilities_entity() {
  local payload
  payload="$(jq -cn --arg name "Capabilities" --arg uniq "${KIOSK_ID}_capabilities" --arg stat "$BASE_TOPIC/diagnostic/capabilities" --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" \
    '{name:$name,unique_id:$uniq,state_topic:$stat,value_template:"{{ value_json.platform.model | default(\"Unknown\") }}",json_attributes_topic:$stat,availability_topic:$av,payload_available:"online",payload_not_available:"offline",entity_category:"diagnostic",icon:"mdi:list-status",device:$dev}')"
  publish_config sensor capabilities "$payload"
}

binary_sensor_entity() {
  local payload
  payload="$(jq -cn --arg name "Kiosk Health" --arg uniq "${KIOSK_ID}_health" --arg stat "$BASE_TOPIC/health/status" \
    --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" \
    '{name:$name, unique_id:$uniq, state_topic:$stat, payload_on:"ON", payload_off:"OFF", device_class:"connectivity", availability_topic:$av, payload_available:"online", payload_not_available:"offline", icon:"mdi:heart-pulse", device:$dev}')"
  publish_config binary_sensor health "$payload"
}

# Only on machines with a reserve; mqtt-stats.sh keeps the marker file and the state.
reserve_entity() {
  [[ -e "$HOME/kiosk/reserve_sensor" ]] || return 0
  local payload
  payload="$(jq -cn --arg name "Reserven kræver opmærksomhed" --arg uniq "${KIOSK_ID}_reserve" --arg stat "$BASE_TOPIC/reserve/status" \
    --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" \
    '{name:$name, unique_id:$uniq, state_topic:$stat, value_template:"{{ value_json.state }}", json_attributes_topic:$stat,
      json_attributes_template:"{{ {\"text\": value_json.text} | tojson }}", payload_on:"ON", payload_off:"OFF", device_class:"problem",
      availability_topic:$av, payload_available:"online", payload_not_available:"offline", device:$dev}')"
  publish_config binary_sensor reserve "$payload"
}

smartdash_connection_entity() {
  local payload
  payload="$(jq -cn --arg name "Smartdash Connection" --arg uniq "${KIOSK_ID}_smartdash_connection" \
    --arg stat "$BASE_TOPIC/smartdash/status" --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" \
    '{name:$name, unique_id:$uniq, state_topic:$stat,
      value_template:"{{ \"ON\" if value_json.supported else \"OFF\" }}",
      json_attributes_topic:$stat, payload_on:"ON", payload_off:"OFF", device_class:"connectivity",
      availability_topic:$av, payload_available:"online", payload_not_available:"offline",
      entity_category:"diagnostic", icon:"mdi:connection", device:$dev}')"
  publish_config binary_sensor smartdash_connection "$payload"
}

smartdash_rendering_switch() {
  local payload
  payload="$(jq -cn --arg name "Smartdash Rendering" --arg uniq "${KIOSK_ID}_smartdash_rendering" \
    --arg cmd "$BASE_TOPIC/set_smartdash_rendering" --arg stat "$BASE_TOPIC/state/smartdash_rendering" \
    --arg av "$BASE_TOPIC/smartdash/availability" --argjson dev "$device_json" \
    '{name:$name, unique_id:$uniq, command_topic:$cmd, state_topic:$stat,
      payload_on:"active", payload_off:"idle", state_on:"ON", state_off:"OFF",
      availability_topic:$av, payload_available:"online", payload_not_available:"offline",
      icon:"mdi:animation-play", device:$dev}')"
  publish_config switch smartdash_rendering "$payload"
}

update_entity() {
  local payload
  payload="$(jq -cn --arg name "Kiosk Warden Update" --arg uniq "${KIOSK_ID}_update" \
    --arg stat "$BASE_TOPIC/update/state" --arg cmd "$BASE_TOPIC/update/install" \
    --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" \
    '{name:$name, unique_id:$uniq, state_topic:$stat, command_topic:$cmd, payload_install:"install",
      availability_topic:$av, payload_available:"online", payload_not_available:"offline",
      title:"Kiosk Warden", icon:"mdi:update", device:$dev}')"
  publish_config update update "$payload"
}

switch_entity() {
  local object="$1" name="$2" state_topic="$3" on_payload="$4" off_payload="$5" icon="$6"
  local payload
  payload="$(jq -cn --arg name "$name" --arg uniq "${KIOSK_ID}_${object}" --arg cmd "$BASE_TOPIC/command" \
    --arg stat "$BASE_TOPIC/$state_topic" --arg on "$on_payload" --arg off "$off_payload" --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" --arg icon "$icon" \
    '{name:$name, unique_id:$uniq, command_topic:$cmd, state_topic:$stat, payload_on:$on, payload_off:$off, state_on:"ON", state_off:"OFF", availability_topic:$av, payload_available:"online", payload_not_available:"offline", icon:$icon, device:$dev}')"
  publish_config switch "$object" "$payload"
}

select_entity() {
  local object="$1" name="$2" state_topic="$3" command_topic="$4" icon="$5"
  shift 5
  local options_json payload
  options_json="$(printf '%s\n' "$@" | jq -R . | jq -s .)"
  payload="$(jq -cn --arg name "$name" --arg uniq "${KIOSK_ID}_${object}" --arg cmd "$BASE_TOPIC/$command_topic" \
    --arg stat "$BASE_TOPIC/$state_topic" --arg av "$BASE_TOPIC/online/status" --argjson opts "$options_json" --argjson dev "$device_json" --arg icon "$icon" \
    '{name:$name, unique_id:$uniq, command_topic:$cmd, state_topic:$stat, options:$opts, availability_topic:$av, payload_available:"online", payload_not_available:"offline", icon:$icon, device:$dev}')"
  # page_zoom shares state/page_zoom with the profile_zoom number, and the topic carries "100" or "100%" depending on what
  # set the zoom last: the select adds the "%" its options carry, number_entity strips it (Claude AI, 2026-10-06; Home
  # Assistant logged ~6 "Invalid option" errors a minute).
  if [[ "$object" == "page_zoom" ]]; then payload="$(jq -c '. + {value_template:"{{ value if value.endswith(\"%\") else value ~ \"%\" }}"}' <<<"$payload")"; fi
  publish_config select "$object" "$payload"
}

number_entity() {
  local object="$1" name="$2" state_topic="$3" command_topic="$4" min="$5" max="$6" step="$7" unit="$8" icon="$9"
  local payload
  # States may carry a unit ("100%" on state/page_zoom, see select_entity); the number takes the bare value.
  payload="$(jq -cn --arg name "$name" --arg uniq "${KIOSK_ID}_${object}" --arg cmd "$BASE_TOPIC/$command_topic" \
    --arg stat "$BASE_TOPIC/$state_topic" --argjson min "$min" --argjson max "$max" --argjson step "$step" --arg unit "$unit" \
    --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" --arg icon "$icon" \
    '{name:$name, unique_id:$uniq, command_topic:$cmd, state_topic:$stat, value_template:"{{ value | replace(\"%\",\"\") | int }}", min:$min, max:$max, step:$step, mode:"slider", availability_topic:$av, payload_available:"online", payload_not_available:"offline", icon:$icon, device:$dev}
     + (if $unit != "" then {unit_of_measurement:$unit} else {} end)')"
  publish_config number "$object" "$payload"
}

text_entity() {
  local payload
  source "$HOME/kiosk/kiosk.conf"
  payload="$(jq -cn --arg name "Profile URL" --arg uniq "${KIOSK_ID}_url" --arg cmd "$BASE_TOPIC/set_profile_url" \
    --arg stat "$BASE_TOPIC/state/url" --arg av "$BASE_TOPIC/online/status" --argjson dev "$device_json" \
    '{name:$name, unique_id:$uniq, command_topic:$cmd, state_topic:$stat, mode:"text", min:8, max:255, availability_topic:$av, payload_available:"online", payload_not_available:"offline", icon:"mdi:web", device:$dev}')"
  publish_config text url "$payload"
}

sensor status "Status" "online/status" "" "mdi:lan-connectivity"
sensor host_name "Host Name" "stats/host_name" "" "mdi:monitor"
sensor last_active "Last Active" "diagnostic/last_active" "" "mdi:clock-outline" "" "" "diagnostic"
sensor memory_size "Memory Size" "stats/memory_size" "" "mdi:memory"
sensor memory_usage "Memory Usage" "stats/memory_usage" "%" "mdi:memory" "" "measurement"
sensor model "Model" "stats/model" "" "mdi:chip"
sensor network_address "Network Address" "stats/network_address" "" "mdi:ip-network"
sensor web_ui_url "Web UI" "stats/web_ui_url" "" "mdi:web"
sensor package_upgrades "Package Upgrades" "stats/package_upgrades" "" "mdi:package-up"
sensor processor_temperature "Processor Temperature" "stats/processor_temperature" "°C" "mdi:thermometer" "temperature" "measurement"
sensor processor_usage "Processor Usage" "stats/processor_usage" "%" "mdi:cpu-64-bit" "" "measurement"
sensor serial_number "Serial Number" "stats/serial_number" "" "mdi:identifier"
sensor uptime_minutes "Up Time" "stats/uptime_minutes" "min" "mdi:timer-outline"
sensor chrome_running "Chrome Running" "stats/chrome_running" "" "mdi:google-chrome"
sensor errors "Errors" "diagnostic/errors" "" "mdi:alert-circle" "" "" "diagnostic"
sensor heartbeat "Heartbeat" "diagnostic/heartbeat" "" "mdi:heart-pulse" "" "" "diagnostic"
sensor version "Version" "diagnostic/version" "" "mdi:tag" "" "" "diagnostic"
capabilities_entity

if jq -e '.sensors.illuminance == true' <<<"$capabilities" >/dev/null; then sensor illuminance "Illuminance" "stats/illuminance" "lx" "mdi:brightness-5" "illuminance" "measurement"; else publish_config sensor illuminance ""; fi
if jq -e '.sensors.battery == true' <<<"$capabilities" >/dev/null; then sensor battery "Battery" "stats/battery" "%" "mdi:battery" "battery" "measurement"; else publish_config sensor battery ""; fi

# Optional: relayed FROM Home Assistant (see mqtt-stats.sh's ha_power_reading).
# Only advertised once a connection is actually configured, so installs that
# never set it up don't get a permanently-empty entity.
if [[ -n "${HA_TOKEN:-}" && -n "${HA_POWER_ENTITY:-}" ]]; then
  sensor pc_power_w "PC Power" "stats/pc_power_w" "W" "mdi:flash" "power" "measurement"
else
  publish_config sensor pc_power_w ""
fi

sensor health_detail "Health Detail" "health/detail" "" "mdi:clipboard-pulse" "" "" "diagnostic"
sensor last_recovery "Last Recovery" "diagnostic/last_recovery" "" "mdi:restore" "" "" "diagnostic"
sensor last_backup "Last Backup" "diagnostic/last_backup" "" "mdi:backup-restore" "" "" "diagnostic"
sensor backup_path "Backup Path" "diagnostic/backup_path" "" "mdi:folder-zip" "" "" "diagnostic"

light_entity
binary_sensor_entity
reserve_entity
smartdash_connection_entity
smartdash_rendering_switch
update_entity
switch_entity keyboard "Keyboard" "state/keyboard" "keyboard_on" "keyboard_off" "mdi:keyboard"
select_entity window_mode "Kiosk" "state/window_mode" "command" "mdi:window-maximize" "Kiosk" "Fullscreen" "Windowed"
select_entity theme "Theme" "state/theme" "set_theme" "mdi:theme-light-dark" "Dark" "Light" "Auto"
text_entity
select_entity page_zoom "Page Zoom" "state/page_zoom" "set_zoom" "mdi:magnify-plus" "50%" "75%" "90%" "100%" "110%" "125%" "150%" "175%" "200%"
select_entity update_channel "Update Channel" "state/update_channel" "set_update_channel" "mdi:source-branch" "Stable" "Beta"
select_entity power_profile "Power Profile" "state/power_profile" "set_power_profile" "mdi:speedometer" "Strømbesparelse" "Balanceret" "Ydelse"
mapfile -t profile_names < <("$HOME/kiosk/profile-manager.py" list 2>/dev/null | jq -r '.profiles[].name')
if (( ${#profile_names[@]} > 1 )); then
  select_entity kiosk_profile "Kiosk Profile" "state/kiosk_profile" "set_profile" "mdi:view-carousel" "${profile_names[@]}"
else
  publish_config select kiosk_profile ""
fi
number_entity profile_zoom "Profile Zoom" "state/page_zoom" "set_profile_zoom" 50 200 1 "%" "mdi:magnify-plus"
if jq -e '.audio.output == true' <<<"$capabilities" >/dev/null; then number_entity volume "Volume" "state/volume" "set_volume" 0 100 1 "%" "mdi:volume-high"; else publish_config number volume ""; fi
if jq -e '.audio.microphone == true' <<<"$capabilities" >/dev/null; then number_entity microphone "Microphone" "state/microphone" "set_microphone" 0 100 1 "%" "mdi:microphone"; else publish_config number microphone ""; fi

button reboot "Reboot" "reboot" "mdi:restart-alert"
button refresh "Refresh" "refresh" "mdi:web-refresh"
button shutdown "Shutdown" "shutdown" "mdi:power"
button restart_chrome "Restart Chrome" "restart_chrome" "mdi:restart"
button restart_warden "Restart Kiosk Warden" "restart_warden" "mdi:shield-refresh"
button restart_codex_remote "Genstart Codex Remote" "restart" "mdi:remote-desktop" "$CODEX_REMOTE_TOPIC/command"
button hard_reload "Hard Reload" "hard_reload" "mdi:reload-alert"
button backup "Backup" "backup" "mdi:backup-restore"

# Remove retained discovery left by versions that exposed screenshot entities.
publish_config sensor screenshot ""
publish_config sensor screenshot_path ""
publish_config image screenshot_image ""
publish_config button screenshot_button ""

mqtt_pub "$BASE_TOPIC/online/status" "online" -r
source "$HOME/kiosk/kiosk.conf"
mqtt_pub "$BASE_TOPIC/state/url" "$KIOSK_URL" -r
mqtt_pub "$BASE_TOPIC/state/window_mode" "$(cat "$HOME/kiosk/window_mode" 2>/dev/null || echo Kiosk)" -r
mqtt_pub "$BASE_TOPIC/state/screen" "$(cat "$HOME/kiosk/screen_state" 2>/dev/null || echo ON)" -r
mqtt_pub "$BASE_TOPIC/state/keyboard" "$(cat "$HOME/kiosk/keyboard_state" 2>/dev/null || echo OFF)" -r
mqtt_pub "$BASE_TOPIC/state/theme" "$(cat "$HOME/kiosk/theme" 2>/dev/null || echo Dark)" -r
mqtt_pub "$BASE_TOPIC/state/page_zoom" "$(sed 's/%$//' < <(cat "$HOME/kiosk/page_zoom" 2>/dev/null || echo 100%))" -r
mqtt_pub "$BASE_TOPIC/state/volume" "$(cat "$HOME/kiosk/volume" 2>/dev/null || echo 100)" -r
mqtt_pub "$BASE_TOPIC/stats/web_ui_url" "${KIOSK_WEBUI_SCHEME:-http}://$(hostname -I | awk '{print $1}'):${KIOSK_WEBUI_PORT:-8080}" -r
mqtt_pub "$BASE_TOPIC/state/update_channel" "$(sed 's/.*/\u&/' "$HOME/kiosk/update_channel" 2>/dev/null || echo Stable)" -r
case "$(powerprofilesctl get 2>/dev/null || true)" in power-saver) mqtt_pub "$BASE_TOPIC/state/power_profile" "Strømbesparelse" -r ;; balanced) mqtt_pub "$BASE_TOPIC/state/power_profile" "Balanceret" -r ;; performance) mqtt_pub "$BASE_TOPIC/state/power_profile" "Ydelse" -r ;; esac
mqtt_pub "$BASE_TOPIC/diagnostic/version" "$(cat "$HOME/kiosk/version" 2>/dev/null || echo 1.5.0)" -r
mqtt_pub "$BASE_TOPIC/state/kiosk_profile" "$("$HOME/kiosk/profile-manager.py" status 2>/dev/null || echo Default)" -r

mqtt_pub "$BASE_TOPIC/health/status" "$(cat "$HOME/kiosk/health_state" 2>/dev/null || echo ON)" -r
mqtt_pub "$BASE_TOPIC/health/detail" "$(cat "$HOME/kiosk/health_detail" 2>/dev/null || echo Pending)" -r

"$HOME/kiosk/system-updates.sh" publish >/dev/null 2>&1 || true
"$HOME/kiosk/claude-code-update.sh" publish >/dev/null 2>&1 || true
"$HOME/kiosk/codex-update.sh" publish >/dev/null 2>&1 || true

channel="$(cat "$HOME/kiosk/update_channel" 2>/dev/null || echo stable)"
update_state="$("$HOME/kiosk/self-update.sh" check "$channel" 2>/dev/null || true)"
[[ -n "$update_state" ]] && mqtt_pub "$BASE_TOPIC/update/state" "$(jq -c '{installed_version,latest_version,title,release_url,release_summary,in_progress} | with_entries(select(.value != null))' <<<"$update_state")" -r
