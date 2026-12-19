#!/bin/bash
# Prepare Plan 4 (WX-A3) on Mac mini:
# 1. Sync anchor-checkmate-2026-11-29 + clean12-1 + step12-NOIFACE12 to Mac mini
# 2. Clone pipeline-c12-o4-luna161-r3f -> pipeline-c12-o4-luna161-anchor3 (add 4xx runId + unique jest cache dir)
# 3. Install pool_exp_anchor3.json into ~/mini-pool/config/exps/anchor3-checkmate.json
# 4. Run fake-subject dry-run on Mac mini to build & verify step12-ANCHOR3 (build + 96/96 hidden tests)
set -euo pipefail

HOST=MINI_HOST
NR_LOCAL="<EXPERIMENT_ROOT>/next-round"
NR_MINI="<EXPERIMENT_ROOT>/next-round"
AN=anchor-checkmate-2026-11-29
FA=custom-tasks-2026-11-14/fork-arms

echo "=== 1. Sync Plan 4 files and base states to Mac mini ==="
ssh "$HOST" "mkdir -p $NR_MINI/$AN $NR_MINI/$FA/pre/out $NR_MINI/custom-tasks-2026-11-14/units-v1/v9/full16 $NR_MINI/custom-tasks-2026-11-14/units-v1/v9/start-check-s3 $NR_MINI/custom-tasks-2026-11-14/units-v1/v5/run4"
rsync -az --exclude 'pre/out' --exclude 'src' --exclude 'runs' "$NR_LOCAL/$AN/" "$HOST:$NR_MINI/$AN/"
rsync -az "$NR_LOCAL/$FA/pre/out/clean12-1/" "$HOST:$NR_MINI/$FA/pre/out/clean12-1/"
rsync -az "$NR_LOCAL/$FA/pre/out/step12-NOIFACE12/" "$HOST:$NR_MINI/$FA/pre/out/step12-NOIFACE12/"
rsync -az "$NR_LOCAL/custom-tasks-2026-11-14/units-v1/v9/full16/" "$HOST:$NR_MINI/custom-tasks-2026-11-14/units-v1/v9/full16/"
rsync -az "$NR_LOCAL/custom-tasks-2026-11-14/units-v1/v9/start-check-s3/" "$HOST:$NR_MINI/custom-tasks-2026-11-14/units-v1/v9/start-check-s3/"
rsync -az "$NR_LOCAL/custom-tasks-2026-11-14/units-v1/v5/run4/" "$HOST:$NR_MINI/custom-tasks-2026-11-14/units-v1/v5/run4/"

echo "=== 2. Install Pool experiment config on Mac mini ==="
ssh "$HOST" "cp $NR_MINI/$AN/pool_exp_anchor3.json ~/mini-pool/config/exps/anchor3-checkmate.json"

echo "=== 3. Clone r3f -> pipeline-c12-o4-luna161-anchor3 (4xx runId + jest cache isolation) ==="
ssh "$HOST" bash -s <<'EOF'
set -euo pipefail
NR="<EXPERIMENT_ROOT>/next-round"
SRC=$NR/pipeline-c12-o4-luna161-r3f
DST=$NR/pipeline-c12-o4-luna161-anchor3
if [ ! -d "$DST" ]; then
  cp -a "$SRC" "$DST"
fi
/opt/homebrew/bin/python3 -I -B - "$DST/workflow.py" "$DST/floor_entry.py" <<'PYEOF'
import sys
from pathlib import Path

wf = Path(sys.argv[1])
t = wf.read_text()
old = r"re.fullmatch(r'formal-smallpilot-(\d{2}|1\d{2}|2\d{2}|3\d{2})', str(rel))"
new = r"re.fullmatch(r'formal-smallpilot-(\d{2}|1\d{2}|2\d{2}|3\d{2}|4\d{2})', str(rel))"
if old in t:
    wf.write_text(t.replace(old, new, 1))
    print("patched workflow.py for 4xx runIds")
elif new in t:
    print("workflow.py already patched")
else:
    raise SystemExit("unexpected workflow.py runId regex")

fe = Path(sys.argv[2])
ft = fe.read_text()
if '--no-cache' not in ft and '--runInBand' in ft:
    fe.write_text(ft.replace('--runInBand', '--runInBand --no-cache'))
    print("patched floor_entry.py with --no-cache (fixes 9/80 jest cache collision)")
else:
    print("floor_entry.py already has --no-cache or unchanged")
PYEOF
EOF

echo "=== 4. Build & verify step12-ANCHOR3 on Mac mini (fake subject, no model) ==="
ssh "$HOST" bash -s <<'EOF'
set -euo pipefail
NR="<EXPERIMENT_ROOT>/next-round"
AN=$NR/anchor-checkmate-2026-11-29
FA=$NR/custom-tasks-2026-11-14/fork-arms
TREE=$NR/pipeline-c12-o4-luna161-anchor3
O=$AN/pre/out/step12-ANCHOR3
L=$AN/pre/logs/step12-ANCHOR3
mkdir -p "$AN/pre/out" "$AN/pre/logs"
if [ -d "$O" ]; then
  echo "step12-ANCHOR3 already exists at $O"
  exit 0
fi
HP=$("$NR/hosts-v4/host_path.sh" mini)
export PATH="$HP"
FIX="Plan 4 anchor3 preparation: step 12 redone with Top-3 anchor classes kept compliant (no model)"
cd "$TREE"
/opt/homebrew/bin/timeout 7200 /opt/homebrew/bin/python3 -I -B "$TREE/workflow.py" dry-run \
  --scenario "$AN/scen/SCENARIO.ANCHOR3.json" \
  --out "$O" --label step12-ANCHOR3 \
  --driver codex --steps 12 --concurrency 1 \
  --recover-from "$FA/pre/out/clean12-1" \
  --recover-chain-run c9-A0-S3-3 --recover-step 12 \
  --recovery-class infrastructure --recovery-fix "$FIX" \
  > "$L.out" 2> "$L.err"
echo "step12-ANCHOR3 built successfully at $O"
EOF
