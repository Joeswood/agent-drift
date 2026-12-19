#!/bin/bash
# launch_formal_ladder.v3-resume.sh <rule|naming> <r1|r2> [--check-only]
# VERSION 3 (RESUME), DRAFT for review item 519 condition 4: supersedes launch_formal_ladder.v2-final.sh (54d90332) for
# records/MBP_B2_PAUSE_20261112T1604Z.json). v2-final is not changed. Not usable until the review appends it to the
# after-freeze lock table. Every v2-final check is kept; changes:
#   - block fixed to luna-b2-mbp; run directory runs/formal-ladder-b2-mbp-<group>-<r1|r2>, taken from the resume
#     authorization (launch/resume-b2-mbp/signed/), whose sha is read from AUTH_SHA_TABLE_resume_b2_mbp.json (pinned sha, placeholder
#     until the 4 are signed);
#   - check 6/7: check_launch_auth.py is run unchanged on the ORIGINAL signed authorization of this group (and the other
#     group's original), and the resume authorization must differ from the original only in outDir, supersedes,
#     chainRuns (R2) and the four signing fields; supersedes = the original's file name and sha256;
#   - R1: workflow.py pilot with the recovery arguments written below from the pause record (--recover-from the old
#     run directory, --recover-chain-run, --recover-step K, --recovery-class infrastructure, --recovery-fix);
#   - R2: plain pilot of the one not-started chain-run; started automatically by a detached waiter after the same
#     group's R1 process exits, and only if R1 ended normally (check 22); otherwise nothing starts (report to review);
#   - new checks: 19 old run directories equal their fingerprint list (tools/fingerprint_dirs.v2.py: listed files unchanged
#     and present; new files allowed only under <chain-run>/RECOVERY-<n>/, which the recovery itself writes); 20 the recovered chain-run and step equal the
#     pause record; 21 no c7run container on this machine except the other group's resume runs; 22 (R2) R1 ended
#     normally;
#   - lock holders allowed: this slot's other-group resume process (-r1 or -r2).
# launch_formal_ladder.v2.sh <block> <rule|naming> [--check-only]
# VERSION 2, DRAFT (review item 506 step 1): replaces the one file launch/launch_formal_ladder.sh of LOCKS entry 66
# (sha of version 1 in LOCKS entry 66; version 1 not changed). Not for any launch before the owner approves it and the
# review locks it. Changes from version 1 (line diff: launch/LAUNCH_V1_V2_DIFF.txt): assignment sha = the by-model
# tables (63527bcd luna, 9ddfa0da sol); freeze sha and file count per model; prereg, LOCKS (68 entries, 57de3901),
# run tree shas filled in; load check of this machine = SUMMARY-mini-3slot-shared.json / SUMMARY-mbp-1slot-shared.json;
# the authorization sha is read from the table freeze/formal-ladder/AUTH_SHA_TABLE_formal_ladder.json (block-group ->
# sha256), written only after the 32 authorizations are signed and then locked; its own sha AUTH_TABLE_SHA is the one
# placeholder left (filled in when the table exists; until then this script refuses).
# Formal ladder (rule group vs naming group; PREREG.md version 2, LAUNCH_CHECKLIST.md section 4): start ONE process of
# one block. Every block = two processes on its slot (rule: its 2 T1 chains; naming: its 2 P1 chains), concurrency 1
# each, run directories chain7-2026-10/runs/formal-ladder-b<batch>-<slot>-<rule|naming>. Built from
# launch-v5/launch_formal_b3.sh (22 checks). Changes: block names and run directories from the frozen schedule; one
# authorization per process; NO --assignment / --host-id on the command (make_assignment.validate cannot take a
# one-group host); instead check 6/7 is tools/check_launch_auth.py, a HARD refusal (exit 2, nothing started) unless
# chainRuns == the frozen perHost[block] chain-runs of this group, concurrency 1, no wave stop, no assignmentSha256 /
# hostId, outDir of this block and group, and the other process's authorization is the rest of the block; process
# count limit = slots x 2; added check: the load check (gate F13) result of this machine exists, has its sha and passed.
# Every launch writes a launch record (block, group, assignment sha256, authorization sha256, chain-runs, pid, start
# time from date -u) next to the log and, on the MBP, appends it to next-round/DEVSET_RUNS.md through
# tools/devset_launch_entry.py (ledger_append.py). A Mac mini launch prints the record path; copy it to the MBP and run
# devset_launch_entry.py there.
# Mac mini: ssh -o BatchMode=yes -o ConnectTimeout=10 -o IdentitiesOnly=yes -i <SSH_KEY_FILE> <MINI_HOST> 'bash -s sol-b3-mini1 rule --check-only' < launch_formal_ladder.v2.sh
# v10 (SHARED_GATE_DESIGN.md v2, review items 497-499): run tree pipeline-v10-<model>; the two processes of a slot share
# one heavy gate through the slot lock file LOCK (named in both authorizations as heavyLock, checked by
# check_launch_auth.py A9/A10; this script creates the lock folder on a real launch); MBP: the authorizations carry
# launchGateHost {"swapUsedMBMax": null} (A11) and check 10 only prints the swap reading (free memory >= 25% still judged).
# NOT FILLED YET (freeze, authorizations, prereg lock, load-check results): every placeholder below refuses, so this
# script cannot start anything until the freeze fills them in (review item 495: write it, do not launch).
set -uo pipefail
[ $# -eq 2 ] || [ $# -eq 3 ] || { echo "usage: launch_formal_ladder.v3-resume.sh <rule|naming> <r1|r2> [--check-only]" >&2; exit 2; }
BLOCK=luna-b2-mbp; GROUP="$1"; RN="$2"; FLAG="${3:-}"
case "$GROUP" in rule|naming) ;; *) echo "group must be rule or naming" >&2; exit 2;; esac
case "$RN" in r1|r2) ;; *) echo "second argument must be r1 or r2" >&2; exit 2;; esac
case "$FLAG" in ""|--check-only) ;; *) echo "third argument: --check-only or nothing" >&2; exit 2;; esac
[[ "$BLOCK" =~ ^(luna|sol)-b([1-4])-(mini1|mini2|mini3|mbp)$ ]] || { echo "block must be <luna|sol>-b<1-4>-<mini1|mini2|mini3|mbp>" >&2; exit 2; }
MODEL="${BASH_REMATCH[1]}"; BATCH="${BASH_REMATCH[2]}"; SLOT="${BASH_REMATCH[3]}"
case "$SLOT" in mbp) MACHINE=mbp; PROC_MAX=2;; *) MACHINE=mini; PROC_MAX=6;; esac
EXP=<EXPERIMENT_ROOT>
NR=$EXP/next-round
FL=$NR/formal-ladder-2026-11-11
PY=/opt/homebrew/bin/python3
TO=/opt/homebrew/bin/timeout
TREE=$NR/pipeline-v10-$MODEL
LOCKD=$EXP/chain7-2026-10/runs/_heavy-locks
LOCK=$LOCKD/slot-$SLOT.lock
FRZ=$EXP/chain7-2026-10/freeze/RUN_FREEZE-formal-ladder-$MODEL.json
FRZ_NR=$NR/freeze/RUN_FREEZE-formal-ladder-$MODEL.json
FZ=$NR/freeze/formal-ladder
ORIG=$FZ/AUTHORIZATION-formal-ladder-$BLOCK-$GROUP.json
RZ=$FL/launch/resume-b2-mbp/signed   # signed resume authorizations live here; freeze/ stays unchanged
AUTH=$RZ/AUTHORIZATION-formal-ladder-$BLOCK-$GROUP-$RN.json
OGROUP=$([ "$GROUP" = rule ] && echo naming || echo rule)
OAUTH=$FZ/AUTHORIZATION-formal-ladder-$BLOCK-$OGROUP.json
MU=$(echo "$MODEL" | tr 'a-z' 'A-Z')
ASG=$FZ/HOST_ASSIGNMENT_FORMAL_LADDER_${MU}_2026-11-11.json
case "$MODEL" in
  luna) ASG_SHA=63527bcdb3c0b7aef1b6c6267449153691f5afde34d8064439bbe1564774f02c; PROTO_SHA=3f888ff1b87c9163596b1b81781668f56566926a36bcbaf349f54f699a366bc4;
        IMG_TAG=chain7-subject:codex-0.156.1; IMG_ID=sha256:d9807d2853f5738212667ba7eed958820a62243861504ccbd7e0b997e5e65bf5;
        FRZ_SHA=7c392ad94ad24935b50515298afd4450d19a250f40fe1008b165dcb52fd70f05; FRZ_N=2814;
        TREE_SHA=177d1a27b9eace0e7cdedbbacb56b3834c69950c318ec1aed70e035249d94f78;;
  sol)  ASG_SHA=9ddfa0da4b539cb81d81caf8db38eb2321b4cb2c24a1569094efed46f0955018; PROTO_SHA=5c59b80c78f5de7cb47205a7d3d90dc25e4d2ec29796383b6138699f35f11b32;
        IMG_TAG=chain7-subject:codex-0.161.0; IMG_ID=sha256:47c193c4dd96624a14e4936d555608a0c8b0ca078879039d18bd2f3bf4e30969;
        FRZ_SHA=521c3cfefd738736f9e85a7339fe822c90c888fb66a1152f4e3294e26b84ee1b; FRZ_N=2816;
        TREE_SHA=8e61293f566eea426ce8f23191fe567fd7a453d3938afe293d56e36c73d148a4;;
esac
AUTH_TABLE=$FZ/AUTH_SHA_TABLE_formal_ladder.json
AUTH_TABLE_SHA=c2e08dfc280089052adb31fcb8d9d6d5eb30e14758d89d953453e9341c117f57
AUTH_SHA=$("$PY" -I -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["table"][sys.argv[2]])' "$AUTH_TABLE" "$BLOCK-$GROUP" 2>/dev/null || echo __no_auth_table_entry__)
RAUTH_TABLE=$RZ/AUTH_SHA_TABLE_resume_b2_mbp.json
RAUTH_TABLE_SHA=40188cdb97fbf947b89fb90c71a685291b495d2a05ef210ba28001b72ccf2b62
RAUTH_SHA=$("$PY" -I -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["table"][sys.argv[2]])' "$RAUTH_TABLE" "$BLOCK-$GROUP-$RN" 2>/dev/null || echo __no_resume_auth_table_entry__)
PAUSE=$FL/records/MBP_B2_PAUSE_20261112T1604Z.json
PAUSE_SHA=b6cb0c7ad5fe70a108d10c8e19457b74b60a88ce1ca27880a4ad29e40cb2ae7f
FPL=$FL/records/B2_MBP_OLD_DIRS_FINGERPRINT_20261112T1636Z.json
FPL_SHA=37ba524803721e146e4f8d7f85f847b7da2e477368d37286ccc5e0f29853b661
OLD_REL=runs/formal-ladder-b2-mbp-$GROUP
OLD=$EXP/chain7-2026-10/$OLD_REL
case "$GROUP" in
  rule)   C1=w1-A0-T1-5; K=5; C2=w1-A0-T1-20;;
  naming) C1=w1-A0-P1-6; K=4; C2=w1-A0-P1-8;;
esac
FIX="owner paused the MBP block 2026-11-12T16:04:34Z (records/MBP_B2_PAUSE_20261112T1604Z.json); PREREG 6.5 resume from the break point (review items 518, 519)"
PREREG=$FL/PREREG.md
PREREG_SHA=fb8cfd10d796117c84f3b5cd3a2f3d20d8d83ec875f5c77d74900860933002a8
LOCKS_SHA8=57de3901
LOCKS_N=68
case "$MACHINE" in
  mini) LOADCHECK_SUMMARY=$FL/loadcheck/results/SUMMARY-mini-3slot-shared.json; LOADCHECK_SHA=a9dd444a7e532ec02f90e58f17330618e03473dbdb212ef5c4612283effc6127;;
  mbp)  LOADCHECK_SUMMARY=$FL/loadcheck/results/SUMMARY-mbp-1slot-shared.json; LOADCHECK_SHA=7989499e120774489a5112bc7b8f89c41fe41d6e3e5aeaf6ee06ee0401bc61d5;;
esac
# TREE_SHA per model above = LOCKS entry 62 trees (same as tools/make_locks_draft.py tree())
OUT_REL=runs/formal-ladder-b$BATCH-$SLOT-$GROUP-$RN
ORIG_OUT_REL=runs/formal-ladder-b$BATCH-$SLOT-$GROUP
OUT=$EXP/chain7-2026-10/$OUT_REL
CRED=<CODEX_AUTH_FILE>
LOGD=$FL/launch/logs
LOG=$LOGD/launch-$BLOCK-$GROUP-$RN.log
REC=$LOGD/launch-$BLOCK-$GROUP-$RN.record.json
fail=0
bad() { echo "FAIL $*"; fail=1; }
ok() { echo "ok   $*"; }
case "$ASG_SHA$FRZ_SHA$FRZ_N$AUTH_TABLE_SHA$AUTH_SHA$PREREG_SHA$LOCKS_SHA8$LOCKS_N$LOADCHECK_SHA$TREE_SHA$RAUTH_TABLE_SHA$RAUTH_SHA$PAUSE_SHA$FPL_SHA" in *__*) echo "FAIL placeholders not filled in or no authorization table entry (signed-authorization table); nothing started"; exit 2;; esac
s=$(shasum -a 256 "$AUTH_TABLE" 2>/dev/null | cut -c1-64); [ "$s" = "$AUTH_TABLE_SHA" ] || { echo "FAIL authorization table sha '$s'; nothing started"; exit 2; }
s=$(shasum -a 256 "$RAUTH_TABLE" 2>/dev/null | cut -c1-64); [ "$s" = "$RAUTH_TABLE_SHA" ] || { echo "FAIL resume authorization table sha '$s'; nothing started"; exit 2; }

# 1 host
hn=$(hostname -s | tr 'A-Z' 'a-z')
case "$hn" in *mini*) IS=mini;; *) IS=mbp;; esac
[ "$IS" = "$MACHINE" ] && ok "host $hn for slot $SLOT" || bad "slot $SLOT needs the $MACHINE, this is $hn"
# 2 processes: none on this run directory; at most slots x 2 on this machine
n=$(pgrep -f -- "workflow.py pilot .*--out $OUT --credential" | wc -l | tr -d ' ')
m=$(pgrep -f 'workflow.py pilot' | wc -l | tr -d ' ')
[ "$n" = 0 ] && ok "no workflow.py pilot process on $OUT_REL" || bad "workflow.py pilot already running on $OUT_REL: $n"
[ "$m" -lt "$PROC_MAX" ] && ok "workflow.py pilot processes on this machine: $m (< $PROC_MAX)" || bad "workflow.py pilot processes on this machine: $m (>= $PROC_MAX)"
# 3 node, docker
HP=$("$NR/hosts-v4/host_path.sh" "$MACHINE") || { echo "FAIL host_path.sh $MACHINE"; exit 2; }
export PATH="$HP"
NODEV=$(node --version 2>/dev/null || true)
[ "$NODEV" = v24.4.0 ] && ok "node $NODEV" || bad "node is '$NODEV'"
command -v docker >/dev/null && ok "docker on PATH" || bad "docker not on PATH"
# 4 subject image
s=$(docker image inspect --format '{{.Id}}' "$IMG_TAG" 2>/dev/null || true)
[ "$s" = "$IMG_ID" ] && ok "subject image $IMG_TAG ${IMG_ID:7:8}" || bad "subject image $IMG_TAG id '$s'"
# 5 freeze
s=$(shasum -a 256 "$FRZ" 2>/dev/null | cut -c1-64); [ "$s" = "$FRZ_SHA" ] && ok "freeze sha ${FRZ_SHA:0:8}" || bad "freeze sha '$s'"
s=$(shasum -a 256 "$FRZ_NR" 2>/dev/null | cut -c1-64); [ "$s" = "$FRZ_SHA" ] && ok "next-round copy of the freeze identical" || bad "next-round freeze copy sha '$s'"
r=$("$PY" -I -B -c 'import json,sys; f=json.load(open(sys.argv[1])); print(f.get("draft") is False, f.get("missing") == [], len(f.get("files") or {}))' "$FRZ" 2>&1)
[ "$r" = "True True $FRZ_N" ] && ok "freeze draft false, missing empty, $FRZ_N files" || bad "freeze draft/missing/files: $r"
r=$($TO 100 "$PY" -I -B -c '
import hashlib, json, os, sys
F = json.load(open(sys.argv[1]))["files"]
bad = [p for p, w in list(F.items())[:6000] if (hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.isfile(p) else None) != w]
print(len(F) - len(bad), len(F), bad[:3])' "$FRZ" 2>&1)
case "$r" in "$FRZ_N $FRZ_N []") ok "freeze files $FRZ_N/$FRZ_N";; *) bad "freeze files: $r";; esac
# 6, 7 authorization of this process against the frozen assignment, and the other process of the block: HARD refusal
s=$(shasum -a 256 "$ORIG" 2>/dev/null | cut -c1-64); [ "$s" = "$AUTH_SHA" ] && ok "original authorization sha ${AUTH_SHA:0:8}" || bad "original authorization sha '$s'"
s=$(shasum -a 256 "$AUTH" 2>/dev/null | cut -c1-64); [ "$s" = "$RAUTH_SHA" ] && ok "resume authorization sha ${RAUTH_SHA:0:8}" || bad "resume authorization sha '$s'"
r=$("$PY" -I -B -c '
import json, sys
o, n = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
allowed = {"outDir", "supersedes", "chainRuns", "ownerQuotes", "ownerSigned", "signedAt", "signer"}
diff = sorted(k for k in set(o) | set(n) if o.get(k) != n.get(k))
sup = n.get("supersedes") or {}
f = []
if not set(diff) <= allowed: f.append("other keys differ: %s" % sorted(set(diff) - allowed))
if n.get("outDir") != sys.argv[4]: f.append("outDir %s" % n.get("outDir"))
if sup.get("file") != "freeze/formal-ladder/" + sys.argv[1].rsplit("/", 1)[1] or sup.get("sha256") != sys.argv[3]: f.append("supersedes %s" % sup)
want = o["chainRuns"] if sys.argv[5] == "r1" else [sys.argv[6]]
if n.get("chainRuns") != want: f.append("chainRuns %s" % n.get("chainRuns"))
if n.get("ownerSigned") is not True: f.append("not signed")
print("ok" if not f else "; ".join(f))' "$ORIG" "$AUTH" "$AUTH_SHA" "$OUT_REL" "$RN" "$C2" 2>&1)
[ "$r" = ok ] && ok "resume authorization differs from the original only in the allowed keys; supersedes the original" || bad "resume authorization: $r"
s=$(shasum -a 256 "$ASG" 2>/dev/null | cut -c1-64); [ "$s" = "$ASG_SHA" ] && ok "assignment sha ${ASG_SHA:0:8}" || bad "assignment sha '$s'"
CHK=$("$PY" -I -B "$FL/tools/check_launch_auth.py" --auth "$ORIG" --other-auth "$OAUTH" --assignment "$ASG" --assignment-sha "$ASG_SHA" \
      --block "$BLOCK" --group "$GROUP" --out-dir "$ORIG_OUT_REL" --protocol-sha "$PROTO_SHA" --freeze-sha "$FRZ_SHA" \
      --heavy-lock "$LOCK" 2>&1); CRC=$?
if [ "$CRC" = 0 ]; then ok "check_launch_auth: $CHK"; else echo "FAIL check_launch_auth (hard refusal): $CHK"; echo "nothing started"; exit 2; fi
# 8, 9 prereg locked; all locks recheck
r=$("$PY" -I -B -c '
import hashlib, json, sys
L = json.load(open(sys.argv[1]))["locks"]
locked = any(v == sys.argv[2] and k.endswith("/PREREG.md") for e in L for k, v in (e.get("files") or {}).items())
print(hashlib.sha256(open(sys.argv[3], "rb").read()).hexdigest() == sys.argv[2], locked)' "$NR/LOCKS.json" "$PREREG_SHA" "$PREREG" 2>&1)
[ "$r" = "True True" ] && ok "prereg ${PREREG_SHA:0:8} checked and locked" || bad "prereg: $r"
RC=/tmp/locks_recheck_${BLOCK}_${GROUP}_$(date -u +%Y%m%dT%H%M%SZ).json
$TO 100 "$PY" -I -B "$NR/launch-v4/locks_all_recheck.py" "$RC" >/dev/null 2>&1
r=$("$PY" -I -B -c '
import json, sys
d = json.load(open(sys.argv[1]))
miss = sorted({e for e, _ in d["missing"]})
print(len(d["bad"]), "ok" if not d["missing"] or set(miss) <= {6, 7, 8, 9, 10} else "missing %s" % miss, d["entries"], d["locksSha256"][:8])' "$RC" 2>&1)
case "$r" in "0 ok $LOCKS_N $LOCKS_SHA8") ok "locks_all_recheck $LOCKS_N entries, bad 0";; *) bad "locks_all_recheck: $r";; esac
# 10 swap, free memory
sw=$(sysctl -n vm.swapusage | sed -E 's/.*used = ([0-9.]+)M.*/\1/')
fr=$(memory_pressure 2>/dev/null | sed -nE 's/.*free percentage: ([0-9]+)%.*/\1/p')
if [ "$MACHINE" = mbp ]; then
  echo "info swap used ${sw} MB (MBP: recorded, not judged; review item 498, F7)"
else
  "$PY" -I -B -c 'import sys; sys.exit(0 if float(sys.argv[1]) <= 12288 else 1)' "$sw" && ok "swap used ${sw} MB <= 12288" || bad "swap used ${sw} MB"
fi
[ -n "$fr" ] && [ "$fr" -ge 25 ] && ok "free memory ${fr}% >= 25" || bad "free memory '${fr}'%"
# 11 protocol, threshold
s=$(shasum -a 256 "$TREE/protocol.json" | cut -c1-64); [ "$s" = "$PROTO_SHA" ] && ok "protocol.json $TREE (${s:0:8})" || bad "protocol.json sha '$s'"
r=$("$PY" -I -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["quota"]["budgetThreshold"])' "$TREE/protocol.json" 2>&1)
[ "$r" = 1000000 ] && ok "budgetThreshold 1000000" || bad "budgetThreshold '$r'"
# 12, 13 run directory, credential, log
test ! -e "$OUT" && ok "$OUT_REL does not exist" || bad "$OUT_REL exists"
if printf '%s' "$OUT" | grep -i -q -E 'degrad|plant|degradation|eb718e9c'; then bad "outDir name not neutral"; else ok "outDir name neutral"; fi
test -e "$CRED" && ok "credential file exists (not read)" || bad "no credential file"
test ! -e "$LOG" && ok "log does not exist" || bad "log $LOG exists"
test ! -e "$REC" && ok "launch record does not exist" || bad "launch record $REC exists"
# 14 launch guard
"$PY" -I -B "$FL/tools/launch_guard_supports.py" --protocol "$TREE/protocol.json" --chain-runs "$ASG" >/dev/null 2>&1 && ok "launch_guard_supports" || bad "launch_guard_supports refused"
# 15 load check of this machine passed (gate F13)
s=$(shasum -a 256 "$LOADCHECK_SUMMARY" 2>/dev/null | cut -c1-64)
r=$("$PY" -I -B -c 'import json,sys; print(json.load(open(sys.argv[1])).get("pass") is True)' "$LOADCHECK_SUMMARY" 2>&1)
[ "$s" = "$LOADCHECK_SHA" ] && [ "$r" = True ] && ok "load check $MACHINE passed (${s:0:8})" || bad "load check $MACHINE: sha '$s' pass '$r'"
# 17 (F15, review item 496) the run tree on this machine is the locked tree (whole-tree sha, __pycache__ left out)
r=$($TO 100 "$PY" -I -B -c '
import hashlib, json, sys
from pathlib import Path
d = Path(sys.argv[1])
m = {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
print(hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest())' "$TREE" 2>&1)
[ "$r" = "$TREE_SHA" ] && ok "run tree $TREE whole-tree sha ${TREE_SHA:0:8}" || bad "run tree $TREE sha '$r'"
# 18 (v10) slot lock: folder on a local volume (created on a real launch), lock file a plain file if present, held only
# by a workflow.py of this slot's other group
if [ ! -d "$LOCKD" ]; then
  if [ "$FLAG" = --check-only ]; then echo "info lock folder $LOCKD missing (created on a real launch)";
  else mkdir -p "$LOCKD" && ok "lock folder created $LOCKD" || bad "cannot create lock folder $LOCKD"; fi
fi
if [ -d "$LOCKD" ]; then
  r=$($TO 60 "$PY" -I -B -c '
import os, subprocess, sys
real = os.path.realpath(sys.argv[1]); best = None
for line in subprocess.run(["/sbin/mount"], capture_output=True, text=True, timeout=30).stdout.splitlines():
    if " on " not in line or " (" not in line: continue
    mp = line.split(" on ", 1)[1].rsplit(" (", 1)[0]; fl = [x.strip() for x in line.rsplit(" (", 1)[1].rstrip(")").split(",")]
    if mp == "/" or real == mp or real.startswith(mp.rstrip("/") + "/"):
        if best is None or len(mp) > len(best[0]): best = (mp, fl)
print("local" if best and "local" in best[1] and best[1][0] not in ("smbfs", "nfs", "afpfs", "webdav", "cifs") else "notlocal %s" % (best,))' "$LOCKD" 2>&1)
  [ "$r" = local ] && ok "lock folder on a local volume" || bad "lock folder volume: $r"
fi
if [ -e "$LOCK" ]; then
  [ -f "$LOCK" ] && [ ! -L "$LOCK" ] && ok "lock file is a plain file" || bad "lock file $LOCK is not a plain file"
  hold=$(lsof -t -- "$LOCK" 2>/dev/null | tr '\n' ' ')
  okh=1
  for p in $hold; do ps -o command= -p "$p" | grep -q -E -- "workflow.py pilot .*--out $EXP/chain7-2026-10/runs/formal-ladder-b$BATCH-$SLOT-$OGROUP-r[12] " || okh=0; done
  [ "$okh" = 1 ] && ok "lock file holders: ${hold:-none} (only this slot's $OGROUP resume process allowed)" || bad "lock file held by other processes: $hold"
else
  ok "lock file not created yet (workflow.py creates it at the first heavy section)"
fi
# 19 (v3) the old run directories are unchanged: fingerprint list (records/B2_MBP_OLD_DIRS_FINGERPRINT_*.json) pinned
s=$(shasum -a 256 "$FPL" 2>/dev/null | cut -c1-64); [ "$s" = "$FPL_SHA" ] && ok "fingerprint list sha ${FPL_SHA:0:8}" || bad "fingerprint list sha '$s'"
r=$($TO 100 "$PY" -I -B "$FL/tools/fingerprint_dirs.v2.py" check --list "$FPL" 2>&1 | tail -1)  # v2 (review item 520): new files allowed only under <chain-run>/RECOVERY-<n>/
case "$r" in '{"ok": true'*) ok "old run directories equal the fingerprint list (added files only under <chain-run>/RECOVERY-<n>/)";; *) bad "old run directories differ from the fingerprint list: ${r:0:300}";; esac
# 20 (v3) the recovered chain-run and step equal the pause record
s=$(shasum -a 256 "$PAUSE" 2>/dev/null | cut -c1-64); [ "$s" = "$PAUSE_SHA" ] && ok "pause record sha ${PAUSE_SHA:0:8}" || bad "pause record sha '$s'"
r=$("$PY" -I -B -c '
import json, sys
P = json.load(open(sys.argv[1]))
p = [x for x in P["processes"] if x["group"] == sys.argv[2]]
print("ok" if len(p) == 1 and p[0]["chainRun"] == sys.argv[3] and p[0]["stoppedAtStep"] == int(sys.argv[4]) and p[0]["runDir"] == "chain7-2026-10/" + sys.argv[5] and p[0]["secondChainRun"].split()[0] == sys.argv[6] else "differs: %s" % p)' "$PAUSE" "$GROUP" "$C1" "$K" "$OLD_REL" "$C2" 2>&1)
[ "$r" = ok ] && ok "recovery $C1 from step $K of $OLD_REL; second chain-run $C2 (pause record)" || bad "pause record: $r"
# 21 (v3) no c7run container on this machine except the other group's resume runs of this slot
r=$(docker ps -a --format '{{.Label "c7run"}}' 2>&1 | grep -v -E "^formal-ladder-b2-mbp-$OGROUP-r[12]-" | grep -c . )
[ "$r" = 0 ] && ok "no other c7run container on this machine" || bad "c7run containers other than the $OGROUP resume runs: $r"
# 22 (v3) R2 only: the same group's R1 ended normally (run_end, errors {}, $C1 completed, no R1 process, no HOLD/STOP)
if [ "$RN" = r2 ]; then
  R1D=$EXP/chain7-2026-10/runs/formal-ladder-b$BATCH-$SLOT-$GROUP-r1
  n1=$(pgrep -f -- "workflow.py pilot .*--out $R1D --credential" | wc -l | tr -d ' ')
  r=$("$PY" -I -B -c '
import json, os, sys
d, c = sys.argv[1], sys.argv[2]
E = [json.loads(x) for x in open(os.path.join(d, "events.jsonl")) if x.strip()]
ends = [e for e in E if e.get("event") == "run_end"]
ce = {e.get("chainRun"): e.get("status") for e in E if e.get("event") == "chain_end"}
bad = [x for x in ("HOLD.json", "STOP") if os.path.exists(os.path.join(d, "control", x))]
print("ok" if ends and ends[-1].get("errors") == {} and ce.get(c) == "completed" and not bad else "R1 not normal: run_end %s chain_end %s control %s" % (bool(ends), ce, bad))' "$R1D" "$C1" 2>&1)
  [ "$n1" = 0 ] && [ "$r" = ok ] && ok "R1 ($R1D) ended normally" || bad "R1 not ended normally (processes $n1): $r"
fi
# 16 MBP: baseline file and caffeinate
if [ "$MACHINE" = mbp ]; then pgrep -x caffeinate >/dev/null && ok "caffeinate running" || bad "no caffeinate on the MBP"; fi
CMD=("$PY" -I -B workflow.py pilot --chain w1 --authorization "$AUTH" --out "$OUT" --credential "$CRED")
[ "$RN" = r1 ] && CMD+=(--recover-from "$OLD" --recover-chain-run "$C1" --recover-step "$K" --recovery-class infrastructure --recovery-fix "$FIX")
printf 'cmd (cd %s): ' "$TREE"; printf '%q ' "${CMD[@]}"; echo
[ "$fail" = 0 ] || { echo "checks failed; nothing started"; exit 2; }
if [ "$FLAG" = --check-only ]; then echo "check-only: all checks passed; nothing started"; exit 0; fi
cd "$TREE"
mkdir -p "$LOGD"
T=$(date -u +%FT%TZ)
{ echo "launch_formal_ladder block $BLOCK group $GROUP machine $MACHINE start $T"; echo "path $PATH"; echo "node $(command -v node) $NODEV";
  printf 'cmd '; printf '%q ' "${CMD[@]}"; echo; } > "$LOG"
nohup "${CMD[@]}" >> "$LOG" 2>&1 < /dev/null &
PID=$!
"$PY" -I -B -c '
import json, sys, hashlib
chk = json.loads(sys.argv[9])
rec = {"schema": "formal-ladder launch record/1", "block": sys.argv[1], "group": sys.argv[2], "machine": sys.argv[3], "pid": int(sys.argv[4]),
       "startedUtc": sys.argv[5], "assignmentSha256": sys.argv[6], "authorizationSha256": sys.argv[7], "freezeSha256": sys.argv[8],
       "chainRuns": chk["chainRuns"], "outDir": sys.argv[10], "log": sys.argv[11], "recordPath": sys.argv[12], "checkLaunchAuth": chk}
open(sys.argv[12] + ".tmp", "w").write(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
import os; os.replace(sys.argv[12] + ".tmp", sys.argv[12])
' "$BLOCK" "$GROUP" "$MACHINE" "$PID" "$T" "$ASG_SHA" "$AUTH_SHA" "$FRZ_SHA" "$CHK" "$OUT_REL" "$LOG" "$REC"
echo "launched pid $PID log $LOG record $REC at $T"
if [ "$MACHINE" = mbp ]; then
  "$PY" -I -B "$FL/tools/devset_launch_entry.py" "$REC" || echo "WARN DEVSET_RUNS append failed: run tools/devset_launch_entry.py $REC by hand"
  if [ "$RN" = r1 ]; then  # condition 5: R2 starts by itself after this R1 process exits; check 22 refuses unless R1 ended normally
    SELF="$FL/launch/launch_formal_ladder.v3-resume-final.sh"
    nohup bash -c "while kill -0 $PID 2>/dev/null; do sleep 30; done; echo \"R1 pid $PID gone \$(date -u +%FT%TZ); starting R2 checks\"; bash '$SELF' $GROUP r2" >> "$LOGD/auto-r2-$BLOCK-$GROUP.log" 2>&1 < /dev/null &
    echo "R2 waiter pid $! log $LOGD/auto-r2-$BLOCK-$GROUP.log"
  fi
else
  echo "Mac mini: copy $REC to the MBP (same path) and run there: $PY -I -B $FL/tools/devset_launch_entry.py $REC"
fi
