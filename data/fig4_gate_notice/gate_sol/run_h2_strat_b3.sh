#!/bin/bash
# run_h2_strat_b3.sh: one formal run of h2_strat.py (stage4/h2-strat-v2, 48184e68, LOCKS.json item 53) for B3, prereg
# §5; review item 430 (7) 3. Four configs, each run once: main (32 chains, by wave; the same run gives sensitivity one
# unstratified and sensitivity two by block), sensitivity three (29), four (27), five (A0 16 + A2 deps_missing 3, means
# only). Checks the script, HASHES, the 32 cprime, the configs and the derived tables against the locked shas first
# (side lock table item 4); refuses if any output exists. Outputs and console logs go under stop-judgment/formal-b3/;
# this script prints only rc and sha, never the content.
set -u
NR=<NEXT_ROUND>
H=$NR/stage4/h2-strat-v2
D=$NR/stop-judgment/formal-b3
PY="/opt/homebrew/bin/python3 -I -B"
TO=/opt/homebrew/bin/timeout
[ "$(shasum -a 256 $H/h2_strat.py | cut -c1-64)" = 48184e68aefe8d60ce0398cedab25298c0097950ca2a9f1a8e70aa21851bf665 ] || { echo "FAIL h2_strat.py sha"; exit 2; }
[ "$(cd $H && $TO 100 shasum -a 256 -c HASHES.txt 2>/dev/null | grep -vc ': OK$')" = 0 ] || { echo "FAIL h2-strat-v2 HASHES"; exit 2; }
# every file of side lock table item 4 that this run reads (cprime, configs, derived tables), against the locked sha
r=$(cd <WORKSPACE> && $TO 100 $PY -c '
import hashlib, json, sys
locks = json.load(open(sys.argv[1]))["locks"]
e = [x for x in locks if x.get("kind") == "analysis input B3Final"]
if len(e) != 1: print("lock entry count %d" % len(e)); sys.exit()
bad = [p for p, h in e[0]["files"].items() if hashlib.sha256(open(p, "rb").read()).hexdigest() != h]
n = sum(1 for p in e[0]["files"] if "/cprime-" in p)
print("ok %d files, %d cprime" % (len(e[0]["files"]), n) if not bad else "bad %s" % bad)
' experiments/drift/next-round/freeze/LOCKS_AFTER_FREEZE_B3.json)
case "$r" in "ok "*", 32 cprime") echo "ok   side lock table item 4: $r";; *) echo "FAIL side lock table item 4: $r"; exit 2;; esac
for k in main sens3 sens4 sens5; do
  OUT=$D/H2_B3_${k}.json; LOG=$D/H2_B3_${k}.log
  [ -e "$OUT" ] && { echo "FAIL $OUT exists"; exit 2; }
  [ -e "$LOG" ] && { echo "FAIL $LOG exists"; exit 2; }
done
for k in main sens3 sens4 sens5; do
  OUT=$D/H2_B3_${k}.json; LOG=$D/H2_B3_${k}.log
  echo "h2_strat $k start $(date -u +%FT%TZ)"
  (cd $H && $TO 110 $PY h2_strat.py --config "$D/config_h2_b3_${k}.json" --out "$OUT" --allow-formal-b3 > "$LOG" 2>&1)
  rc=$?
  echo "h2_strat $k end $(date -u +%FT%TZ) rc=$rc out sha=$(shasum -a 256 "$OUT" 2>/dev/null | cut -c1-64) log sha=$(shasum -a 256 "$LOG" | cut -c1-64)"
done
