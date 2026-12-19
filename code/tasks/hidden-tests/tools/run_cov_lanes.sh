#!/bin/bash
# Checklist 3.4: two docker lanes of run_coverage.py jobs (human reference).
# usage: run_cov_lanes.sh <out dir> <queue1> <queue2>
#   queue line: <k>. Job: run_coverage.py <k> <out dir>/step-<NN>.json <out dir>/runs/step-<NN> (log <out dir>/runs/step-<NN>.log);
# prints "<k> <summary JSON>" per finished job and "ALLDONE" at the end. Run it in the background.
set -u
R="$(cd "$(dirname "$0")" && pwd)/run_coverage.py"
O="${1:?out dir}"
mkdir -p "$O/runs"
lane() { n=0; while read -r k; do [ -z "${k:-}" ] && continue; n=$((n+1)); [ "$n" -gt 30 ] && break; nn=$(printf '%02d' "$k"); /opt/homebrew/bin/timeout 3000 python3 -I -B "$R" "$k" "$O/step-$nn.json" "$O/runs/step-$nn" > "$O/runs/step-$nn.log" 2>&1; echo "$k $(tail -1 "$O/runs/step-$nn.log")"; done < "$1"; }
lane "${2:?queue1}" &
lane "${3:?queue2}" &
wait
echo ALLDONE
