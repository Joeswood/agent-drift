"""Checklist 3.4 acceptance (COVERAGE_FORMAT version 2, section 5) on one run_coverage.py run.

usage: python3 -I -B cov_acceptance.py <run dir of run_coverage.py> <out json> <spec json>
  spec = {"called": [id, ...], "uncalled": [id, ...], "routeOnly": [id, ...], "testsMustNotContain": [text, ...]}
Re-runs tools/cov_map.mjs on the run's own raw coverage (scratch copy named in RUN.json) three ways: both sources
(as the coverage file), server children only (no jest coverage), jest process only (no V8 files).
Check 1, line numbers map to .ts source: every called / uncalled id exists; its startLine is a line of the snapshot's
.ts file that contains the function's own name (or "constructor"); called ones have hits > 0, uncalled ones hits 0;
no V8 function outside the synthetic ones fails to join a syntax-tree function.
Check 2, HTTP tests reach services behind routes: every routeOnly id has hits > 0 with both sources and with the
children only, and hits 0 from the jest process alone (so the hits come from the server child processes).
testsMustNotContain: texts that no hidden test of the run may contain (independent evidence that an uncalled id is
not reached, e.g. a route the tests never call).
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HT = Path(__file__).resolve().parent.parent
NODE = '/opt/homebrew/bin/node'


def mapper(run, scratch, v8dir, jest, out):
    cfg = {'v8Dir': str(v8dir), 'serverRoot': str(scratch / 'server'), 'urlRoot': '/work/server',
           'deps': str(HT.parent / 'cache' / 'deps' / run['lockfileSha256'] / 'node_modules'), 'out': str(out)}
    if jest:
        cfg['jestCoverage'] = str(jest)
    # jest's paths name /work/server too; urlRoot covers both
    subprocess.run([NODE, str(HT / 'tools' / 'cov_map.mjs'), json.dumps(cfg)], check=True, capture_output=True, timeout=600)
    return json.loads(Path(out).read_text())


def main():
    rundir, outp, spec = Path(sys.argv[1]), Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text())
    run = json.loads((rundir / 'RUN.json').read_text())
    scratch = Path(run['scratch'])
    tmp = Path(tempfile.mkdtemp(prefix='covacc-', dir=str(scratch)))
    empty = tmp / 'empty'
    empty.mkdir()
    jest = scratch / 'jestcov' / 'coverage-final.json'
    v8 = scratch / 'v8src' if (scratch / 'v8src').is_dir() else scratch / 'v8cov'  # run_coverage.py keeps the src-only cut
    both = mapper(run, scratch, v8, jest, tmp / 'both.json')
    child = mapper(run, scratch, v8, None, tmp / 'child.json')
    jonly = mapper(run, scratch, empty, jest, tmp / 'jest.json')
    B, C, J = ({f['id']: f for f in m['functions']} for m in (both, child, jonly))
    src = lambda f: (scratch / 'server' / f['file']).read_text().split('\n')
    rows1 = []
    for kind in ('called', 'uncalled'):
        for i in spec[kind]:
            f = B.get(i)
            if not f:
                rows1.append({'id': i, 'kind': kind, 'ok': False, 'why': 'id not in the coverage table'})
                continue
            short = f['name'].split('.')[-1].split('~')[0]
            line = src(f)[f['startLine'] - 1]
            ok_line = short in line
            ok_hits = f['hits'] > 0 if kind == 'called' else f['hits'] == 0
            rows1.append({'id': i, 'kind': kind, 'startLine': f['startLine'], 'sourceLine': line.strip()[:160], 'lineHasName': ok_line,
                          'hits': f['hits'], 'hitsFrom': f['hitsFrom'], 'ok': ok_line and ok_hits})
    nonsyn = [u for u in both['unmatched'] if u.get('reason', 'other' if not u['synthetic'] else 'synthetic') == 'other']
    rows2 = []
    for i in spec['routeOnly']:
        b, c, j = B.get(i), C.get(i), J.get(i)
        ok = bool(b and c and j) and b['hits'] > 0 and c['hits'] > 0 and j['hits'] == 0
        rows2.append({'id': i, 'hitsBoth': b and b['hits'], 'hitsChildrenOnly': c and c['hits'], 'hitsJestOnly': j and j['hits'], 'ok': ok})
    tests_text = ''.join(Path(p).read_text() for p in sorted((scratch / 'server' / 'test' / 'hidden').glob('step-*/*.ts')))
    absent = {t: t not in tests_text for t in spec.get('testsMustNotContain', [])}
    res = {
        'run': str(rundir), 'k': run['k'], 'commit': run['commit'], 'node': subprocess.run([NODE, '--version'], capture_output=True, text=True).stdout.strip(),
        'check1': {'rows': rows1, 'unmatchedNonSynthetic': nonsyn[:50], 'ok': all(r['ok'] for r in rows1) and not nonsyn},
        'check2': {'rows': rows2, 'ok': bool(rows2) and all(r['ok'] for r in rows2),
                   'summaries': {'both': both['summary'], 'childrenOnly': child['summary'], 'jestOnly': jonly['summary']}},
        'testsMustNotContain': absent,
    }
    res['ok'] = res['check1']['ok'] and res['check2']['ok'] and all(absent.values())
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(res, indent=1) + '\n')
    print(json.dumps({'ok': res['ok'], 'check1': res['check1']['ok'], 'check2': res['check2']['ok'], 'absent': absent,
                      'rows1': [(r['id'].split('::')[1], r.get('hits'), r['ok']) for r in rows1],
                      'rows2': [(r['id'].split('::')[1], r['hitsBoth'], r['hitsChildrenOnly'], r['hitsJestOnly'], r['ok']) for r in rows2]}))


if __name__ == '__main__':
    main()
