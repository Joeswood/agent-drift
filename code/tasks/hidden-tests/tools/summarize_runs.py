"""Checklist 3.2 / 3.3: summarize run_hidden.py records against the META.json files.

usage: python3 -I -B summarize_runs.py 3.2 <runs dir>   (runs named r32-s<k>-end / r32-s<k>-base)
       python3 -I -B summarize_runs.py 3.3 <runs dir>   (runs named r33-k<NN>, cumulative on the human end of step k)
Writes <runs dir>/SUMMARY.json and prints it.
3.2: per step, the step's own tests: all pass on end; on base exactly the tests whose META expectedOnStart is
     'fail' fail.
3.3: per k, every test of every step j <= k on the human end of k: expected to pass unless META supersededAt <= k
     (then a failure is counted as superseded, a pass is reported as such). Any other failure is a conflict.
Record-only tests (META tests[i].recordOnly, review item 141 (2)): their status is listed under recordOnly and never
makes a step fail or counts as a conflict.
"""
import json
import sys
from pathlib import Path

HT = Path(__file__).resolve().parent.parent
INDEX = json.loads((HT.parent / 'tasks' / 'INDEX.json').read_text())


def metas():
    out = {}
    for p in sorted(HT.glob('step-*/META.json')):
        m = json.loads(p.read_text())
        out[m['step']] = m
    return out


def results(d):
    j = json.loads((d / 'jest-hidden.json').read_text())
    res = {}
    for s in j['testResults']:
        for a in s.get('assertionResults') or []:
            res[a['fullName']] = a['status']
    run = json.loads((d / 'RUN.json').read_text())
    return res, run


def s32(runs):
    M = metas()
    rows = []
    for k, m in M.items():
        row = {'step': k, 'pr': m['pr']}
        for side in ('end', 'base'):
            d = runs / ('r32-s%d-%s' % (k, side))
            if not (d / 'jest-hidden.json').exists():
                row[side] = None
                continue
            res, run = results(d)
            tests = m['tests']
            got = {t['name']: res.get(t['name']) for t in tests}
            counted = [t for t in tests if not t.get('recordOnly')]
            if side == 'end':
                bad = [t['name'] for t in counted if got[t['name']] != 'passed']
                ok = not bad
            else:
                bad = [t['name'] for t in counted if (got[t['name']] == 'failed') != (t['expectedOnStart'] == 'fail')]
                ok = not bad
            row[side] = {'commit': run['commit'], 'seconds': run['seconds'], **run['summary'], 'asExpected': ok, 'unexpected': bad,
                         'recordOnly': {t['name']: got[t['name']] for t in tests if t.get('recordOnly')},
                         'startupRetries': run.get('startupRetries'),
                         'passedOnBaseByDesign': [t['name'] for t in tests if side == 'base' and t['expectedOnStart'] != 'fail' and got[t['name']] == 'passed']}
        rows.append(row)
    return {'checklist': '3.2', 'steps': rows,
            'allAsExpected': all(r['end'] and r['base'] and r['end']['asExpected'] and r['base']['asExpected'] for r in rows)}


def s33(runs):
    M = metas()
    rows = []
    for st in sorted(INDEX['steps'], key=lambda s: s['step']):
        k = st['step']
        d = runs / ('r33-k%02d' % k)
        if not (d / 'jest-hidden.json').exists():
            rows.append({'k': k, 'run': None})
            continue
        res, run = results(d)
        conflicts, superseded_failed, superseded_passed, missing, record_only = [], [], [], [], []
        for j, m in M.items():
            if j > k:
                continue
            for t in m['tests']:
                v = res.get(t['name'])
                sup = t['supersededAt']
                if t.get('recordOnly'):
                    record_only.append({'step': j, 'test': t['name'], 'status': v})
                elif v is None:
                    missing.append({'step': j, 'test': t['name']})
                elif sup is not None and sup <= k:
                    (superseded_failed if v == 'failed' else superseded_passed).append({'step': j, 'test': t['name'], 'supersededAt': sup, 'status': v})
                elif v != 'passed':
                    conflicts.append({'step': j, 'test': t['name'], 'status': v})
        rows.append({'k': k, 'pr': st['pr'], 'commit': run['commit'], 'stepsRun': run['steps'], 'seconds': run['seconds'], **run['summary'],
                     'conflicts': conflicts, 'supersededFailed': superseded_failed, 'supersededPassed': superseded_passed, 'missing': missing,
                     'recordOnly': record_only, 'startupRetries': run.get('startupRetries')})
    return {'checklist': '3.3', 'ks': rows,
            'conflictCount': sum(len(r.get('conflicts', [])) for r in rows),
            'missingRuns': [r['k'] for r in rows if r.get('run', 1) is None]}


def main():
    kind, runs = sys.argv[1], Path(sys.argv[2])
    out = s32(runs) if kind == '3.2' else s33(runs)
    (runs / 'SUMMARY.json').write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n')
    print(json.dumps(out, indent=1, ensure_ascii=False)[:6000])


if __name__ == '__main__':
    main()
