#!/usr/bin/env bash
# Claude Code CLI on the kiosk as a Home Assistant update entity (update.<kiosk>_claude_code) with an Install button.
# Only when Claude Code's native install is there (~/.local/bin/claude); otherwise the entity is removed again.
#
#   check    JSON: installed and latest version (npm dist-tag of the channel in ~/.claude/settings.json, default latest)
#   publish  MQTT discovery + state (mqtt-stats.sh runs it hourly)
#   install  "claude update" as the kiosk user, with progress; no root needed
#   keep-latest  (hourly via claude-code-keep-latest.timer) install a newer release, remove old versions (only the
#            current one and versions a running process executes from are kept) and, 03:00-05:00 local time only,
#            restart claude-rc@* services whose process tree still runs an older version
#
# Running Claude sessions keep the version they started with until they are started again.
set -uo pipefail

KIOSK_DIR="${KIOSK_DIR:-$HOME/kiosk}"
CLAUDE_BIN="${CLAUDE_BIN:-$HOME/.local/bin/claude}"
DIST_TAGS_URL="https://registry.npmjs.org/-/package/@anthropic-ai/claude-code/dist-tags"
RUN_DIR="${KIOSK_WARDEN_RUN_DIR:-${XDG_RUNTIME_DIR:-/tmp}/kiosk-warden}"
LOCK="$RUN_DIR/claude-code-update.lock"
LAST_RUN="$KIOSK_DIR/claude-code-update.last"
VERSIONS_DIR="${CLAUDE_VERSIONS_DIR:-$HOME/.local/share/claude/versions}"
SYSTEMCTL="${CLAUDE_SYSTEMCTL:-systemctl}"
RELEASE_URL="https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md"

installed_version() { "$CLAUDE_BIN" --version 2>/dev/null | awk 'NR == 1 { print $1 }'; }

channel() {
  local ch
  ch="$(jq -r '.autoUpdatesChannel // empty' "$HOME/.claude/settings.json" 2>/dev/null)"
  [[ "$ch" == stable ]] && echo stable || echo latest
}

dist_tags() {
  if [[ -n "${CLAUDE_DIST_TAGS_FILE:-}" ]]; then cat "$CLAUDE_DIST_TAGS_FILE"; return; fi
  curl -fsS --max-time 20 "$DIST_TAGS_URL"
}

check() {
  local inst ch latest
  inst="$(installed_version)"
  ch="$(channel)"
  latest="$(dist_tags 2>/dev/null | jq -r --arg ch "$ch" '.[$ch] // empty' 2>/dev/null)"
  jq -cn --arg inst "$inst" --arg latest "${latest:-$inst}" --arg ch "$ch" --argjson known "$([[ -n "$latest" ]] && echo true || echo false)" \
    --slurpfile last <(cat "$LAST_RUN" 2>/dev/null || echo null) \
    '{installed:$inst, latest:$latest, channel:$ch, latest_known:$known, last_run:($last[0] // null)}'
}

running() { [[ -f "$LOCK" ]] && kill -0 "$(cat "$LOCK" 2>/dev/null)" 2>/dev/null; }

publish_state() { # state-json
  mqtt_pub "$BASE_TOPIC/claude_code/state" "$1" -r || true
}

publish() {
  # shellcheck source=/dev/null
  source "$KIOSK_DIR/mqtt-lib.sh"
  if [[ ! -x "$CLAUDE_BIN" ]]; then
    mqtt_pub "homeassistant/update/${KIOSK_ID}/claude_code/config" "" -r || true
    return 0
  fi
  local dev payload state text
  dev="$(jq -cn --arg id "$KIOSK_ID" '{identifiers:[$id]}')"
  payload="$(jq -cn --arg uniq "${KIOSK_ID}_claude_code" --arg stat "$BASE_TOPIC/claude_code/state" --arg cmd "$BASE_TOPIC/claude_code/install" \
    --arg av "$BASE_TOPIC/online/status" --argjson dev "$dev" \
    '{name:"Claude Code", unique_id:$uniq, state_topic:$stat, command_topic:$cmd, payload_install:"install",
      availability_topic:$av, payload_available:"online", payload_not_available:"offline", icon:"mdi:console", device:$dev}')"
  mqtt_pub "homeassistant/update/${KIOSK_ID}/claude_code/config" "$payload" -r || true
  if running; then
    publish_state "$(jq -cn --arg v "$(installed_version)" '{installed_version:$v, in_progress:true, title:"Claude Code"}')"
    return 0
  fi
  state="$(check)"
  text="$(jq -r 'if .last_run.state == "failed" then "Sidste opdatering fejlede: " + .last_run.message + ". " else "" end
    + "Kanal: " + .channel + ". Kørende Claude-sessioner beholder deres version, til de startes igen."' <<<"$state")"
  publish_state "$(jq -c --arg text "${text:0:255}" --arg url "$RELEASE_URL" \
    '{installed_version:.installed, latest_version:.latest, title:"Claude Code", release_url:$url, release_summary:$text, in_progress:false}' <<<"$state")"
}

# True when a running process executes this version file.
version_in_use() {
  local f="$1" exe
  for exe in /proc/[0-9]*/exe; do
    [[ "$(readlink "$exe" 2>/dev/null)" == "$f" ]] && return 0
  done
  return 1
}

# Keep only the version the launcher points at and versions still used by a running process.
prune_versions() {
  local cur f
  [[ -d "$VERSIONS_DIR" ]] || return 0
  cur="$(readlink -f "$CLAUDE_BIN" 2>/dev/null)"
  [[ -n "$cur" && "$(dirname "$cur")" == "$(readlink -f "$VERSIONS_DIR")" && -e "$cur" ]] || return 0
  while IFS= read -r f; do
    [[ "$f" == "$cur" ]] && continue
    version_in_use "$f" && continue
    rm -rf -- "$f"
  done < <(find "$(readlink -f "$VERSIONS_DIR")" -mindepth 1 -maxdepth 1)
}

night_window() {
  local h="${CLAUDE_HOUR:-$(date +%H)}"
  h=$((10#$h))
  (( h >= 3 && h < 5 ))
}

# Restart claude-rc@* services (Remote Control servers carrying sessions) that run an older version - night only.
restart_old_rc_services() {
  night_window || return 0
  local cur unit cg procs pid exe
  cur="$(readlink -f "$CLAUDE_BIN" 2>/dev/null)"
  [[ -n "$cur" ]] || return 0
  while read -r unit _; do
    [[ "$unit" == claude-rc@*.service ]] || continue
    cg="$("$SYSTEMCTL" --user show -p ControlGroup --value "$unit" 2>/dev/null)"
    procs="${CLAUDE_CGROUP_ROOT:-/sys/fs/cgroup}$cg/cgroup.procs"
    [[ -r "$procs" ]] || continue
    while read -r pid; do
      exe="$(readlink "/proc/$pid/exe" 2>/dev/null)"
      if [[ "$exe" == "$(readlink -f "$VERSIONS_DIR")"/* && "$exe" != "$cur" ]]; then
        "$SYSTEMCTL" --user restart "$unit" || true
        break
      fi
    done <"$procs"
  done < <("$SYSTEMCTL" --user list-units 'claude-rc@*' --plain --no-legend 2>/dev/null)
}

keep_latest() {
  running && return 0
  local state
  state="$(check)"
  if [[ "$(jq -r '.latest_known' <<<"$state")" == true && "$(jq -r '.latest != .installed' <<<"$state")" == true ]]; then
    install_update || return $?
  fi
  prune_versions
  restart_old_rc_services
}

install_update() {
  # shellcheck source=/dev/null
  source "$KIOSK_DIR/mqtt-lib.sh"
  [[ -x "$CLAUDE_BIN" ]] || { echo "Claude Code er ikke installeret ($CLAUDE_BIN)" >&2; return 1; }
  mkdir -p "$RUN_DIR"
  running && return 0
  echo $$ >"$LOCK"
  trap 'rm -f "$LOCK"' EXIT
  publish
  local out rc before after
  before="$(installed_version)"
  out="$(timeout 900 "$CLAUDE_BIN" update 2>&1)"; rc=$?
  after="$(installed_version)"
  if (( rc == 0 )); then
    jq -cn --arg from "$before" --arg to "$after" '{state:"done", from:$from, to:$to, at:(now | floor)}' >"$LAST_RUN"
  else
    jq -cn --arg msg "$(tail -n 3 <<<"$out" | tr '\n' ' ' | cut -c1-160)" '{state:"failed", message:$msg, at:(now | floor)}' >"$LAST_RUN"
  fi
  rm -f "$LOCK"
  (( rc == 0 )) && prune_versions
  publish
  return "$rc"
}

case "${1:-}" in
  check) check ;;
  publish) publish ;;
  install) install_update ;;
  keep-latest) keep_latest ;;
  *) echo "Brug: $0 check|publish|install|keep-latest" >&2; exit 2 ;;
esac
