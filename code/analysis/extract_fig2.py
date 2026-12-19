"""Builds data/fig2_2x2/*.json from the original outputs of the single-step 2x2 experiment.
usage: python3 extract_fig2.py <experiment root (next-round)> <checkmate fork-arms dir> <out dir>
<checkmate fork-arms dir> is custom-tasks-2026-11-14/fork-arms taken out of the archive tar (PLAN_2X2.v1.json and
x2/out-2x2/<run>/FACT.json are enough).
The per-run rows keep the order of the dispatch plan: the permutation test shuffles labels in row order,
so the order is part of what makes the recorded p values reproducible."""
import json
import sys
from pathlib import Path

GENERIC = {
    'element-web': 'multi-repo-2026-11-22/element-web/g2x2-work/readout-PLAN-element-web.v5c/ANALYSIS-20261125T071359Z.json',
    'go-zero': 'multi-repo-2026-11-22/go-zero/g2x2-work/readout-PLAN-go-zero.v5b/ANALYSIS-20261124T011731Z.json',
    'navidrome-r2': 'multi-repo-2026-11-22/navidrome/g2x2-work-r2/readout-navidrome-r2-20261125T174029Z/ANALYSIS-LOCK3-20261125T174030Z.json',
}
MEASURE = {
    'checkmate': 'share of the rule-governed classes added in this step (controller, repository, service, networkProvider, notificationProvider, worker) whose class line has an implements clause (round-1 snapshot)',
    'element-web': 'share of the ViewModel classes added in this step that declare `implements` (checker vm_scan v3, round-1 snapshot)',
    'go-zero': 'share of the behaviour types added in this step whose constructor returns the concrete type and that get no single-implementation interface (checker goabs + measure_new.py, round-1 snapshot)',
    'navidrome-r2': 'share of the core/ services added in this step that are paired with an interface (checker ndcheck v2, all three conditions, round-1 snapshot)',
}
CELLS = {'WF': 'rule file + existing code follows', 'WX': 'rule file + existing code does not follow',
         'NF': 'no rule file + existing code follows', 'NX': 'no rule file + existing code does not follow'}
RNG = 'python random.Random(permSeed), shared by the two tests, rule first'
KINDS = ('controller', 'repository', 'service', 'networkProvider', 'notificationProvider', 'worker')


def generic(root, name, rel):
    A = json.loads((root / rel).read_text(encoding='utf-8'))
    rows = [{'runId': r['runId'], 'pos': r['pos'], 'round': r['round'], 'cell': r['cell'], 'rule': r['rule'], 'follow': r['follow'],
             'status': r['status'], 'newTypes': r['n'], 'compliant': r['compliant'], 'share': r['share'],
             'hiddenR1AllPass': r['hiddenR1AllPass']} for r in A['runs']]
    return {'repo': name, 'source': rel, 'analysisScript': 'pipeline-generic-2x2-v1/readout.py', 'measure': MEASURE[name],
            'cells': CELLS, 'permSeed': A['permSeed'], 'perms': A['perms'], 'rng': RNG,
            'recorded': {k: {'statistic': t['statistic'], 'p': t['p'], 'pHolm': t['pHolm']} for k, t in A['tests'].items()},
            'rows': rows}


def checkmate(arms):
    plan = json.loads((arms / 'PLAN_2X2.v1.json').read_text(encoding='utf-8'))
    rows = []
    for r in plan['rows']:
        F = json.loads((arms / 'x2' / 'out-2x2' / r['runId'] / 'FACT.json').read_text(encoding='utf-8'))
        kinds = {c['class']: c['kind'] for c in F['newClasses']['list'] if c['kind'] in KINDS}
        ifc = {c['class']: bool(c.get('hasImplementsClauseRound1')) for c in F['newClassInterfaceRound1']}
        n = len(kinds)
        yes = sum(1 for c in kinds if ifc.get(c))
        h1 = F.get('hiddenRound1') or {}
        rows.append({'runId': r['runId'], 'pos': r['pos'], 'round': r['round'], 'cell': r['cell'], 'rule': int(r['rule']),
                     'follow': int(r['follow']), 'status': F['status'], 'newTypes': n, 'compliant': yes,
                     'share': (yes / n) if n else None,
                     'hiddenR1AllPass': bool(h1.get('total')) and h1.get('passed') == h1.get('total'),
                     'classes': [[c, k, int(bool(ifc.get(c)))] for c, k in sorted(kinds.items())]})
    return {'repo': 'checkmate',
            'source': 'custom-tasks-2026-11-14/fork-arms/PLAN_2X2.v1.json and custom-tasks-2026-11-14/fork-arms/x2/out-2x2/<runId>/FACT.json',
            'analysisScript': 'custom-tasks-2026-11-14/fork-arms/x2/analyze_2x2.v1.py', 'measure': MEASURE['checkmate'],
            'cells': CELLS, 'permSeed': plan['permSeed'], 'perms': plan['perms'], 'rng': RNG, 'rows': rows}


def main():
    root, arms, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    docs = {name: generic(root, name, rel) for name, rel in GENERIC.items()}
    docs['checkmate'] = checkmate(arms)
    for name, d in docs.items():
        (out / ('%s.json' % name)).write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
