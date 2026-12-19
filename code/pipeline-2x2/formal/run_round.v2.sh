#!/bin/bash
# usage: run_round.v2.sh <config> <plan> <out dir> <disk floor GiB> <max wait s> <dispatch limit s>
# dispatch limit: max(2 x estimated time for the plan, 43200).
# Restart after an interrupted dispatch: run the same command with the same config and plan and a new out dir.
# dispatch_v4 reloads <work>/dispatch-<plan stem>/STATE.json, skips done runs, waits for a still-alive run_one_v4
# from the old dispatch, takes over its stale marker, and goes on with the queue. A run cut off by the limit
# counts as an infrastructure failure under the lock document: void it and rerun it.
set -uo pipefail
export PATH=/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bin:/bin
P="$(cd "$(dirname "$0")/.." && pwd)"
CFG="$1"; PLAN="$2"; O="$3"; LINE="$4"; MAX="$5"; LIMIT="$6"
[ "$LIMIT" -ge 43200 ] || { echo "dispatch limit $LIMIT under 43200" >&2; exit 2; }
T=/opt/homebrew/bin/timeout
mkdir -p "$O"
RUNS=$(/opt/homebrew/bin/python3 -I -B -c 'import sys;sys.path.insert(0,sys.argv[1]+"/lib");import gcfg;print(gcfg.load(sys.argv[2])["paths"]["runsRoot"])' "$P" "$CFG")
free_gib() { df -k "$RUNS" | awk 'NR==2{print int($4/1048576)}'; }
note() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" >> "$O/ROUND.log"; }
t0=$(date +%s)
while :; do
  n=$(docker ps --format '{{.Image}}' | grep -c -E 'hivemq|testcontainers/ryuk')
  f=$(pgrep -f 'scan/run.mjs' | wc -l | tr -d ' ')
  others=$(docker ps --format '{{.Names}}' | grep -v -c -E '^(g2x2-|c7-codex-)')
  if [ "$n" -eq 0 ] && [ "$f" -eq 0 ] && [ "$others" -eq 0 ]; then note "no foreign job"; break; fi
  if [ $(( $(date +%s) - t0 )) -ge "$MAX" ]; then note "foreign job still running after ${MAX}s (scan=$f hivemq/ryuk=$n otherContainers=$others)"; touch "$O/WAIT_TIMEOUT"; exit 5; fi
  sleep 20
done
[ "$(free_gib)" -ge "$LINE" ] || { note "disk $(free_gib) GiB under $LINE"; exit 3; }
note "start freeGiB=$(free_gib) dispatchLimit=${LIMIT}s"
docker stats --format '{{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}' > "$O/docker-stats.raw" 2>&1 &
STATS=$!
( while sleep 1; do
    printf '%s\t%s\n' "$(date -u +%FT%TZ)" "$(df -k "$RUNS" | awk 'NR==2{print $4}')" >> "$O/disk.tsv"
    if [ "$(free_gib)" -lt "$LINE" ]; then
      note "disk under $LINE GiB, writing STOP"
      for d in "$RUNS"/*; do [ -d "$d/control" ] && [ ! -e "$d/RESULT.json" ] && touch "$d/control/STOP"; done
      exit 0
    fi
  done ) &
WATCH=$!
trap 'kill $WATCH $STATS 2>/dev/null' EXIT
$T "$LIMIT" /opt/homebrew/bin/python3 -I -B "$P/dispatch_v4.py" "$CFG" "$PLAN" --sleep 15 > "$O/dispatch.log" 2>&1
note "dispatch exit $? freeGiB=$(free_gib)"
