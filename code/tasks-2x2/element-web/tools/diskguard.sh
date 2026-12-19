#!/bin/bash
LOG=$1
for i in $(seq 1 1440); do
  f=$(df -k <HOME> | tail -1 | awk '{print $4}')
  echo "$(date -u +%FT%TZ) $f" >> "$LOG"
  if [ "$f" -lt 13950000 ]; then
    echo "$(date -u +%FT%TZ) STOP free_kb=$f" >> "$LOG"
    pkill -f "docker build --progress=plain -t ew-2x2" 
    for c in $(docker ps -q --filter name=ew2x2-); do docker kill "$c"; done
    exit 0
  fi
  [ -f "$LOG.stop" ] && exit 0
  sleep 5
done
