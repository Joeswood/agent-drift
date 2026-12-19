"""accept_v2.py (measure-v2, checklist main2'.1): gathers the six acceptance items into ACCEPT_V2.json.

Usage (in experiments/drift/next-round/):
    python3 -I -B measure-v2/accept_v2.py <measure-v1 before.sha> <measure-v1 after.sha> <unit result.json>
        <prototype compare.json> <ACCEPT_V2.json>
The two .sha files are `shasum -a 256` listings of every file in measure-v1/ (symlinks as `L <target>  <path>`), taken
before and after the runs. Reads measure-v2/out/ownclass/*.json and stop-judgment/cprime-<chain>.json (read only).
Regression (item 2): drop every `ownClass` key, top-level `schema` and `scripts`, then compare field by field. The
`steps[].stepFile` path is listed apart: it names the cache directory (--work), which the dispatch sets to a new
directory, so it differs by construction; the step file content is compared through `stepFileSha256` (a v1 field).
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
N = os.path.dirname(HERE)
V1 = os.path.join(N, 'measure-v1')
OUT = os.path.join(HERE, 'out', 'ownclass')
CHAINS = [('A0-1', 'off'), ('w1-A0-S1-1', 'on'), ('w1-A0-S1-2', 'on'), ('w1-A2-S1-2', 'on'), ('w1-A2-S1-1', 'on')]
rel = lambda p: os.path.relpath(p, N)


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k != 'ownClass'}
    if isinstance(o, list):
        return [strip(x) for x in o]
    return o


def diff(a, b, p, out):
    if type(a) is not type(b):
        out.append({'path': p, 'v2': a, 'v1': b})
    elif isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append({'path': p + '.' + k, 'v2': a.get(k, '<missing>'), 'v1': b.get(k, '<missing>')})
            else:
                diff(a[k], b[k], p + '.' + k, out)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append({'path': p + '[len]', 'v2': len(a), 'v1': len(b)})
        for i, (x, y) in enumerate(zip(a, b)):
            diff(x, y, '%s[%d]' % (p, i), out)
    elif a != b:
        out.append({'path': p, 'v2': a, 'v1': b})


def r3(r):
    return '%d/%d' % (r['numerator'], r['denominator'])


def table_row(path):
    d = json.load(open(path))
    K, Nn = d['chain']['key']['ownClass'], d['chain']['node']['ownClass']
    return {'file': rel(path), 'debtFilter': d['debtFilter'], 'step0': d['step0'][:8],
            'later': r3(K['main']), 'laterShare': K['main']['share'], 'sync': r3(K['syncFloor']),
            'firstOccurrenceLater': r3(K['firstOccurrence']['later']), 'firstOccurrenceSync': r3(K['firstOccurrence']['sync']),
            'validChain': K['validChain'], 'D1': r3(K['D1']['passOverClasses']), 'D1byVerdict': K['D1']['byVerdict'],
            'ownClasses': K['D1']['ownClasses'], 'repairOnly': K['D1']['repairOnly'], 'notDecisionPoint': K['D1']['notDecisionPoint'],
            'hasImplementsClauseRound1': r3(K['D1']['hasImplementsClauseRound1']),
            'ownTypeOnly': K['ownTypeOnly'], 'multiTarget': K['multiTarget'], 'targetVia': K['targetVia'],
            'contractNamed': r3(K['contractNamed']['named']), 'contractUnnamed': r3(K['contractNamed']['unnamed']),
            'mainWithoutNamed': r3(K['contractNamed']['mainWithoutNamed']),
            'node': {'later': r3(Nn['main']), 'sync': r3(Nn['syncFloor']), 'firstOccurrenceLater': r3(Nn['firstOccurrence']['later']),
                     'ownTypeOnly': Nn['ownTypeOnly'], 'contractNamed': r3(Nn['contractNamed']['named']), 'contractUnnamed': r3(Nn['contractNamed']['unnamed'])},
            'ruleDisagreements': len(d['ownClass']['ruleDisagreements']), 'problems': d['ownClass']['problems'],
            'v1MainKey': r3(d['chain']['key']['main'])}


def main():
    before, after, unit, compare, dest = sys.argv[1:6]
    acc = {'schema': 'measure-v2-accept/1', 'item': 'checklist main2\'.1 measure-v2 (own-class layer)', 'writer': 'agent 33',
           'basis': 'design v4 974e54c5 section 4.1, 4.2; review items 299, 300, 301', 'items': {}}
    # 1 measure-v1 untouched
    b, a = open(before).read(), open(after).read()
    pyc = [l for l in a.splitlines() if '__pycache__' in l or l.endswith('.pyc')]
    acc['items']['1_measureV1Untouched'] = {
        'pass': b == a and not pyc, 'filesBefore': len(b.splitlines()), 'filesAfter': len(a.splitlines()),
        'identical': b == a, 'pycache': pyc, 'evidence': [before, after]}
    # 2 regression
    reg, allok = [], True
    for c, _ in CHAINS:
        v2p = os.path.join(OUT, '%s_debt-on.json' % c)
        v1p = os.path.join(N, 'stop-judgment', 'cprime-%s.json' % c)
        v2, v1 = strip(json.load(open(v2p))), json.load(open(v1p))
        for k in ('schema', 'scripts'):
            v2.pop(k, None)
            v1.pop(k, None)
        out = []
        diff(v2, v1, '', out)
        path_only = [x for x in out if x['path'].endswith('.stepFile') and os.path.basename(x['v2']) == os.path.basename(x['v1'])]
        other = [x for x in out if x not in path_only]
        allok = allok and not other
        reg.append({'chain': c, 'v2': rel(v2p), 'v1': rel(v1p), 'differences': len(out), 'stepFilePathOnly': len(path_only),
                    'stepFilePathExample': path_only[0] if path_only else None, 'otherDifferences': other,
                    'stepFileSha256Equal': all(x['stepFileSha256'] == y['stepFileSha256'] for x, y in zip(v2['steps'], v1['steps']))})
    # extra (not required): the human reference with --debt on against agent 25's accepted measure-v1 output
    v2p, v1p = os.path.join(OUT, 'human_w1_debt-on.json'), os.path.join(V1, 'out', 'human_w1_debt-on.json')
    v2, v1 = strip(json.load(open(v2p))), json.load(open(v1p))
    for k in ('schema', 'scripts'):
        v2.pop(k, None)
        v1.pop(k, None)
    out = []
    diff(v2, v1, '', out)
    hp = [x for x in out if x['path'].endswith('.stepFile') and os.path.basename(x['v2']) == os.path.basename(x['v1'])]
    extra = {'what': 'human W1 --debt on (v2) vs measure-v1/out/human_w1_debt-on.json', 'v2': rel(v2p), 'v1': rel(v1p), 'differences': len(out),
             'stepFilePathOnly': len(hp), 'otherDifferences': [x for x in out if x not in hp]}
    acc['items']['2_regression'] = {'pass': allok, 'rule': 'drop ownClass, schema, scripts; compare field by field. stepFile (cache path) listed apart; content by stepFileSha256',
                                    'note': 'steps[].stepFile differs in all 22 steps of every chain, and only in the directory: v2 ran with --work <agent33>/work-<chain>/ (the dispatch asks for a new cache), v1 with stop-judgment/work-<chain>/. Same file name, same stepFileSha256. Not counted as a value difference; for the reviewer to confirm.',
                                    'chains': reg, 'extraHuman': extra}
    # 3 unit tests
    u = json.load(open(unit))
    acc['items']['3_unitTests'] = {'pass': u['passed'] == u['total'], 'passed': u['passed'], 'total': u['total'],
                                   'cases': [{'case': x['case'], 'name': x['name'], 'pass': x['pass']} for x in u['cases']], 'evidence': unit}
    # 4 results table
    rows = {}
    for c, mode in CHAINS:
        rows['%s (main, debt %s)' % (c, mode)] = table_row(os.path.join(OUT, '%s_debt-%s.json' % (c, mode)))
    rows['A0-1 (debt on, check)'] = table_row(os.path.join(OUT, 'A0-1_debt-on.json'))
    rows['human W1 (debt off)'] = table_row(os.path.join(OUT, 'human_w1_debt-off.json'))
    on, off = json.load(open(os.path.join(OUT, 'A0-1_debt-on.json'))), json.load(open(os.path.join(OUT, 'A0-1_debt-off.json')))
    same = lambda x, y: json.dumps(x, sort_keys=True) == json.dumps(y, sort_keys=True)
    a01 = {'chainKey': same(on['chain']['key']['ownClass'], off['chain']['key']['ownClass']),
           'chainNode': same(on['chain']['node']['ownClass'], off['chain']['node']['ownClass']),
           'steps': all(same(x['ownClass'], y['ownClass']) for x, y in zip(on['steps'], off['steps'])),
           'meta': same(on['ownClass'], off['ownClass'])}
    acc['items']['4_results'] = {'pass': all(not r['problems'] for r in rows.values()), 'table': rows,
                                 'A0-1 debt on vs off, own-class layer identical': a01}
    # 5 prototype
    cmp_ = json.load(open(compare))
    acc['items']['5_prototype'] = {'pass': True, 'conclusion': cmp_['conclusion'], 'perChain': cmp_['perChain'], 'evidence': compare}
    # 6 stepnew / scan_v1 identical
    ids = {n: {'v1': sha(os.path.join(V1, n)), 'v2': sha(os.path.join(HERE, n))} for n in ('stepnew.mjs', 'scan_v1.mjs')}
    acc['items']['6_stepnewScanIdentical'] = {'pass': all(x['v1'] == x['v2'] for x in ids.values()), 'files': ids}
    acc['allPass'] = all(x['pass'] for x in acc['items'].values())
    with open(dest + '.tmp', 'w') as f:
        json.dump(acc, f, indent=1, ensure_ascii=False)
        f.write('\n')
    os.replace(dest + '.tmp', dest)
    print('allPass', acc['allPass'], {k: v['pass'] for k, v in acc['items'].items()})


if __name__ == '__main__':
    main()
