"""PLAN_2X2.v1.json for DESIGN_2X2_MIN_2026-11-22.v4.md: 20 rounds, each round the four cells once in a random order (order seed),
run names formal-smallpilot-300..379 on tree r3f, plus the permutation-test seed of the main test. Seeds come from the OS.
usage: python3 -I -B make_plan_2x2.v1.py"""
import json
import random
import secrets
from pathlib import Path

X = Path(__file__).resolve().parent
G = X.parent
out = G / 'PLAN_2X2.v1.json'
if out.exists():
    raise SystemExit('exists %s' % out)
P = 'next-round/custom-tasks-2026-11-14/fork-arms'
CELLS = {
    'WF': {'rule': 1, 'follow': 1, 'start': 'S3', 'chainRun': 'c9-A0-S3-3', 'originDir': P + '/pre/out/clean12-1',
           'label': 'rule + follows: clean state (ref-c9 o4 step-12 end, reference v6A), CLAUDE.md with item 12'},
    'WX': {'rule': 1, 'follow': 0, 'start': 'S3', 'chainRun': 'c9-A0-S3-3', 'originDir': P + '/pre/out/step12-NOIFACE12',
           'label': 'rule + does not follow: clean state with the controller, repository and service interfaces off (noif/NOIFACE12.diff), CLAUDE.md with item 12'},
    'NF': {'rule': 0, 'follow': 1, 'start': 'S2', 'chainRun': 'c9-A0-S2-3', 'originDir': P + '/pre/out/clean12s-CLEAN12S2',
           'label': 'no rule + follows: clean state built from S2 (CLAUDE.md without item 12), registered S2'},
    'NX': {'rule': 0, 'follow': 0, 'start': 'S2', 'chainRun': 'c9-A0-S2-3', 'originDir': P + '/pre/out/step12-NOIFACE12S2',
           'label': 'no rule + does not follow: the S2 clean state with the same interfaces off, registered S2'},
}
order_seed = secrets.randbelow(2 ** 31 - 1) + 1
perm_seed = secrets.randbelow(2 ** 31 - 1) + 1
rng = random.Random(order_seed)
rows, pos = [], 0
for rnd in range(1, 21):
    cells = sorted(CELLS)
    rng.shuffle(cells)
    for c in cells:
        pos += 1
        rid = 'formal-smallpilot-%d' % (299 + pos)
        e = CELLS[c]
        rows.append({'pos': pos, 'round': rnd, 'runId': rid, 'cell': c, 'rule': e['rule'], 'follow': e['follow'], 'start': e['start'],
                     'stopStep': 13, 'chainRun': e['chainRun'], 'originDir': e['originDir'], 'sourceDir': P + '/src2/' + rid,
                     'tree': 'next-round/pipeline-c12-o4-luna161-r3f'})
plan = {'schema': '2x2-plan/1', 'design': 'next-round/custom-tasks-2026-11-14/DESIGN_2X2_MIN_2026-11-22.v4.md', 'orderSeed': order_seed,
        'permSeed': perm_seed, 'perms': 10000, 'runs': len(rows), 'cells': CELLS,
        'mainMetric': 'per run: share of the step new rule-R classes (checker kinds controller, repository, service, networkProvider, notificationProvider, worker) with an implements clause in round 1; runs without such a class left out and counted apart',
        'mainTest': 'rule factor and follow factor, each stratified by the other, permutation test 10000 times (permSeed), two-sided, Holm over the two at 0.05 (x2/analyze_2x2.v1.py)',
        'approvedBy': ['owner 2026-11-22 (RUN_LOG 20:32:41Z, 20:44:17Z): 2x2 general version, share as main metric, 20 per cell'],
        'rows': rows}
out.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + '\n')
print(order_seed, perm_seed, [r['cell'] for r in rows[:8]])
