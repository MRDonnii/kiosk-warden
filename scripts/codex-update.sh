#!/usr/bin/env bash
# Codex CLI on the kiosk as a Home Assistant update entity (update.<kiosk>_codex_cli) with an Install button.
# Only when Codex is installed (~/.local/bin/codex); otherwise the entity is removed again.
#
#   check    JSON: installed and latest version (npm dist-tag "latest" of @openai/codex)
#   publish  MQTT discovery + state (mqtt-stats.sh runs it hourly)
#   install  "codex update" as the kiosk user, with progress; no root needed
#
# Always the newest (user 2026-12-04): keep-latest (hourly via systemd user timer codex-keep-latest.timer) installs a newer release, restarts
# the app-server/remote control onto it and keeps only the current release. A release a running process still
# uses is removed on a later run once that process has ended (its helpers are started from that folder later).
set -uo pipefail

KIOSK_DIR="${KIOSK_DIR:-$HOME/kiosk}"
CODEX_BIN="${CODEX_BIN:-$HOME/.local/bin/codex}"
CODEX_STANDALONE="${CODEX_STANDALONE:-$HOME/.codex/packages/standalone}"
DIST_TAGS_URL="https://registry.npmjs.org/-/package/@openai/codex/dist-tags"
RUN_DIR="${KIOSK_WARDEN_RUN_DIR:-${XDG_RUNTIME_DIR:-/tmp}/kiosk-warden}"
LOCK="$RUN_DIR/codex-update.lock"
LAST_RUN="$KIOSK_DIR/codex-update.last"
RELEASE_URL="https://github.com/openai/codex/releases"

installed_version() { "$CODEX_BIN" --version 2>/dev/null | awk 'NR == 1 { print $NF }'; }

dist_tags() {
  if [[ -n "${CODEX_DIST_TAGS_FILE:-}" ]]; then cat "$CODEX_DIST_TAGS_FILE"; return; fi
  curl -fsS --max-time 20 "$DIST_TAGS_URL"
}

check() {
  local inst latest
  inst="$(installed_version)"
  latest="$(dist_tags 2>/dev/null | jq -r '.latest // empty' 2>/dev/null)"
  jq -cn --arg inst "$inst" --arg latest "${latest:-$inst}" --argjson known "$([[ -n "$latest" ]] && echo true || echo false)" \
    --slurpfile last <(cat "$LAST_RUN" 2>/dev/null || echo null) \
    '{installed:$inst, latest:$latest, latest_known:$known, last_run:($last[0] // null)}'
}

running() { [[ -f "$LOCK" ]] && kill -0 "$(cat "$LOCK" 2>/dev/null)" 2>/dev/null; }

publish_state() { # state-json
  mqtt_pub "$BASE_TOPIC/codex_cli/state" "$1" -r || true
}

publish() {
  # shellcheck source=/dev/null
  source "$KIOSK_DIR/mqtt-lib.sh"
  if [[ ! -x "$CODEX_BIN" ]]; then
    mqtt_pub "homeassistant/update/${KIOSK_ID}/codex_cli/config" "" -r || true
    return 0
  fi
  local dev payload state text
  dev="$(jq -cn --arg id "$KIOSK_ID" '{identifiers:[$id]}')"
  payload="$(jq -cn --arg uniq "${KIOSK_ID}_codex_cli" --arg stat "$BASE_TOPIC/codex_cli/state" --arg cmd "$BASE_TOPIC/codex_cli/install" \
    --arg av "$BASE_TOPIC/online/status" --argjson dev "$dev" \
    '{name:"Codex CLI", unique_id:$uniq, state_topic:$stat, command_topic:$cmd, payload_install:"install",
      availability_topic:$av, payload_available:"online", payload_not_available:"offline", icon:"mdi:console-line", device:$dev}')"
  mqtt_pub "homeassistant/update/${KIOSK_ID}/codex_cli/config" "$payload" -r || true
  if running; then
    publish_state "$(jq -cn --arg v "$(installed_version)" '{installed_version:$v, in_progress:true, title:"Codex CLI"}')"
    return 0
  fi
  state="$(check)"
  text="$(jq -r 'if .last_run.state == "failed" then "Sidste opdatering fejlede: " + .last_run.message + ". " else "" end
    + "Kørende Codex-sessioner beholder deres version, til de startes igen."' <<<"$state")"
  publish_state "$(jq -c --arg text "${text:0:255}" --arg url "$RELEASE_URL" \
    '{installed_version:.installed, latest_version:.latest, title:"Codex CLI", release_url:$url, release_summary:$text, in_progress:false}' <<<"$state")"
}

# True when a running process executes a binary from this release folder.
release_in_use() {
  local rel_dir="$1" exe
  for exe in /proc/[0-9]*/exe; do
    [[ "$(readlink "$exe" 2>/dev/null)" == "$rel_dir"/* ]] && return 0
  done
  return 1
}

# Move the managed app-server (remote control) onto the installed version when it still runs an older one.
restart_daemon_if_old() {
  local v app cur
  v="$(timeout 30 "$CODEX_BIN" app-server daemon version 2>/dev/null)" || return 0
  app="$(jq -r '.appServerVersion // empty' <<<"$v" 2>/dev/null)"
  cur="$(jq -r '.managedCodexVersion // empty' <<<"$v" 2>/dev/null)"
  [[ -n "$app" && -n "$cur" && "$app" != "$cur" ]] || return 0
  (cd "$HOME/Codex" 2>/dev/null; timeout 120 "$CODEX_BIN" app-server daemon restart </dev/null >/dev/null 2>&1) || true
}

# Always run the newest: install a newer release, move the app-server onto it and remove all older releases.
keep_latest() {
  running && return 0
  local state
  state="$(check)"
  if [[ "$(jq -r '.latest_known' <<<"$state")" == true && "$(jq -r '.latest != .installed' <<<"$state")" == true ]]; then
    install_update
    return
  fi
  restart_daemon_if_old
  prune_releases
}

# Keep only the release "current" points at; an older one still used by a running process (e.g. an open Codex
# window) is removed on a later run, once that process has ended.
prune_releases() {
  local dir="$CODEX_STANDALONE/releases" cur rel
  [[ -d "$dir" && -L "$CODEX_STANDALONE/current" ]] || return 0
  cur="$(basename "$(readlink -f "$CODEX_STANDALONE/current")")"
  [[ -n "$cur" && -d "$dir/$cur" ]] || return 0
  while IFS= read -r rel; do
    [[ -z "$rel" || "$rel" == "$cur" ]] && continue
    # A running Codex (app-server/remote control) starts helpers such as codex-code-mode-host from its own
    # release folder later on, so a release still in use by any process is kept until that process ends.
    release_in_use "$dir/$rel" && continue
    rm -rf -- "${dir:?}/$rel"
  done < <(find "$dir" -mindepth 1 -maxdepth 1 -type d -printf '%f\n')
}

install_update() {
  # shellcheck source=/dev/null
  source "$KIOSK_DIR/mqtt-lib.sh"
  [[ -x "$CODEX_BIN" ]] || { echo "Codex er ikke installeret ($CODEX_BIN)" >&2; return 1; }
  mkdir -p "$RUN_DIR"
  running && return 0
  echo $$ >"$LOCK"
  trap 'rm -f "$LOCK"' EXIT
  publish
  local out rc before after
  before="$(installed_version)"
  out="$(timeout 900 "$CODEX_BIN" update </dev/null 2>&1)"; rc=$?
  after="$(installed_version)"
  if (( rc == 0 )) && [[ -n "$after" ]]; then
    restart_daemon_if_old
    prune_releases
    jq -cn --arg from "$before" --arg to "$after" '{state:"done", from:$from, to:$to, at:(now | floor)}' >"$LAST_RUN"
  else
    (( rc == 0 )) && rc=1
    jq -cn --arg msg "$(tail -n 3 <<<"$out" | tr '\n' ' ' | cut -c1-160)" '{state:"failed", message:$msg, at:(now | floor)}' >"$LAST_RUN"
  fi
  rm -f "$LOCK"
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
