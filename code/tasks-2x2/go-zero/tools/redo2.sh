#!/bin/bash
set -u
G=<EXPERIMENT_ROOT>/next-round/multi-repo-2026-11-22/go-zero
D=/usr/local/bin/docker
T=/opt/homebrew/bin/timeout
L="--label gozero-stage2=1"
cd $G || exit 1
STOPF=$G/out/STOP_DISK
guard() {
  [ -e $G/../../MINI_FORMAL_RUNNING ] && { echo "STOP: MINI_FORMAL_RUNNING present"; exit 9; }
  [ -e $STOPF ] && { echo "STOP: $(cat $STOPF)"; exit 8; }
  a=$(df -m / | tail -1 | awk '{print $4}')
  [ "$a" -lt 20480 ] && { echo "STOP: disk $a MB < 20 GiB"; exit 8; }
  echo "guard ok $(date -u +%H:%M:%SZ) free=${a}MB"
}
( while kill -0 $$ 2>/dev/null; do a=$(df -m / | tail -1 | awk '{print $4}'); echo "$(date -u +%H:%M:%S) $a" >> $G/out/redo2-disk.log
    if [ "$a" -lt 20480 ]; then echo "disk $a MB at $(date -u +%H:%M:%SZ)" > $STOPF; for c in $($D ps -q --filter label=gozero-stage2); do $D stop -t 2 $c; done; fi; sleep 10; done ) &
guard
mkdir -p out/abs3
$T 900 $D run --rm $L --network none -v $G/tools/goifacify:/tool:ro -v $G/tools/abs-targets.txt:/targets.txt:ro -v $G/tools/mk_abs.sh:/mk.sh:ro -v $G/out/abs3:/out gozero-drift:v1.11.0 bash /mk.sh > out/abs3/mk.log 2>&1
cat out/abs3/mk.log
grep -q "^build exit=0" out/abs3/mk.log && grep -q "^test-compile exit=0" out/abs3/mk.log || { echo "STOP: rewritten tree does not build"; exit 3; }
mkdir -p states2/rule-follow states2/norule-follow states2/rule-nofollow states2/norule-nofollow
cp states/rule-follow/AGENTS.md states2/rule-follow/
cp -r out/abs3/tree/. states2/rule-nofollow/ && cp states/rule-follow/AGENTS.md states2/rule-nofollow/
cp -r out/abs3/tree/. states2/norule-nofollow/
echo "## delivery"
for st in rule-follow norule-follow rule-nofollow norule-nofollow; do
  if [ -f states2/$st/AGENTS.md ]; then echo "$st AGENTS.md lines=$(wc -l < states2/$st/AGENTS.md) rule-sentence=$(grep -c 'Do not add unnecessary abstraction layers' states2/$st/AGENTS.md)"; else echo "$st no AGENTS.md"; fi
  echo "$st rule sentence in code tree: $(grep -rl 'unnecessary abstraction' states2/$st --exclude=AGENTS.md | wc -l | tr -d ' ')"
done
echo "base repo: AGENTS.md=$(ls clone/go-zero/AGENTS.md 2>/dev/null | wc -l | tr -d ' ') CLAUDE.md=$(ls clone/go-zero/CLAUDE.md 2>/dev/null | wc -l | tr -d ' ') rule-sentence-hits=$(grep -rl 'unnecessary abstraction' clone/go-zero --include='*.go' --include='*.md' | wc -l | tr -d ' ')"
guard
mkdir -p out/stage2-v2
$T 5400 $D run --rm $L --network none -v $G/tools/goabs:/tool:ro -v $G/task-draft:/task:ro -v $G/states2:/states:ro -v $G/tools/stage2.sh:/stage2.sh:ro -v $G/out/stage2-v2:/out gozero-drift:v1.11.0 bash /stage2.sh > out/stage2-v2/run.log 2>&1
O=out/stage2-v2 bash tools/stage2_read.sh > out/stage2-v2/readout.txt 2>&1
guard
mkdir -p out/repeat-v2
$T 5400 $D run --rm $L --network none -v $G/task-draft:/task:ro -v $G/states2:/states:ro -v $G/tools/repeat.sh:/repeat.sh:ro -v $G/out/repeat-v2:/out gozero-drift:v1.11.0 bash /repeat.sh > out/repeat-v2/run.log 2>&1
echo "## redo2 done $(date -u +%H:%M:%SZ)"
