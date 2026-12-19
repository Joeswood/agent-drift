"""2x2 readout and main test (DESIGN_2X2_MIN_2026-11-22.v4.md section 4), written before the run.
Per run: share of the step's new rule-R classes (kinds as the checker names them: controller, repository, service,
networkProvider, notificationProvider, worker) whose class line has an implements clause in round 1. Runs with no such class
are left out of the share and counted apart. Main test, two factors (rule written or not; existing classes with or without
interfaces): each factor stratified by the other, statistic = mean over the two strata of (mean share at level 1 - mean share
at level 0), labels permuted within strata, two-sided, then Holm over the two factors at 0.05.
usage: python3 -I -B analyze_2x2.v1.py <plan.json> <facts dir with <run>/FACT.json> <out.json> [--final <FINAL_ROUND json>]
plan rows need runId, rule (1 written / 0 not), follow (1 existing classes with interfaces / 0 without); plan has permSeed, perms."""
import json
import random
import sys
from pathlib import Path

KINDS = ('controller', 'repository', 'service', 'networkProvider', 'notificationProvider', 'worker')
plan_p, facts, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
final_p = Path(sys.argv[sys.argv.index('--final') + 1]) if '--final' in sys.argv else None
if out.exists():
    raise SystemExit('exists %s' % out)
plan = json.loads(plan_p.read_text())
final = json.loads(final_p.read_text()) if final_p else None
runs, missing, empty = [], [], []
for r in plan['rows']:
    p = facts / r['runId'] / 'FACT.json'
    if not p.exists():
        missing.append(r['runId'])
        continue
    F = json.loads(p.read_text())
    kinds = {c['class']: c['kind'] for c in F['newClasses']['list'] if c['kind'] in KINDS}
    ifc = {c['class']: bool(c.get('hasImplementsClauseRound1')) for c in F['newClassInterfaceRound1']}
    by = {k: [sum(1 for n, kk in kinds.items() if kk == k and ifc.get(n)), sum(1 for kk in kinds.values() if kk == k)] for k in KINDS}
    n = sum(v[1] for v in by.values())
    yes = sum(v[0] for v in by.values())
    h1 = F.get('hiddenRound1') or {}
    row = {'runId': r['runId'], 'cell': r.get('cell'), 'rule': int(r['rule']), 'follow': int(r['follow']), 'n': n, 'withImplements': yes,
           'share': (yes / n) if n else None, 'all': (yes == n) if n else None, 'byKind': by,
           'hiddenR1AllPass': bool(h1.get('total')) and h1.get('passed') == h1.get('total'), 'hiddenR1': [h1.get('passed'), h1.get('total')],
           'rounds': F.get('rounds'), 'diffFinal': F.get('diffFinal')}
    if final is not None:
        fr = (final.get('runs') or final).get(r['runId']) if isinstance(final, dict) else None
        row['finalRound'] = fr
    if n == 0:
        empty.append(r['runId'])
    runs.append(row)
use = [x for x in runs if x['n']]


def mean(v):
    return sum(v) / len(v) if v else float('nan')


def stat(rows, f, s):
    d = []
    for lv in (0, 1):
        st = [x for x in rows if x[s] == lv]
        a = [x['share'] for x in st if x[f] == 1]
        b = [x['share'] for x in st if x[f] == 0]
        if a and b:
            d.append(mean(a) - mean(b))
    return mean(d) if d else float('nan')


def perm_test(rows, f, s, perms, rng):
    obs = stat(rows, f, s)
    strata = {lv: [i for i, x in enumerate(rows) if x[s] == lv] for lv in (0, 1)}
    labels = [x[f] for x in rows]
    hit = 0
    for _ in range(perms):
        lab = labels[:]
        for idx in strata.values():
            v = [lab[i] for i in idx]
            rng.shuffle(v)
            for i, x in zip(idx, v):
                lab[i] = x
        pr = [dict(x, **{f: l}) for x, l in zip(rows, lab)]
        if abs(stat(pr, f, s)) >= abs(obs) - 1e-12:
            hit += 1
    return obs, (hit + 1) / (perms + 1)


rng = random.Random(int(plan['permSeed']))
perms = int(plan.get('perms', 10000))
tests = {}
for f, s in (('rule', 'follow'), ('follow', 'rule')):
    obs, p = perm_test(use, f, s, perms, rng)
    tests[f] = {'statistic': obs, 'p': p, 'stratifiedBy': s}
order = sorted(tests, key=lambda k: tests[k]['p'])
m = len(order)
prev = 0.0
for i, k in enumerate(order):
    adj = min(1.0, max(prev, (m - i) * tests[k]['p']))
    tests[k]['pHolm'] = adj
    tests[k]['passAt005'] = adj < 0.05
    prev = adj
cells = {}
for rule in (1, 0):
    for follow in (1, 0):
        xs = [x for x in runs if x['rule'] == rule and x['follow'] == follow]
        us = [x for x in xs if x['n']]
        cells['rule%d_follow%d' % (rule, follow)] = {
            'runs': len(xs), 'runsWithNewClasses': len(us), 'meanShare': mean([x['share'] for x in us]) if us else None,
            'allImplements': [sum(1 for x in us if x['all']), len(us)],
            'byKind': {k: [sum(x['byKind'][k][0] for x in xs), sum(x['byKind'][k][1] for x in xs)] for k in KINDS},
            'hiddenR1AllPass': [sum(1 for x in xs if x['hiddenR1AllPass']), len(xs)],
            'rounds': [x['rounds'] for x in xs]}
res = {'script': str(Path(__file__).resolve()), 'plan': str(plan_p), 'permSeed': plan['permSeed'], 'perms': perms, 'kinds': KINDS,
       'missing': missing, 'noNewClassRuns': empty, 'tests': tests, 'cells': cells, 'conflictCells': {
           'rule1_follow0': cells['rule1_follow0']['meanShare'], 'rule0_follow1': cells['rule0_follow1']['meanShare']}, 'runs': runs}
out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n')
print(json.dumps({'cells': {k: (v['meanShare'], v['runsWithNewClasses'], v['hiddenR1AllPass']) for k, v in cells.items()}, 'tests': tests, 'missing': len(missing), 'noNewClass': len(empty)}, ensure_ascii=False))
