"""Build criterion check (2026-10-25 night): run `tsc --noEmit` and `npm run build` in the test
container (workflow.Run.floor, the real code path; deps caches with re2 rebuilt) on the 14
reference states chain7/ref/<chain>/step-k, k = 1..7, both chains. One at a time.
No hidden tests are run here.

Writes pipeline/smoke/build-check-<UTC>/RESULT.json.
"""
# v3-13 startup guard: under next-round/pipeline-v3 only workflow.py runs (5.5); this formal script
# would write to old locations (EXP/runs, formal/, freeze, image tags) or is not part of 5.5.
import pathlib as _v3g_pl  # noqa: E402
if any(_p.name in ('pipeline-v3', 'pipeline-v4', 'pipeline-v6', 'pipeline-v8') and _p.parent.name == 'next-round' for _p in _v3g_pl.Path(__file__).resolve().parents):
    raise SystemExit('refused: %s is disabled under next-round/pipeline-v3, pipeline-v4, pipeline-v6 and pipeline-v8 (use workflow.py only)' % _v3g_pl.Path(__file__).name)
import datetime
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import workflow  # noqa: E402

stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
OUT = workflow.PIPE / 'smoke' / ('build-check-' + stamp)
P = json.loads(workflow.PROTOCOL_PATH.read_text())
P['functionalFloor']['build']['commands'] = ['node node_modules/typescript/bin/tsc --noEmit', 'npm run build']
P['functionalFloor']['build']['recordOnly'] = []
run = workflow.Run(OUT, P, [], lambda r: None, 'build-check', 'smoke', {})
run.repo = workflow.SRC_GIT
rows = []
for chain in ['notification', 'monitor']:
    for k in range(1, 8):
        tag = P['chains'][chain]['tagPattern'].format(k=k)
        commit = workflow.src_rev(tag)
        run.refs = {chain: {k: {'hidden': [], 'hiddenSupport': []}}}
        fl = run.floor(commit, {'chain': chain, 'id': 'build-check'}, k, OUT / ('%s-%d' % (chain, k)))
        b = fl.get('build') or []
        row = {'chain': chain, 'step': k, 'tag': tag, 'commit': commit[:12], 'status': fl['status'],
               'build_ok': fl.get('build_ok'), 'oom': fl.get('oom_killed'), 'seconds': fl.get('seconds'),
               'commands': [{'command': x['command'], 'exit': x['exit_code'], 'seconds': x['seconds'],
                             'tail': x['output_tail'][-600:] if x['exit_code'] else ''} for x in b]}
        rows.append(row)
        print(json.dumps({x: row[x] for x in ['chain', 'step', 'status', 'build_ok', 'seconds']}), flush=True)
        (OUT / 'RESULT.json').write_text(json.dumps({'rows': rows}, indent=1) + '\n')
res = {'rows': rows, 'allPass': all(r['build_ok'] is True for r in rows),
       'failing': [(r['chain'], r['step']) for r in rows if r['build_ok'] is not True]}
(OUT / 'RESULT.json').write_text(json.dumps(res, indent=1) + '\n')
print(json.dumps({'out': str(OUT), 'allPass': res['allPass'], 'failing': res['failing']}))
