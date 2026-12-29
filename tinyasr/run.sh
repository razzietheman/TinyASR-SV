#!/usr/bin/env bash
set -euo pipefail

# Home Assistant add-on entrypoint for TinyASR SV STT (Wyoming protocol).
# Environment variables below are overridable so tests can run outside Docker.
OPTIONS_FILE="${OPTIONS_FILE:-/data/options.json}"
PHRASES_FILE="${PHRASES_FILE:-/data/phrases.txt}"
MODEL_FILE="${MODEL_FILE:-/models/model.tzf}"
VAD_FILE="${VAD_FILE:-/models/silero_vad.onnx}"
BINARY="${TINYASR_BIN:-/usr/bin/wyoming-tinyasr}"
CONTAINER_PORT=10300

log() {
  echo "[tinyasr-sv] $*"
}

opt() {
  local key="$1" default="$2"
  if [ -f "$OPTIONS_FILE" ]; then
    jq -r --arg k "$key" --arg d "$default" \
      'if has($k) and .[$k] != null then (.[$k] | tostring) else $d end' \
      "$OPTIONS_FILE" 2>/dev/null || printf '%s\n' "$default"
  else
    printf '%s\n' "$default"
  fi
}

LANGUAGE="$(opt language sv)"
THREADS="$(opt threads 4)"
BEAM="$(opt beam 4)"
PHRASES_SCORE="$(opt phrases_score 2.0)"
DEBUG="$(opt debug false)"

mkdir -p "$(dirname "$PHRASES_FILE")"
if [ -f "$OPTIONS_FILE" ]; then
  jq -r '(.phrases // []) | .[] | select(type == "string")' "$OPTIONS_FILE" > "$PHRASES_FILE"
else
  : > "$PHRASES_FILE"
fi

# Number of non-empty, non-comment phrases (informational).
PHRASE_COUNT="$(grep -cv -e '^[[:space:]]*$' -e '^[[:space:]]*#' "$PHRASES_FILE" || true)"

log "Startar TinyASR SV STT"
log "Språk (fallback): $LANGUAGE | Trådar: $THREADS | Beam: $BEAM | Frasstyrka: $PHRASES_SCORE | Fraser: $PHRASE_COUNT | Debug: $DEBUG"
log "Lyssnar på Wyoming tcp://0.0.0.0:$CONTAINER_PORT (modell: nl-sv-no-da-is-af)"

# Register the Wyoming service with Home Assistant via Supervisor discovery push.
# uri uses the add-on's internal DNS name (registered in Supervisor CoreDNS) and internal
# port, so the URI stays stable even if container IP changes or the user remaps the host port.
register_discovery() {
  local token="${SUPERVISOR_TOKEN:-${HASSIO_TOKEN:-}}"
  local base="${SUPERVISOR_URL:-http://supervisor}"
  local info hostname host_port uri payload resp

  if [ -z "$token" ]; then
    log "Ingen Supervisor-token hittades – hoppar över automatisk upptäckt."
    log "Lägg till manuellt: Inställningar -> Enheter och tjänster -> Wyoming Protocol, host = HA:s IP, port = värdport (standard 10300)."
    return 0
  fi

  for attempt in $(seq 1 40); do
    info="$(curl -fsS -m 10 -H "Authorization: Bearer $token" "$base/addons/self/info" 2>/dev/null || true)"
    hostname="$(jq -r '.data.hostname // empty' <<<"$info" 2>/dev/null || true)"
    host_port="$(jq -r '.data.network["10300/tcp"] // empty' <<<"$info" 2>/dev/null || true)"

    if [ -z "$hostname" ]; then
      hostname="$(hostname -s 2>/dev/null || cat /proc/sys/kernel/hostname 2>/dev/null || true)"
    fi

    if [ -n "$hostname" ]; then
      uri="tcp://${hostname}:${CONTAINER_PORT}"
      payload="$(jq -n --arg uri "$uri" '{service: "wyoming", config: {uri: $uri}}')"

      if resp="$(curl -fsS -m 10 -X POST \
          -H "Authorization: Bearer $token" \
          -H "Content-Type: application/json" \
          --data-binary "$payload" \
          "$base/discovery" 2>&1)"; then
        if jq -e '.result == "error"' >/dev/null 2>&1 <<<"$resp"; then
          log "Supervisor nekade discovery (försök $attempt): $resp"
        else
          log "Registrerad för automatisk upptäckt i Home Assistant (uri: $uri)."
          if [ -n "$host_port" ] && [ "$host_port" != "null" ]; then
            log "Manuell anslutning (om du hellre lägger till tjänsten själv): host = HA-serverns IP (eller homeassistant.local), port = $host_port"
          else
            log "Portmappning avstängd – nås från Home Assistant via $uri"
          fi
          log "Godkänn TinyASR SV under Inställningar -> Enheter och tjänster -> Upptäckt (eller klicka Konfigurera)."
          return 0
        fi
      else
        log "Kunde ännu inte nå Supervisor discovery-API (försök $attempt/40): $resp"
      fi
    else
      log "Väntar på containerns hostname från Supervisor (försök $attempt/40)..."
    fi

    sleep 5
  done

  log "VARNING: Automatisk upptäckt lyckades inte. Lägg till Wyoming Protocol manuellt med HA:s IP och port ${host_port:-$CONTAINER_PORT}."
  return 0
}

register_discovery &
DISCOVERY_PID=$!

ARGS=(
  --model "$MODEL_FILE"
  --vad "$VAD_FILE"
  --listen "0.0.0.0:${CONTAINER_PORT}"
  --language "$LANGUAGE"
  --threads "$THREADS"
  --beam "$BEAM"
  --phrases "$PHRASES_FILE"
  --phrases-score "$PHRASES_SCORE"
)
if [ "$DEBUG" = "true" ]; then
  ARGS+=(--debug)
fi

"$BINARY" "${ARGS[@]}" &
SERVER_PID=$!

STOPPING=0
shutdown() {
  STOPPING=1
  log "Stänger ner TinyASR SV..."
  kill -TERM "$SERVER_PID" 2>/dev/null || true
  kill -TERM "$DISCOVERY_PID" 2>/dev/null || true
}
trap shutdown TERM INT

set +e
wait "$SERVER_PID"
RC=$?
set -e

# Clean up background discovery loop if the server exits early.
kill -TERM "$DISCOVERY_PID" 2>/dev/null || true
wait "$DISCOVERY_PID" 2>/dev/null || true

if [ "$STOPPING" = "1" ]; then
  # Allow the child to finish its graceful exit before reporting a clean stop to Docker/Supervisor.
  for _ in $(seq 1 50); do
    kill -0 "$SERVER_PID" 2>/dev/null || break
    sleep 0.1
  done
  wait "$SERVER_PID" 2>/dev/null || true
  exit 0
fi

exit "$RC"
