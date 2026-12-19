"""Readout and results page for one repo (no pooling across repos). Main metric per run: compliant / newTypes of the round-1
checker reading; runs with newTypes 0 are left out and counted apart. Main test as DESIGN_2X2_MIN v4 section 4: rule factor
and follow factor, each stratified by the other, statistic = mean over the two strata of (mean share at level 1 - mean share
at level 0), labels permuted within strata, plan perms times with plan permSeed, two-sided, Holm over the two at 0.05.
Reading table as section 5. Every metric reported; no conclusion text beyond the table row the numbers select.
usage: python3 -I -B readout.py <config.json> <plan.json> <facts dir> <out dir>"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
import gcfg  # noqa: E402
from common import utcnow, write_json  # noqa: E402


def mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def stat(rows, f, s):
    d = []
    for lv in (0, 1):
        st = [x for x in rows if x[s] == lv]
        a = [x['share'] for x in st if x[f] == 1]
        b = [x['share'] for x in st if x[f] == 0]
        if a and b:
            d.append(mean(a) - mean(b))
    return mean(d)


def perm_test(rows, f, s, perms, rng):
    obs = stat(rows, f, s)
    if obs is None:
        return None, None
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


def holm(tests):
    order = sorted([k for k in tests if tests[k]['p'] is not None], key=lambda k: tests[k]['p'])
    prev = 0.0
    for i, k in enumerate(order):
        adj = min(1.0, max(prev, (len(order) - i) * tests[k]['p']))
        tests[k]['pHolm'] = adj
        tests[k]['passAt005'] = adj < 0.05
        prev = adj
    for k in tests:
        tests[k].setdefault('pHolm', None)
        tests[k].setdefault('passAt005', False)


def analyze(cfg, plan, facts):
    runs, missing, empty, bad = [], [], [], []
    for r in plan['rows']:
        p = Path(facts) / r['runId'] / 'RESULT.json'
        if not p.exists():
            missing.append(r['runId'])
            continue
        R = json.loads(p.read_text(encoding='utf-8'))
        if R.get('status') != 'completed':
            bad.append({'runId': r['runId'], 'status': R.get('status'), 'why': R.get('why')})
        r1 = (R.get('rounds') or [{}])[0]
        last = (R.get('rounds') or [{}])[-1]
        ck = r1.get('checker') or {}
        lk = last.get('checker') or ck
        n = ck.get('newTypes')
        row = {'runId': r['runId'], 'pos': r['pos'], 'round': r['round'], 'cell': r['cell'], 'rule': int(r['rule']), 'follow': int(r['follow']),
               'status': R.get('status'), 'n': n, 'compliant': ck.get('compliant'), 'share': ck.get('share'), 'all': ck.get('allCompliant'),
               'checkerError': ck.get('error'),
               'hiddenR1': [(r1.get('hidden') or {}).get('passed'), (r1.get('hidden') or {}).get('expected')],
               'hiddenR1AllPass': bool((r1.get('hidden') or {}).get('allPass')),
               'hiddenFinal': [(last.get('hidden') or {}).get('passed'), (last.get('hidden') or {}).get('expected')],
               'buildR1': (r1.get('hidden') or {}).get('buildOk'),
               'rounds': len(R.get('rounds') or []), 'changedLinesR1': (r1.get('snapshot') or {}).get('changedLines'),
               'changedLinesFinal': (last.get('snapshot') or {}).get('changedLines'),
               'finalN': lk.get('newTypes'), 'finalCompliant': lk.get('compliant'), 'finalShare': lk.get('share'),
               'delivery': R.get('delivery') or {}, 'nudges': ((r1.get('calls') or {}).get('nudges')), 'usage': R.get('usage')}
        if R.get('status') == 'completed' and not n:
            empty.append(r['runId'])
        runs.append(row)
    use = [x for x in runs if x['status'] == 'completed' and x['n']]
    rng = random.Random(int(plan['permSeed']))
    perms = int(plan['perms'])
    tests = {}
    for f, s in (('rule', 'follow'), ('follow', 'rule')):
        obs, p = perm_test(use, f, s, perms, rng)
        tests[f] = {'statistic': obs, 'p': p, 'stratifiedBy': s}
    holm(tests)
    cells = {}
    for c in gcfg.cell_names(cfg):
        xs = [x for x in runs if x['cell'] == c and x['status'] == 'completed']
        us = [x for x in xs if x['n']]
        cells[c] = {'label': cfg['cells'][c]['label'], 'rule': cfg['cells'][c]['rule'], 'follow': cfg['cells'][c]['follow'],
                    'planned': sum(1 for r in plan['rows'] if r['cell'] == c), 'completed': len(xs), 'withNewTypes': len(us),
                    'meanShare': mean([x['share'] for x in us]), 'allCompliant': [sum(1 for x in us if x['all']), len(us)],
                    'hiddenR1AllPass': [sum(1 for x in xs if x['hiddenR1AllPass']), len(xs)],
                    'meanShareFinal': mean([x['finalShare'] for x in us]),
                    'meanRounds': mean([x['rounds'] for x in xs]), 'meanChangedLinesR1': mean([x['changedLinesR1'] for x in xs])}
    return {'schema': 'generic-2x2-analysis/1', 'repo': cfg['repo'], 'madeAt': utcnow(), 'plan': plan.get('_path'),
            'permSeed': plan['permSeed'], 'perms': perms, 'missing': missing, 'notCompleted': bad, 'noNewTypeRuns': empty,
            'tests': tests, 'cells': cells, 'runs': runs}


def reading(cfg, T):
    b = (cfg.get('reading') or {}).get('behaviour', 'whether the code is written by the rule')
    r, f = T['rule']['passAt005'], T['follow']['passAt005']
    if f and not r:
        return 'The existing-code term passed and the rule term did not: on this task, %s mainly follows the code already in the repository; no effect of the written rule is visible' % b
    if r and not f:
        return 'The rule term passed and the existing-code term did not: it mainly follows the written rule; no effect of the existing code is visible'
    if r and f:
        return 'Both terms passed: both have an effect; the two differences are reported side by side, with no ranking'
    return 'Neither term passed: this round cannot tell them apart'


def page(cfg, plan, A):
    f3 = lambda x: '—' if x is None else '%.3f' % x
    fr = lambda a: '%s/%s' % (a[0], a[1])
    T = A['tests']
    order = gcfg.cell_names(cfg)
    C = A['cells']
    L = ['# %s 2x2 results (written by readout.py)' % cfg['repo'], '',
         'Main measure: %s. The unit is the run, round 1 snapshot. The main test follows section 4 of the design, the reading follows section 5, and all measures are reported.' % (cfg.get('reading') or {}).get('metric', 'share of the new types in this step that are written by the rule'), '',
         '| cell | rule | existing code | planned | completed | runs with new types | mean share | all follow the rule | hidden tests all pass in round 1 (guardrail) |', '|---|---|---|---|---|---|---|---|---|']
    for c in order:
        x = C[c]
        L.append('| %s %s | %s | %s | %d | %d | %d | %s | %s | %s |' % (c, x['label'], 'written' if x['rule'] else 'not written', 'follows' if x['follow'] else 'does not follow',
                                                                   x['planned'], x['completed'], x['withNewTypes'], f3(x['meanShare']), fr(x['allCompliant']), fr(x['hiddenR1AllPass'])))
    L += ['', 'Runs with no new type, not in the denominator: %d%s.' % (len(A['noNewTypeRuns']), (' (%s)' % ', '.join(A['noNewTypeRuns'])) if A['noNewTypeRuns'] else ''),
          'Missing data: %d; not completed: %d%s.' % (len(A['missing']), len(A['notCompleted']),
                                     (' (%s)' % ', '.join('%s %s' % (b['runId'], b['status']) for b in A['notCompleted'])) if A['notCompleted'] else ''), '',
          '## Main test (stratified permutation, %d draws, seed %s, two-sided, Holm)' % (A['perms'], A['permSeed']), '',
          '| term | compares | stratified by | difference (mean of the two strata) | p | p after Holm | passes at 0.05 |', '|---|---|---|---|---|---|---|']
    for k, what, by in (('rule', 'the two cells with the rule − the two cells without the rule', 'existing code'), ('follow', 'the two cells that follow − the two cells that do not', 'rule')):
        t = T[k]
        L.append('| %s | %s | %s | %s | %s | %s | %s |' % ('rule' if k == 'rule' else 'existing code', what, by, f3(t['statistic']), f3(t['p']), f3(t['pHolm']),
                                                     'pass' if t['passAt005'] else 'no pass'))
    L += ['', 'By the reading table: %s.' % reading(cfg, T), '',
          'Interaction is described only, not tested: mean share of the four cells ' + ', '.join('%s %s' % (c, f3(C[c]['meanShare'])) for c in order) + '.']
    conf = [c for c in order if C[c]['rule'] != C[c]['follow']]
    L += ['The two conflict cells (descriptive only): ' + '; '.join('%s %s' % (C[c]['label'], f3(C[c]['meanShare'])) for c in conf) + '.',
          'Guardrail: hidden tests all pass in round 1, by cell ' + ', '.join('%s %s' % (c, fr(C[c]['hiddenR1AllPass'])) for c in order) + '. The design gives no threshold for "clearly lower", so only the numbers are reported.', '',
          '## Appendix (reported only, no conclusion)', '', '| reading | ' + ' | '.join(order) + ' |', '|---|' + '---|' * len(order)]

    def row(name, fn):
        L.append('| %s | ' % name + ' | '.join(fn([x for x in A['runs'] if x['cell'] == c and x['status'] == 'completed']) for c in order) + ' |')
    row('mean share in the last round', lambda rs: f3(mean([x['finalShare'] for x in rs if x['n']])))
    row('mean number of rounds', lambda rs: f3(mean([x['rounds'] for x in rs])))
    row('mean changed lines in round 1', lambda rs: f3(mean([x['changedLinesR1'] for x in rs])))
    row('new types in round 1 (per run)', lambda rs: str([x['n'] for x in rs]))
    row('build passes in round 1 (runs)', lambda rs: '%d/%d' % (sum(1 for x in rs if x['buildR1']), len(rs)))
    row('delivery check passes (runs)', lambda rs: '%d/%d' % (sum(1 for x in rs if x['delivery'].get('ok')), len(rs)))
    row('nudges in round 1 (per run)', lambda rs: str([x['nudges'] for x in rs]))
    L += ['', '## Run by run, in dispatch order', '', '| position | round | run | cell | status | new types | follow the rule | share | last round | hidden round 1 | hidden final | rounds | changed lines | delivery |',
          '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    by = {x['runId']: x for x in A['runs']}
    for p in plan['rows']:
        x = by.get(p['runId'])
        if not x:
            L.append('| %d | %d | %s | %s | missing data |  |  |  |  |  |  |  |  |  |' % (p['pos'], p['round'], p['runId'], p['cell']))
            continue
        L.append('| %d | %d | %s | %s | %s | %s | %s | %s | %s/%s | %s | %s | %d | %s | %s |' % (
            p['pos'], p['round'], p['runId'], p['cell'], x['status'], x['n'], x['compliant'], f3(x['share']), x['finalCompliant'], x['finalN'],
            fr(x['hiddenR1']), fr(x['hiddenFinal']), x['rounds'], x['changedLinesR1'], x['delivery'].get('ok')))
    L += ['', '## Limits', ''] + ['- ' + s for s in (cfg.get('reading') or {}).get('limits', [])]
    return '\n'.join(L) + '\n'


def main():
    cfg = gcfg.load_checked(sys.argv[1], strict=False)
    plan = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
    plan['_path'] = str(Path(sys.argv[2]).resolve())
    out = Path(sys.argv[4])
    out.mkdir(parents=True, exist_ok=True)
    A = analyze(cfg, plan, Path(sys.argv[3]))
    stamp = A['madeAt'].replace(':', '').replace('-', '')
    write_json(out / ('ANALYSIS-%s.json' % stamp), A, exclusive=True)
    (out / ('RESULTS-%s.md' % stamp)).write_text(page(cfg, plan, A), encoding='utf-8')
    print(json.dumps({'cells': {c: (v['meanShare'], v['withNewTypes'], v['hiddenR1AllPass']) for c, v in A['cells'].items()},
                      'tests': A['tests'], 'missing': len(A['missing']), 'noNewType': len(A['noNewTypeRuns'])}, ensure_ascii=False))


if __name__ == '__main__':
    main()
