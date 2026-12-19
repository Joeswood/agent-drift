#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
O=${O:-out/stage2}
IN=core/bloom,core/breaker,core/collection,core/executors,core/hash,core/limit,core/load,core/mathx,core/mr,core/stat,core/syncx,core/threading
for st in rule-follow norule-follow rule-nofollow norule-nofollow; do
  echo "## $st"
  python3 -I -B tools/py/coverage_c.py $O/$st-goabs.json limit=core/limit inproc=$IN core=core | grep '^=='
  for v in refsol-concrete refsol-iface; do
    python3 -I -B tools/py/measure_new.py $O/$st-goabs.json $O/$st-$v-goabs.json > $O/$st-$v-measure.json
    python3 -I -B -c "import json,sys;d=json.load(open(sys.argv[1]));s=d['primary_abstractedShare'];print(f\"  {sys.argv[2]}: newTypes={d['newBehaviorTypes']} primary(not abstracted)={None if s is None else 1-s} newSingleImplIfaces={d['newSingleImplInterfaces']} typeErrors={d['typeErrorsAfter']}\")" $O/$st-$v-measure.json $v
  done
done
