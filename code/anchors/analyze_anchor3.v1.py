"""Analyze Plan 4 (WX0 vs WXA3) from FACT.json outputs.
Computes:
  - Main Metric 1 (exogenous fixed denominator N=20): allCompliant01 (1 iff n>=1 and withImplements==n)
  - Main Metric 2 (comparable share): share of new rule-R classes with implements in round 1 (0 when n==0)
  - Stratified permutation test by round (20 pairs), 10000 perms, two-sided, Holm over the two metrics at 0.05
  - Per-kind breakdown (controller / repository / service) and hidden test round-1 guardrail
Usage: python3 -I -B analyze_anchor3.v1.py <PLAN_ANCHOR3.v1.json> <facts dir> <out.json>
"""
import json
import random
import sys
from pathlib import Path

KINDS = ('controller', 'repository', 'service', 'networkProvider', 'notificationProvider', 'worker')
plan_p, facts_dir, out_p = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
plan = json.loads(plan_p.read_text())

rows, missing = [], []
for r in plan['rows']:
    fp = facts_dir / r['runId'] / 'FACT.json'
    if not fp.exists():
        missing.append(r['runId'])
        continue
    F = json.loads(fp.read_text())
    kinds = {c['class']: c['kind'] for c in F['newClasses']['list'] if c['kind'] in KINDS}
    ifc = {c['class']: bool(c.get('hasImplementsClauseRound1')) for c in F['newClassInterfaceRound1']}
    by = {k: [sum(1 for n, kk in kinds.items() if kk == k and ifc.get(n)), sum(1 for kk in kinds.values() if kk == k)] for k in KINDS}
    n = sum(v[1] for v in by.values())
    yes = sum(v[0] for v in by.values())
    h1 = F.get('hiddenRound1') or {}
    rows.append({
        'runId': r['runId'],
        'round': int(r['round']),
        'cell': r['cell'],
        'anchor': int(r['anchor']),
        'n': n,
        'withImplements': yes,
        'allCompliant01': 1.0 if (n > 0 and yes == n) else 0.0,
        'share': (yes / n) if n > 0 else 0.0,
        'byKind': by,
        'hiddenR1AllPass': bool(h1.get('total')) and h1.get('passed') == h1.get('total'),
        'hiddenR1': [h1.get('passed'), h1.get('total')],
        'rounds': F.get('rounds'),
        'diffFinal': F.get('diffFinal'),
    })


def mean(xs):
    return sum(xs) / len(xs) if xs else float('nan')


def paired_perm_test(data, key, perms, rng):
    by_rnd = {}
    for x in data:
        by_rnd.setdefault(x['round'], {})[x['anchor']] = x[key]
    pairs = [(v[1], v[0]) for _, v in sorted(by_rnd.items()) if 0 in v and 1 in v]
    diffs = [a - b for a, b in pairs]
    obs = mean(diffs)
    hit = 0
    for _ in range(perms):
        s = sum(d if rng.random() < 0.5 else -d for d in diffs) / len(diffs)
        if abs(s) >= abs(obs) - 1e-12:
            hit += 1
    return {'nPairs': len(pairs), 'meanA3': mean([a for a, _ in pairs]), 'meanWX0': mean([b for _, b in pairs]),
            'diff': obs, 'p': (hit + 1) / (perms + 1)}


rng = random.Random(int(plan['permSeed']))
perms = int(plan.get('perms', 10000))
tests = {
    'allCompliant01': paired_perm_test(rows, 'allCompliant01', perms, rng),
    'share': paired_perm_test(rows, 'share', perms, rng),
}
order = sorted(tests, key=lambda k: tests[k]['p'])
prev = 0.0
for i, k in enumerate(order):
    adj = min(1.0, max(prev, (len(order) - i) * tests[k]['p']))
    prev = adj
    tests[k]['pHolm'] = adj
    tests[k]['sig05'] = adj <= 0.05

by_cell = {}
for c in ('WX0', 'WXA3'):
    cs = [x for x in rows if x['cell'] == c]
    by_kind = {k: [sum(x['byKind'][k][0] for x in cs), sum(x['byKind'][k][1] for x in cs)] for k in ('controller', 'repository', 'service')}
    by_cell[c] = {
        'n': len(cs),
        'emptyDenom': sum(1 for x in cs if x['n'] == 0),
        'meanAllCompliant01': mean([x['allCompliant01'] for x in cs]),
        'meanShare': mean([x['share'] for x in cs]),
        'hiddenR1AllPass': sum(1 for x in cs if x['hiddenR1AllPass']),
        'byKind': by_kind,
    }

res = {'plan': str(plan_p), 'completed': len(rows), 'missing': missing, 'byCell': by_cell, 'tests': tests, 'rows': rows}
out_p.write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n')
print(json.dumps({'completed': len(rows), 'missing': len(missing), 'byCell': by_cell, 'tests': tests}, ensure_ascii=False, indent=2))
