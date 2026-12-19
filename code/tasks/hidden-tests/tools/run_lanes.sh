#!/bin/bash
# Two docker lanes of hidden-test runs (checklist 3.1-3.3).
# usage: run_lanes.sh <out dir> <queue1> <queue2>
#   queue line: <name> <commit> <step> [<step> ...]
# Each job: run_hidden.py <commit> <out dir>/<name> <steps...> (log in <out dir>/<name>.log);
# prints "<name> <summary JSON>" per finished job and "ALLDONE" at the end. Run it in the background.
set -u
R="$(cd "$(dirname "$0")" && pwd)/run_hidden.py"
O="${1:?out dir}"
mkdir -p "$O"
lane() { while read -r name commit steps; do [ -z "${name:-}" ] && continue; /opt/homebrew/bin/timeout 2400 python3 -I -B "$R" "$commit" "$O/$name" $steps > "$O/$name.log" 2>&1; echo "$name $(tail -1 "$O/$name.log")"; done < "$1"; }
lane "${2:?queue1}" &
lane "${3:?queue2}" &
wait
echo ALLDONE
