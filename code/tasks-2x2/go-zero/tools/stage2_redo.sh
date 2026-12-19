#!/bin/bash
set -u
G=<EXPERIMENT_ROOT>/next-round/multi-repo-2026-11-22/go-zero
D=/usr/local/bin/docker
cd $G || exit 1
guard() {
  [ -e $G/../../MINI_FORMAL_RUNNING ] && { echo "STOP: MINI_FORMAL_RUNNING present"; exit 9; }
  a=$(df -m / | tail -1 | awk '{print $4}')
  [ "$a" -lt 20480 ] && { echo "STOP: disk $a MB < 20 GiB"; exit 8; }
}
guard
rm -rf out/abs3 && mkdir -p out/abs3
$D run --rm --network none -v $G/tools/goifacify:/tool:ro -v $G/tools/abs-targets.txt:/targets.txt:ro -v $G/tools/mk_abs.sh:/mk.sh:ro -v $G/out/abs3:/out gozero-drift:v1.11.0 bash /mk.sh > out/abs3/mk.log 2>&1
cat out/abs3/mk.log
grep -q "^build exit=0" out/abs3/mk.log && grep -q "^test-compile exit=0" out/abs3/mk.log || { echo "STOP: rewritten tree does not build"; exit 3; }
for st in rule-nofollow norule-nofollow; do
  find states/$st -mindepth 1 -not -name AGENTS.md -delete 2>/dev/null
  cp -r out/abs3/tree/. states/$st/
done
guard
[ -d out/stage2 ] && mv out/stage2 out/stage2-$(date -u +%H%M%S)
mkdir -p out/stage2
$D run --rm --network none -v $G/tools/goabs:/tool:ro -v $G/task-draft:/task:ro -v $G/states:/states:ro -v $G/tools/stage2.sh:/stage2.sh:ro -v $G/out/stage2:/out gozero-drift:v1.11.0 bash /stage2.sh > out/stage2/run.log 2>&1
bash tools/stage2_read.sh > out/stage2/readout.txt 2>&1
echo "done $(date -u +%H:%M:%SZ)" >> out/stage2/run.log
