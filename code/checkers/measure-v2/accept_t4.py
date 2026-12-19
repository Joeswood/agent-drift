"""accept_t4.py (measure-v1, review item 263): acceptance of landing.py (landing measure) -> ACCEPT_T4.json.

Usage (in experiments/drift/next-round/)
    python3 -I -B measure-v1/accept_t4.py <unit result.json> <landing human run 1> <landing human run 2> <out ACCEPT_T4.json>
Item 2 compares landing human with agent 25's accepted main-measure output out/human_w1_debt-on.json field by field.
Item 5 compares agent 25's files with the sha256 recorded in HASHES.txt before this change (HASHES.txt is re-made after).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t3common as T  # noqa: E402

MAIN_HUMAN = os.path.join(HERE, 'out', 'human_w1_debt-on.json')
AGENT25 = ('scan_v1.mjs', 'stepnew.mjs', 'cprime.py', 'test_stepnew.mjs', 'accept_t1.py', 'ACCEPT_T1.json', 'DECISION_2_7.md', 'HANDOFF_25.md')
# fields landing adds or makes machine-independent; every other field must be equal
ADDED_TOP = ('schema', 'basis', 'scripts')
PATH_TOP = ('input', 'debtFile', 'contractNamesFile')
ADDED_STEP = ('round', 'roundsFound', 'roundSource')


def load(p):
    with open(p) as f:
        return json.load(f)


def diffs(a, b, path=''):
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(path + '/' + k + (' only in landing' if k in a else ' only in main'))
            else:
                out += diffs(a[k], b[k], path + '/' + k)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            out += diffs(x, y, '%s[%d]' % (path, i))
    elif a != b:
        out.append(path)
    return out


def main():
    unit_p, run1, run2, out = sys.argv[1:5]
    items = {}
    u = load(unit_p)
    items['1_unitTests'] = {'pass': u['passed'] == u['total'], 'passed': u['passed'], 'total': u['total'],
                            'cases': [c['case'] for c in u['cases']], 'resultFile': T.label(unit_p), 'resultSha256': T.sha(unit_p)}

    L, M = load(run1), load(MAIN_HUMAN)
    L2 = {k: v for k, v in L.items() if k not in ADDED_TOP}
    M2 = {k: v for k, v in M.items() if k not in ADDED_TOP}
    for k in PATH_TOP:
        if M2.get(k):
            M2[k] = T.label(M2[k])
    L2['chain'] = {k: v for k, v in L2['chain'].items() if k != 'roundsUsed'}
    L2['steps'] = [{k: v for k, v in s.items() if k not in ADDED_STEP + ('stepFile',)} for s in L2['steps']]
    M2['steps'] = [{k: v for k, v in s.items() if k != 'stepFile'} for s in M2['steps']]
    d = diffs(L2, M2)
    rounds = sorted({s['round'] for s in L['steps']})
    items['2_humanEqualsMain'] = {
        'pass': not d and rounds == [1],
        'differingFields': d, 'roundsUsed': rounds,
        'keyMain': L['chain']['key']['main'], 'nodeMain': L['chain']['node']['main'],
        'keyMainWithoutNamed': L['chain']['key']['contractNamed']['mainWithoutNamed'],
        'comparedWith': T.label(MAIN_HUMAN), 'comparedWithSha256': T.sha(MAIN_HUMAN),
        'excluded': {'top': list(ADDED_TOP) + ['chain.roundsUsed'], 'perStep': list(ADDED_STEP) + ['stepFile (path of the cache file; its sha256 stepFileSha256 is compared)'],
                     'pathsCompared': 'input, debtFile, contractNamesFile compared after t3common.label'}}

    s1, s2 = T.sha(run1), T.sha(run2)
    items['3_reproducible'] = {'pass': s1 == s2, 'run1': T.label(run1), 'run2': T.label(run2), 'sha1': s1, 'sha2': s2,
                               'how': 'landing human run twice, each in a fresh work dir (no shared cache)'}

    inputs = sorted({L['input'], load(run2)['input']})
    items['4_noSubjectData'] = {'pass': inputs == ['repo/checkmate-w1.git'], 'inputsUsed': inputs + ['fixture chains built by test_t4.py in agent 27 scratch'],
                                'note': 'no agent chain (A0-1, A2-1, formal-01, pilot) was read or run'}

    rec = {}
    with open(os.path.join(HERE, 'HASHES.txt')) as f:
        for line in f:
            s, p = line.split(None, 1)
            rec[p.strip()[2:] if p.strip().startswith('./') else p.strip()] = s
    a25 = [{'file': n, 'same': rec.get(n) == T.sha(os.path.join(HERE, n))} for n in AGENT25]
    items['5_agent25Untouched'] = {'pass': all(x['same'] for x in a25), 'files': a25,
                                   'note': 'against HASHES.txt as re-made after T3 (agent 25 shas unchanged since ACCEPT_T3 frozenUntouched); CHANGES.json gets one entry, HASHES.txt is re-made after this'}
    res = {'schema': 'measure-v1-accept-t4/1', 'items': items, 'allPass': all(v['pass'] for v in items.values()),
           'scripts': {n: T.sha(os.path.join(HERE, n)) for n in ('accept_t4.py', 'landing.py', 'test_t4.py', 't3common.py')}}
    T.dump(res, out)
    print('allPass', res['allPass'], {k: v['pass'] for k, v in items.items()}, d[:10])


if __name__ == '__main__':
    main()
