#!/bin/bash
# usage: stage_b.sh <config> <disk floor GiB> <out dir> [steps...]; steps default: image states dry dispatch plan gate
set -uo pipefail
P="$(cd "$(dirname "$0")/.." && pwd)"
CFG="$1"; LINE="$2"; OUT="$3"; shift 3
STEPS="${*:-image states dry dispatch plan gate}"
export PATH=/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bin:/bin
PY="/opt/homebrew/bin/python3 -I -B"
T=/opt/homebrew/bin/timeout
mkdir -p "$OUT"
WORK=$($PY -c 'import sys;sys.path.insert(0,sys.argv[1]+"/lib");import gcfg;print(gcfg.load(sys.argv[2])["paths"]["work"])' "$P" "$CFG")
REPO=$($PY -c 'import sys;sys.path.insert(0,sys.argv[1]+"/lib");import gcfg;print(gcfg.load(sys.argv[2])["repo"])' "$P" "$CFG")
RUNS=$($PY -c 'import sys;sys.path.insert(0,sys.argv[1]+"/lib");import gcfg;print(gcfg.load(sys.argv[2])["paths"]["runsRoot"])' "$P" "$CFG")
TAG=$(basename "$CFG" .json)
mkdir -p "$WORK"
log() { printf '{"at":"%s","step":"%s","event":"%s","exit":%s,"freeGiB":%s}\n' "$(date -u +%FT%TZ)" "$1" "$2" "${3:-null}" "$(df -k "$WORK" | awk 'NR==2{printf "%.1f",$4/1048576}')" >> "$OUT/STEPS.jsonl"; }
free_gib() { df -k "$WORK" | awk 'NR==2{print int($4/1048576)}'; }

( while sleep 30; do
        if [ -e "$OUT/DISK_STOP" ] || [ "$(free_gib)" -lt "$LINE" ]; then
      echo "$(date -u +%FT%TZ) disk under $LINE GiB, stopping" >> "$OUT/DISK_STOP"
      mkdir -p "$WORK/dispatch-PLAN-dry-$TAG" && touch "$WORK/dispatch-PLAN-dry-$TAG/STOP"
      for d in "$RUNS"/*; do [ -d "$d/control" ] && [ ! -e "$d/RESULT.json" ] && touch "$d/control/STOP"; done
      for c in $(docker ps -q --filter name=g2x2-) $(docker ps -q --filter label=archmap.g2x2.run); do $T 60 docker stop "$c" >/dev/null; done
      exit 0
    fi
  done ) &
WATCH=$!
docker stats --format '{{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}' > "$OUT/docker-stats.raw" 2>&1 &
STATS=$!
trap 'kill $WATCH $STATS 2>/dev/null' EXIT

run() {
  local name=$1 to=$2; shift 2
  if [ -e "$OUT/DISK_STOP" ] || [ "$(free_gib)" -lt "$LINE" ]; then log "$name" "disk-under-line"; exit 3; fi
  log "$name" start
  $T "$to" "$@" > "$OUT/$name.log" 2>&1
  local rc=$?
  log "$name" end $rc
  [ $rc -eq 0 ] || { echo "step $name failed $rc" >> "$OUT/FAILED"; exit $rc; }
}

for s in $STEPS; do
  case $s in
    image) if [ -e "$P/image/IMAGE.$REPO.json" ]; then log image skipped-exists; else run image 3000 bash "$P/image/build_subject_image.v2.sh" "$CFG"; fi ;;
    states) SC=$($PY -c 'import sys;sys.path.insert(0,sys.argv[1]+"/lib");import gcfg;print(gcfg.load(sys.argv[2])["paths"]["stateCache"])' "$P" "$CFG")
            if [ -e "$SC/STATES.json" ]; then log states skipped-exists; else run states 3000 $PY "$P/prepare_states_v3.py" "$CFG"; fi ;;
    dry) [ -e "$WORK/PLAN-dry-$TAG.json" ] && log dry skipped-exists || run dry 60 $PY "$P/make_plan.py" "$CFG" "$WORK/PLAN-dry-$TAG.json" --fake ;;
    dispatch) run dispatch 14400 $PY "$P/dispatch_v4.py" "$CFG" "$WORK/PLAN-dry-$TAG.json" --fake --sleep 15
              H=$($PY -c 'import json,sys;s=json.load(open(sys.argv[1]));print(s.get("held") or "", len(s.get("queue") or []))' "$WORK/dispatch-PLAN-dry-$TAG/STATE.json")
              [ "$H" = " 0" ] || { log dispatch held; echo "dispatch held: $H" >> "$OUT/FAILED"; exit 4; } ;;
    dispatch:*) SUF=${s#dispatch:}
              run "dispatch-$SUF" 14400 $PY "$P/dispatch_v4.py" "$CFG" "$WORK/PLAN-dry-$TAG-$SUF.json" --fake --sleep 15
              H=$($PY -c 'import json,sys;s=json.load(open(sys.argv[1]));print(s.get("held") or "", len(s.get("queue") or []))' "$WORK/dispatch-PLAN-dry-$TAG-$SUF/STATE.json")
              [ "$H" = " 0" ] || { log "dispatch-$SUF" held; echo "dispatch-$SUF held: $H" >> "$OUT/FAILED"; exit 4; } ;;
    split:*) CELLS=${s#split:}; SUF=${CELLS//,/}
              [ -e "$WORK/PLAN-dry-$TAG-$SUF.json" ] && log "split-$SUF" skipped-exists || run "split-$SUF" 60 $PY -c 'import json,sys;p=json.load(open(sys.argv[1]));c=sys.argv[3].split(",");p["rows"]=[r for r in p["rows"] if r["cell"] in c];p["splitFrom"]=sys.argv[1];f=open(sys.argv[2],"x");json.dump(p,f,indent=1)' "$WORK/PLAN-dry-$TAG.json" "$WORK/PLAN-dry-$TAG-$SUF.json" "$CELLS" ;;
    plan) [ -e "$WORK/PLAN-$TAG.json" ] && log plan skipped-exists || run plan 60 $PY "$P/make_plan.py" "$CFG" "$WORK/PLAN-$TAG.json" ;;
    gate) run gate 14400 $PY "$P/gate_v3.py" "$CFG" "$WORK/PLAN-$TAG.json" "$WORK/PLAN-dry-$TAG.json" "$OUT/GATE-$TAG.json" --state-floors ;;
    *) echo "unknown step $s" >&2; exit 2 ;;
  esac
done
log all done 0
