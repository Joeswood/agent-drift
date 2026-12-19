#!/bin/bash
# usage: chain_b.sh <out root> <foreign pid> <max wait s>; waits for the foreign job (pid gone, no hivemq or ryuk container), then go-zero, broken, element-web
set -uo pipefail
export PATH=/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bin:/bin
P="$(cd "$(dirname "$0")/.." && pwd)"
O="$1"; FP="$2"; MAX="$3"
mkdir -p "$O"
t0=$(date +%s)
while :; do
  n=$(docker ps --format '{{.Image}}' | grep -c -E 'hivemq|testcontainers/ryuk')
  if ! kill -0 "$FP" 2>/dev/null && [ "$n" -eq 0 ]; then echo "$(date -u +%FT%TZ) foreign job gone" >> "$O/WAIT.log"; break; fi
  if [ $(( $(date +%s) - t0 )) -ge "$MAX" ]; then echo "$(date -u +%FT%TZ) still running after ${MAX}s (pid alive=$(kill -0 "$FP" 2>/dev/null && echo 1 || echo 0), containers=$n)" >> "$O/WAIT_TIMEOUT"; exit 5; fi
  sleep 20
done
mkdir "$O/go-zero" "$O/go-zero-broken" "$O/go-zero-gate" "$O/element-web"
"$P/stage-b/stage_b.sh" "$P/config/go-zero.v4b.json" 15 "$O/go-zero" image states dry dispatch || exit 11
"$P/stage-b/stage_b.sh" "$P/config/go-zero.v4b.broken.json" 15 "$O/go-zero-broken" dry dispatch || exit 12
"$P/stage-b/stage_b.sh" "$P/config/go-zero.v4b.json" 15 "$O/go-zero-gate" plan gate || exit 13
"$P/stage-b/stage_b.sh" "$P/config/element-web.v4b.json" 15 "$O/element-web" || exit 14
echo "$(date -u +%FT%TZ) all done" >> "$O/WAIT.log"
