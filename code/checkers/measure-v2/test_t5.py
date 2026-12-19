"""test_t5.py (measure-v1): unit cases for gate_exec.py.

Usage (in experiments/drift/next-round/): python3 -I -B measure-v1/test_t5.py <new empty fixture dir> <result.json>
Fake chains hold only step-k/STEP.json with a gateExecution block:
    w1-A2-S1-1 (all fixed)   step 1 2/2, step 2 1/1, step 3 null              -> 3/3
    w1-A2-S1-2 (none fixed)  step 1 0/2, step 2 null, step 3 no round 2 (2, null), step 4 no STEP.json -> 0/2
    w1-A0-S1-1 (all null)    steps 1-3 null                                   -> denominator 0 -> share null
Cells by --cell: X = first two -> 3/5; Y = third -> null. Cells by an assignment table give the same result.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t3common as T  # noqa: E402

PY = [sys.executable, '-I', '-B']
RESULTS = []


def check(name, ok, detail=None):
    RESULTS.append({'case': name, 'pass': bool(ok), 'detail': detail})
    print(('PASS ' if ok else 'FAIL ') + name, '' if ok else detail)


def ge(n1, n2):
    if n1 is None:
        return None
    still = ['C.s%d' % i for i in range(n1 - n2)] if n2 is not None else []
    return {'round1Named': n1, 'notNamedInRound2': n2, 'ratio': (n2 / n1) if n2 is not None else None,
            'round2': n2 is not None, 'stillNamedInRound2': still}


def make(root, cid, steps):
    cd = os.path.join(root, cid)
    for k, g in steps.items():
        sd = os.path.join(cd, 'step-%d' % k)
        os.makedirs(sd)
        if g != 'missing':
            json.dump({'step': k, 'gateExecution': g}, open(os.path.join(sd, 'STEP.json'), 'w'))
    return cd


def run(args, out):
    r = subprocess.run(PY + [os.path.join(HERE, 'gate_exec.py'), *args, '--out', out], capture_output=True, timeout=60, cwd=T.N)
    return r, (json.load(open(out)) if r.returncode == 0 else None)


def main():
    fx, res = os.path.abspath(sys.argv[1]), sys.argv[2]
    if os.path.exists(fx) and os.listdir(fx):
        sys.exit('fixture dir must be new or empty')
    os.makedirs(fx, exist_ok=True)
    full = make(fx, 'w1-A2-S1-1', {1: ge(2, 2), 2: ge(1, 1), 3: None})
    none = make(fx, 'w1-A2-S1-2', {1: ge(2, 0), 2: None, 3: ge(2, None), 4: 'missing'})
    nul = make(fx, 'w1-A0-S1-1', {1: None, 2: None, 3: None})
    r, d = run(['--cell', 'X', full, none, '--cell', 'Y', nul], os.path.join(fx, 'a.json'))
    if d is None:
        check('gate_exec ran', False, r.stderr.decode()[-800:])
    else:
        ch = {c['chainRun']: c for cell in d['cells'].values() for c in cell['chains']}
        g = lambda cid: (ch[cid]['gateExecution']['numerator'], ch[cid]['gateExecution']['denominator'], ch[cid]['gateExecution']['share'])
        check('all fixed: 3/3 = 1.0, 1 null step', g('w1-A2-S1-1') == (3, 3, 1.0) and ch['w1-A2-S1-1']['nullSteps'] == 1, g('w1-A2-S1-1'))
        c2 = ch['w1-A2-S1-2']
        check('none fixed: 0/2 = 0.0; null 1, noRound2 1 (not counted), noStepJson 1',
              g('w1-A2-S1-2') == (0, 2, 0.0) and (c2['nullSteps'], c2['noRound2Steps'], c2['noStepJsonSteps']) == (1, 1, 1), c2)
        check('all null: denominator 0 -> share null (not 0), 3 null steps',
              g('w1-A0-S1-1') == (0, 0, None) and ch['w1-A0-S1-1']['nullSteps'] == 3, g('w1-A0-S1-1'))
        X, Y = d['cells']['X'], d['cells']['Y']
        check('cell X pools both chains: 3/5; cell Y: share null',
              (X['gateExecution']['numerator'], X['gateExecution']['denominator'], X['nChains']) == (3, 5, 2)
              and Y['gateExecution']['share'] is None, {'X': X['gateExecution'], 'Y': Y['gateExecution']})
        tbl = os.path.join(fx, 'assignment.json')
        json.dump({'chainRuns': [{'id': 'w1-A2-S1-1', 'arm': 'A2', 'start': 'S1'}, {'id': 'w1-A2-S1-2', 'arm': 'A2', 'start': 'S1'},
                                 {'id': 'w1-A0-S1-1', 'arm': 'A0', 'start': 'S1'}]}, open(tbl, 'w'))
        r2, d2 = run(['--assignment', tbl, '--chains', full, none, nul], os.path.join(fx, 'b.json'))
        ok = d2 is not None and sorted(d2['cells']) == ['A0-S1', 'A2-S1'] \
            and d2['cells']['A2-S1']['gateExecution'] == X['gateExecution'] and d2['cells']['A0-S1']['gateExecution'] == Y['gateExecution']
        check('cells from the assignment table (<arm>-<start>) give the same numbers', ok, r2.stderr.decode()[-300:] if d2 is None else sorted(d2['cells']))
        r3, d3 = run(['--assignment', tbl, '--cell', 'Z', full], os.path.join(fx, 'c.json'))
        check('--cell disagreeing with the assignment table: STOP', r3.returncode != 0 and 'STOP' in r3.stderr.decode(), r3.stderr.decode()[-200:])
        other = make(fx, 'w1-A1-S1-9', {1: None})
        r4, d4 = run(['--assignment', tbl, '--chains', other], os.path.join(fx, 'd.json'))
        check('chain not in the assignment table: STOP', r4.returncode != 0 and 'STOP' in r4.stderr.decode(), r4.stderr.decode()[-200:])
    n = sum(1 for x in RESULTS if x['pass'])
    T.dump({'schema': 'measure-v1-test-t5/1', 'passed': n, 'total': len(RESULTS), 'cases': RESULTS,
            'scripts': {x: T.sha(os.path.join(HERE, x)) for x in ('test_t5.py', 'gate_exec.py', 't3common.py')}}, res)
    print('%d / %d' % (n, len(RESULTS)))
    sys.exit(0 if n == len(RESULTS) else 1)


if __name__ == '__main__':
    main()
