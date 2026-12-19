"""accept_t5.py (measure-v1): acceptance of gate_exec.py -> ACCEPT_T5.json.

Usage (in experiments/drift/next-round/)
    python3 -I -B measure-v1/accept_t5.py <unit result.json> <dry-run output run 1> <run 2> <out ACCEPT_T5.json>
Item 4 compares agent 25's files and agent 27's earlier code and acceptance files with HASHES.txt as re-made after T4
(run this before HASHES.txt is re-made again).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t3common as T  # noqa: E402

KEEP = ('scan_v1.mjs', 'stepnew.mjs', 'cprime.py', 'test_stepnew.mjs', 'accept_t1.py', 'ACCEPT_T1.json', 'DECISION_2_7.md', 'HANDOFF_25.md',
        't3common.py', 'delratio_v1.py', 'knip_exports.py', 'cost_cells.py', 'knip.measure.json', 'knip.tsconfig.json', 'test_t3.py',
        'accept_t3.py', 'ACCEPT_T3.json', 'landing.py', 'test_t4.py', 'accept_t4.py', 'ACCEPT_T4.json',
        'vendor/knip/package.json', 'vendor/knip/package-lock.json')
OUT_DIRS = ('out/t3', 'out/t4')


def load(p):
    with open(p) as f:
        return json.load(f)


def main():
    unit_p, run1, run2, out = sys.argv[1:5]
    items = {}
    u = load(unit_p)
    items['1_unitTests'] = {'pass': u['passed'] == u['total'], 'passed': u['passed'], 'total': u['total'],
                            'cases': [c['case'] for c in u['cases']], 'resultFile': T.label(unit_p), 'resultSha256': T.sha(unit_p)}
    d = load(run1)
    got = {c: (v['gateExecution']['numerator'], v['gateExecution']['denominator']) for c, v in d['cells'].items()}
    items['2_dryRuns'] = {'pass': got == {'A2-S1': (1, 1), 'A3-S1': (0, 1)}, 'got': {k: list(v) for k, v in got.items()},
                          'expected': {'A2-S1': [1, 1], 'A3-S1': [0, 1]},
                          'inputs': sorted(c['chain'] for v in d['cells'].values() for c in v['chains']),
                          'note': 'pipeline-v4 dry runs with the fake subject (not subject data)'}
    s1, s2 = T.sha(run1), T.sha(run2)
    items['3_reproducible'] = {'pass': s1 == s2, 'run1': T.label(run1), 'run2': T.label(run2), 'sha1': s1, 'sha2': s2}
    rec = {}
    with open(os.path.join(HERE, 'HASHES.txt')) as f:
        for line in f:
            s, p = line.split(None, 1)
            p = p.strip()
            rec[p[2:] if p.startswith('./') else p] = s
    names = list(KEEP) + sorted(k for k in rec if k.startswith(tuple(o + '/' for o in OUT_DIRS)))
    rows = [{'file': n, 'same': rec.get(n) == T.sha(os.path.join(HERE, n))} for n in names]
    vend = [k for k in rec if k.startswith('vendor/')]
    vend_same = all(rec[k] == T.sha(os.path.join(HERE, k)) for k in vend)
    items['4_untouched'] = {'pass': all(r['same'] for r in rows) and vend_same, 'files': rows, 'vendorFiles': len(vend), 'vendorAllSame': vend_same,
                            'note': 'against HASHES.txt as re-made after T4; README.md, CHANGES.json, HASHES.txt excepted'}
    res = {'schema': 'measure-v1-accept-t5/1', 'items': items, 'allPass': all(v['pass'] for v in items.values()),
           'scripts': {n: T.sha(os.path.join(HERE, n)) for n in ('accept_t5.py', 'gate_exec.py', 'test_t5.py', 't3common.py')}}
    T.dump(res, out)
    print('allPass', res['allPass'], {k: v['pass'] for k, v in items.items()})


if __name__ == '__main__':
    main()
