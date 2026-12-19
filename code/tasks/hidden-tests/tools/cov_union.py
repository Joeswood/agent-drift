"""Checklist 3.4 human reference table, union of two runs (review item 147).

usage: python3 -I -B cov_union.py <out dir> <run dir A> <run dir B> [k ...]
  run dir X holds step-NN.json files written by run_coverage.py (one run each, same tools, same snapshot).
For every step: functions must be the same list (id, file, startLine) in both runs, else the step fails.
Per function: hitsRuns = [hits A, hits B]; hits = max of the two (so hits > 0 when either run reached it);
timingDependent = true when one run has hits > 0 and the other 0. branches: per run in branchesRuns, and
branches = the run with more covered arms (arm identities are not in the file, so this is not an arm-level union).
summary: covered / uncoveredShare of the union, timingDependent count, perFile {file: {functions, covered,
timingDependent}}; unmatched lists are the ones of run A (reason counts of both runs in summary.unmatchedByReasonRuns).
Collection check per run: server starts (RUN.json serverStarts, server.ts SERVER_START_LOG) against server processes
with V8 coverage (run.diagnostics.processes). A run with fewer processes than starts lost the coverage of a server
(it did not exit cleanly, so V8 did not write its file): summary.collection marks it incomplete, and a timingDependent
function whose 0 comes from an incomplete run gets zeroInIncompleteRun = true (timingDependent itself keeps its
definition: the two runs disagree).
Writes <out dir>/step-NN.json and <out dir>/TABLE.json (one row per step, sha256 of every step file).
"""
import hashlib
import json
import sys
from pathlib import Path


def collection(x):
    rec = Path(x['run']['record']) / 'RUN.json'
    starts = len(json.loads(rec.read_text()).get('serverStarts') or []) if rec.exists() else None
    procs = x['run'].get('diagnostics', {}).get('processes')
    return {'serverStarts': starts, 'processesWithCoverage': procs, 'complete': starts is not None and procs == starts}


def union(a, b):
    col = [collection(a), collection(b)]
    fa, fb = a['functions'], b['functions']
    key = lambda f: (f['id'], f['file'], f['startLine'])
    if [key(f) for f in fa] != [key(f) for f in fb]:
        raise SystemExit('step %s: the two runs list different functions' % a['step'])
    if a['snapshot'] != b['snapshot']:
        raise SystemExit('step %s: different snapshots' % a['step'])
    funcs, per_file = [], {}
    for x, y in zip(fa, fb):
        hx, hy = x['hits'], y['hits']
        f = {k: v for k, v in x.items() if k not in ('hits', 'branches')}
        f['hits'] = None if hx is None and hy is None else max(hx or 0, hy or 0)
        f['hitsRuns'] = [hx, hy]
        f['timingDependent'] = bool(hx) != bool(hy)
        if f['timingDependent']:
            f['zeroInIncompleteRun'] = not col[0 if not hx else 1]['complete']
        bx, by = x.get('branches'), y.get('branches')
        f['branches'] = by if (by or {}).get('covered', 0) > (bx or {}).get('covered', 0) else bx
        f['branchesRuns'] = [bx, by]
        funcs.append(f)
        p = per_file.setdefault(f['file'], {'functions': 0, 'covered': 0, 'timingDependent': 0})
        p['functions'] += 1
        p['covered'] += 1 if f['hits'] else 0
        p['timingDependent'] += 1 if f['timingDependent'] else 0
    n = len(funcs)
    cov = sum(1 for f in funcs if f['hits'])
    nulls = sum(1 for f in funcs if f['hits'] is None)
    out = {k: v for k, v in a.items() if k not in ('functions', 'summary', 'run', 'tests')}
    out['union'] = {'rule': 'review item 147: two runs, covered if hits > 0 in either; timingDependent if the runs disagree',
                    'runs': 2}
    out['tests'] = {**{k: v for k, v in a['tests'].items() if k not in ('passed', 'failed', 'startupRetries')},
                    'runs': [{k: r['tests'].get(k) for k in ('passed', 'failed', 'startupRetries')} for r in (a, b)]}
    sa, sb = a['summary'], b['summary']
    out['functions'] = funcs
    out['summary'] = {
        'functions': n, 'covered': cov, 'uncoveredShare': round(1 - cov / n, 3) if n else None,
        'nullCount': nulls, 'nullShare': round(nulls / n, 3) if n else None,
        'timingDependent': sum(1 for f in funcs if f['timingDependent']),
        'timingDependentZeroInIncompleteRun': sum(1 for f in funcs if f.get('zeroInIncompleteRun')),
        'collection': col,
        'coveredRuns': [sa.get('covered'), sb.get('covered')],
        'files': sa.get('files'), 'filesLoaded': sa.get('filesLoaded'),
        'unmatchedByReason': sa.get('unmatchedByReason'),
        'unmatchedByReasonRuns': [sa.get('unmatchedByReason'), sb.get('unmatchedByReason')],
        'unmatchedNonSynthetic': sa.get('unmatchedNonSynthetic'), 'anonymous': sa.get('anonymous'),
        'perFile': dict(sorted(per_file.items())),
    }
    out['run'] = {'runs': [a['run'], b['run']]}
    return out


def main():
    o, ra, rb = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    ks = [int(x) for x in sys.argv[4:]] or list(range(1, 23))
    o.mkdir(parents=True, exist_ok=True)
    table = []
    for k in ks[:50]:
        name = 'step-%02d.json' % k
        a, b = json.loads((ra / name).read_text()), json.loads((rb / name).read_text())
        u = union(a, b)
        text = json.dumps(u, indent=1, ensure_ascii=False) + '\n'
        (o / name).write_text(text)
        s = u['summary']
        table.append({'k': k, 'functions': s['functions'], 'covered': s['covered'], 'uncoveredShare': s['uncoveredShare'],
                      'timingDependent': s['timingDependent'],
                      'timingDependentZeroInIncompleteRun': s['timingDependentZeroInIncompleteRun'],
                      'collectionComplete': [c['complete'] for c in s['collection']], 'coveredRuns': s['coveredRuns'],
                      'timingDependentFunctions': [f['id'] for f in u['functions'] if f['timingDependent']],
                      'tests': u['tests']['runs'], 'sha256': hashlib.sha256(text.encode()).hexdigest(),
                      'runFiles': {str(ra / name): hashlib.sha256((ra / name).read_bytes()).hexdigest(),
                                   str(rb / name): hashlib.sha256((rb / name).read_bytes()).hexdigest()}})
    (o / 'TABLE.json').write_text(json.dumps(table, indent=1) + '\n')
    for r in table:
        print(r['k'], r['covered'], r['functions'], r['uncoveredShare'], r['timingDependent'], r['timingDependentZeroInIncompleteRun'],
              r['collectionComplete'], r['coveredRuns'])


if __name__ == '__main__':
    main()
