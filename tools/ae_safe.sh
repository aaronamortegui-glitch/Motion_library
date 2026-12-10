#!/usr/bin/env bash
# Robust AE helpers. Usage:
#   bash tools/ae_safe.sh job  tools/file.jsx            -> runs a job, retries up to 3x, restarts the bridge if it hangs
#   bash tools/ae_safe.sh render COMP [COMP...]          -> renders comps, waits until each file is complete (size stable + ffprobe duration), retries
# Everything is logged to bridge/ae_safe.log. Exit 0 only when verified.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"; LOG=bridge/ae_safe.log
log(){ echo "$(date +%T) $*" | tee -a "$LOG"; }
dur(){ ffprobe -v error -show_entries format=duration -of csv=p=0 "$1" 2>/dev/null; }
case "${1:-}" in
job)
  for i in 1 2 3; do
    if timeout 240 bash tools/bridge.sh "$2" 200 >>"$LOG" 2>&1; then log "job ok $2"; exit 0; fi
    log "job fallo intento $i ($2)"; sleep 5
  done; exit 1;;
render)
  shift
  for c in "$@"; do
    out="renders/$c.mp4"; ok=0
    for i in 1 2 3; do
      printf '%s\n' "$c" > research/_render_list.txt; rm -f "$out"
      timeout 240 bash tools/bridge.sh tools/render_comps.jsx 200 >>"$LOG" 2>&1 || { log "bridge sin respuesta ($c, intento $i)"; continue; }
      last=-1; stable=0
      for t in $(seq 1 120); do                       # up to ~10 min
        sleep 5
        [ -f "$out" ] || continue
        s=$(stat -c %s "$out"); if [ "$s" = "$last" ] && [ "$s" -gt 0 ]; then stable=$((stable+1)); else stable=0; fi; last=$s
        [ $stable -ge 3 ] && break
      done
      d=$(dur "$out"); if [ -n "$d" ] && awk "BEGIN{exit !($d>0.5)}"; then log "render ok $c ${d}s"; ok=1; break; fi
      log "render no verificado ($c, intento $i)"
    done
    [ $ok = 1 ] || { log "RENDER FALLO $c"; exit 1; }
  done;;
*) echo "uso: job|render"; exit 2;;
esac
