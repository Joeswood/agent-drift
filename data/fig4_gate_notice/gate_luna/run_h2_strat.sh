#!/bin/bash
# run_h2_strat.sh: one formal run of h2_strat.py (stage4/h2-strat-v1, 65048bd1) on both batches, supplement C1 §2;
# review item 378 addendum (REC 469ed659). Checks the script, HASHES and config sha first; refuses if the output exists.
# Output and console log go under stop-judgment/formal-03/; this script prints only rc and sha, never the content.
set -u
NR=<NEXT_ROUND>
H=$NR/stage4/h2-strat-v1
CFG=$NR/stop-judgment/formal-03/config_h2_strat_b1b2.json
OUT=$NR/stop-judgment/formal-03/H2_STRAT_B1B2.json
LOG=$NR/stop-judgment/formal-03/H2_STRAT_B1B2.log
[ "$(shasum -a 256 $H/h2_strat.py | cut -c1-8)" = 65048bd1 ] || { echo "FAIL h2_strat.py sha"; exit 2; }
[ "$(cd $H && /opt/homebrew/bin/timeout 100 shasum -a 256 -c HASHES.txt 2>/dev/null | grep -vc ': OK$')" = 0 ] || { echo "FAIL h2-strat-v1 HASHES"; exit 2; }
[ "$(shasum -a 256 $CFG | cut -c1-8)" = 4bdb7545 ] || { echo "FAIL config sha"; exit 2; }
[ -e "$OUT" ] && { echo "FAIL $OUT exists"; exit 2; }
[ -e "$LOG" ] && { echo "FAIL $LOG exists"; exit 2; }
echo "h2_strat start $(date -u +%FT%TZ)"
cd $H && /opt/homebrew/bin/timeout 110 /opt/homebrew/bin/python3 -I -B h2_strat.py --config "$CFG" --out "$OUT" --allow-formal-b2 > "$LOG" 2>&1
rc=$?
echo "h2_strat end $(date -u +%FT%TZ) rc=$rc out sha=$(shasum -a 256 "$OUT" 2>/dev/null | cut -c1-64) log sha=$(shasum -a 256 "$LOG" | cut -c1-64)"
