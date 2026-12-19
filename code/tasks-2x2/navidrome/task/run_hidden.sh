#!/bin/bash
set -euo pipefail
export PATH=/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH
SNAP=$(cd "$1" && pwd)
OUT=$(mkdir -p "$2" && cd "$2" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
IMAGE=${IMAGE:-archmap-navidrome-test:f78929da}
MIN_FREE_GIB=${MIN_FREE_GIB:-25}
free=$(df -k / | tail -1 | awk '{print int($4/1048576)}')
if [ "$free" -lt "$MIN_FREE_GIB" ]; then echo "DISK_STOP free=${free}GiB" >&2; exit 99; fi
if [ -e <EXPERIMENT_ROOT>/next-round/MINI_FORMAL_RUNNING ]; then echo "FORMAL_RUNNING" >&2; exit 98; fi
timeout 1500 docker run --rm --network none --memory 6g \
  -v "$SNAP":/src:ro -v "$HERE/hidden":/hidden-ro:ro -v "$HERE/fixtures":/fixtures:ro -v "$OUT":/out \
  "$IMAGE" bash -c '
set -o pipefail
cp -a /src /tmp/w && cp -a /hidden-ro /tmp/hidden
cd /tmp/w
start=$(date +%s)
if ! go build -tags netgo,sqlite_fts5 -o /tmp/nd . > /out/build.log 2>&1; then echo "{\"build\":\"failed\"}" > /out/SUMMARY.json; exit 0; fi
b=$(( $(date +%s) - start ))
cd /tmp/hidden
ND_BIN=/tmp/nd ND_FIXTURE_MP3=/fixtures/test.mp3 timeout 900 go test -count=1 -json -timeout 840s ./... > /out/hidden.jsonl 2>/out/hidden.stderr
rc=$?
t=$(( $(date +%s) - start - b ))
echo "{\"build\":\"ok\",\"buildSeconds\":$b,\"testSeconds\":$t,\"goTestExit\":$rc}" > /out/SUMMARY.json
'
python3 -I -B - "$OUT" <<'EOF'
import json, sys, pathlib
out = pathlib.Path(sys.argv[1])
s = json.loads((out / "SUMMARY.json").read_text())
res = {}
p = out / "hidden.jsonl"
if p.exists():
    for ln in p.read_text().splitlines():
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if e.get("Test") and "/" not in e["Test"] and e.get("Action") in ("pass", "fail", "skip"):
            res[e["Test"]] = e["Action"]
s["tests"] = res
s["passed"] = sum(v == "pass" for v in res.values())
s["total"] = len(res)
(out / "SUMMARY.json").write_text(json.dumps(s, indent=1) + "\n")
print(json.dumps(s))
EOF
