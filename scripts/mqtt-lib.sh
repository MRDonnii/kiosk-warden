#!/usr/bin/env bash
source "$HOME/kiosk/kiosk.conf"

mqtt_args() {
  local args=(-h "$MQTT_HOST" -p "$MQTT_PORT")
  if [[ -n "${MQTT_USER:-}" ]]; then
    args+=(-u "$MQTT_USER")
  fi
  if [[ -n "${MQTT_PASS:-}" ]]; then
    args+=(-P "$MQTT_PASS")
  fi
  printf '%q ' "${args[@]}"
}

# One long-lived MQTT connection per service instead of one mosquitto_pub (and one
# broker connection) per message. Long-running services call mqtt_persistent_start
# once; mqtt_pub then hands each message to mqtt-publisher.py through a pipe.
# One-shot scripts, and any message the helper cannot take, still use mosquitto_pub.
# Claude AI, 2026-12-02.
MQTT_PUB_FD=""
MQTT_PUB_PID=""
MQTT_PUB_SIG=""

mqtt_persistent_start() {
  local tag="${1:-pub}" helper="$HOME/kiosk/mqtt-publisher.py"
  [[ -f "$helper" ]] || return 0
  command -v python3 >/dev/null 2>&1 || return 0
  exec {MQTT_PUB_FD}> >(MQTT_HOST="$MQTT_HOST" MQTT_PORT="$MQTT_PORT" MQTT_USER="${MQTT_USER:-}" MQTT_PASS="${MQTT_PASS:-}" MQTT_CLIENT_TAG="$tag" MQTT_WILL_TOPIC="${MQTT_WILL_TOPIC:-}" exec python3 "$helper")
  MQTT_PUB_PID=$!
  MQTT_PUB_SIG="$MQTT_HOST|$MQTT_PORT|${MQTT_USER:-}|${MQTT_PASS:-}"
}

mqtt_pub_persistent() {
  local topic="$1" payload="$2" retain=0 line
  shift 2
  [[ -n "$MQTT_PUB_FD" && -n "$MQTT_PUB_PID" ]] || return 1
  # Broker settings changed since the helper started: use mosquitto_pub with the new ones.
  [[ "$MQTT_PUB_SIG" == "$MQTT_HOST|$MQTT_PORT|${MQTT_USER:-}|${MQTT_PASS:-}" ]] || return 1
  case "$*" in
    "") ;;
    "-r") retain=1 ;;
    *) return 1 ;;
  esac
  payload="${payload//\\/\\\\}"
  payload="${payload//$'\n'/\\n}"
  payload="${payload//$'\r'/\\r}"
  payload="${payload//$'\t'/\\t}"
  line="$topic"$'\t'"$retain"$'\t'"$payload"
  # Keep each record far below PIPE_BUF so writes from parallel loops never interleave.
  (( ${#line} <= 1800 )) || return 1
  kill -0 "$MQTT_PUB_PID" 2>/dev/null || return 1
  printf '%s\n' "$line" >&"$MQTT_PUB_FD" 2>/dev/null
}

mqtt_pub() {
  mqtt_pub_persistent "$@" && return 0
  local topic="$1"
  local payload="$2"
  shift 2
  local args=(-h "$MQTT_HOST" -p "$MQTT_PORT" -t "$topic" -m "$payload" "$@")
  [[ -n "${MQTT_USER:-}" ]] && args+=(-u "$MQTT_USER")
  [[ -n "${MQTT_PASS:-}" ]] && args+=(-P "$MQTT_PASS")
  mosquitto_pub "${args[@]}"
}

mqtt_sub() {
  local topic="$1"
  local args=(-h "$MQTT_HOST" -p "$MQTT_PORT" -t "$topic")
  [[ -n "${MQTT_USER:-}" ]] && args+=(-u "$MQTT_USER")
  [[ -n "${MQTT_PASS:-}" ]] && args+=(-P "$MQTT_PASS")
  mosquitto_sub "${args[@]}"
}
