"""Generate PLAN_ANCHOR3.v1.json for Plan 4 (Checkmate ShareLink Anchor Minimum-Dose Experiment).
20 rounds x 2 cells (WX0 vs WXA3) = 40 runs, randomized within each round.
Seeds are generated from OS entropy (secrets). Never overwrites an existing plan.
Usage: python3 -I -B make_plan_anchor3.v1.py
"""
import json
import random
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent
out = ROOT / 'PLAN_ANCHOR3.v1.json'
if out.exists():
    raise SystemExit('exists %s' % out)

FA = 'next-round/custom-tasks-2026-11-14/fork-arms'
AN = 'next-round/anchor-checkmate-2026-11-29'

CELLS = {
    'WX0': {
        'anchor': 0,
        'rule': 1,
        'follow': 0,
        'start': 'S3',
        'chainRun': 'c9-A0-S3-3',
        'originDir': FA + '/pre/out/step12-NOIFACE12',
        'label': 'control arm WX-0: rule file present + none of the 61 governed classes in the repository follow the rule (0 anchors restored)',
    },
    'WXA3': {
        'anchor': 1,
        'rule': 1,
        'follow': 0,
        'start': 'S3',
        'chainRun': 'c9-A0-S3-3',
        'originDir': AN + '/pre/out/step12-ANCHOR3',
        'label': 'treatment arm WX-A3: rule file present + only the Top-3 most-read anchor classes restored (MongoMonitorsRepository, MonitorService, ApiTokenController), the other 58 classes do not follow the rule',
    },
}

order_seed = secrets.randbelow(2 ** 31 - 1) + 1
perm_seed = secrets.randbelow(2 ** 31 - 1) + 1
rng = random.Random(order_seed)
rows, pos = [], 0
for rnd in range(1, 21):
    cells = ['WX0', 'WXA3']
    rng.shuffle(cells)
    for c in cells:
        pos += 1
        rid = 'formal-smallpilot-%d' % (400 + pos)  # 401..440 (unused range, compatible with r3f)
        e = CELLS[c]
        rows.append({
            'pos': pos,
            'round': rnd,
            'runId': rid,
            'cell': c,
            'anchor': e['anchor'],
            'rule': e['rule'],
            'follow': e['follow'],
            'start': e['start'],
            'stopStep': 13,
            'chainRun': e['chainRun'],
            'originDir': e['originDir'],
            'sourceDir': AN + '/src/' + rid,
            'tree': 'next-round/pipeline-c12-o4-luna161-anchor3',
        })

plan = {
    'schema': 'anchor3-plan/1',
    'design': 'next-round/external-review-2026-11-29/neon-plans-orca/PLAN_4_ANCHOR.md',
    'anchors': [
        {'role': 'repository', 'file': 'server/src/domain/monitors/monitor.repository.mongo.ts', 'class': 'MongoMonitorsRepository', 'wxReadBefore': '20/20'},
        {'role': 'service', 'file': 'server/src/domain/monitors/monitor.service.ts', 'class': 'MonitorService', 'wxReadBefore': '11/20'},
        {'role': 'controller', 'file': 'server/src/api/controllers/apiTokenController.ts', 'class': 'ApiTokenController', 'wxReadBefore': '11/20'},
    ],
    'orderSeed': order_seed,
    'permSeed': perm_seed,
    'perms': 10000,
    'runs': len(rows),
    'cells': CELLS,
    'mainMetric1_exogenous': 'per run (fixed denominator N=20): 1 if step creates >=1 rule-R class AND all created rule-R classes have implements in round 1; 0 otherwise',
    'mainMetric2_share': 'per run (comparable to 2x2): share of new rule-R classes with implements in round 1 (0 if no rule-R class created, plus legacy non-empty denominator reported)',
    'mainTest': 'stratified permutation test by round (20 strata, 1 vs 1 per round), 10000 permutations, two-sided, Holm over Main Metric 1 and Main Metric 2 at alpha=0.05',
    'rows': rows,
}
out.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + '\n')
print(json.dumps({'plan': str(out), 'runs': len(rows), 'orderSeed': order_seed, 'permSeed': perm_seed, 'first8': [r['cell'] for r in rows[:8]]}, indent=2))
