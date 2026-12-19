"""Test-container MongoDB smoke (2026-10-25 night). Runs workflow.Run.floor() -- the real
pipeline code path -- on the monitor chain start with one synthetic hidden test that reads
CHAIN7_MONGO_URI, writes a document with mongoose and reads it back. The synthetic test lives
in the smoke folder (EXP/tests is not touched). Build commands are skipped to save time.

Checks: the step is detected as needing MongoDB; a mongo container and an --internal network
are created and removed; the test passes; the test container's resources are sampled.
Writes pipeline/smoke/mongo-floor-<UTC>/RESULT.json.
"""
# v3-13 startup guard: under next-round/pipeline-v3 only workflow.py runs (5.5); this formal script
# would write to old locations (EXP/runs, formal/, freeze, image tags) or is not part of 5.5.
import pathlib as _v3g_pl  # noqa: E402
if any(_p.name in ('pipeline-v3', 'pipeline-v4', 'pipeline-v6', 'pipeline-v8') and _p.parent.name == 'next-round' for _p in _v3g_pl.Path(__file__).resolve().parents):
    raise SystemExit('refused: %s is disabled under next-round/pipeline-v3, pipeline-v4, pipeline-v6 and pipeline-v8 (use workflow.py only)' % _v3g_pl.Path(__file__).name)
import datetime
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resources as resmod  # noqa: E402
import workflow  # noqa: E402

TEST = '''import mongoose from "mongoose";

describe("chain7 mongo smoke", () => {
\tit("writes and reads through CHAIN7_MONGO_URI", async () => {
\t\tawait mongoose.connect(process.env.CHAIN7_MONGO_URI as string, { dbName: "c7smoke" });
\t\tconst M = mongoose.model("C7Smoke", new mongoose.Schema({ v: Number }));
\t\tawait M.create({ v: 7 });
\t\tconst got = await M.findOne({ v: 7 }).lean();
\t\texpect(got?.v).toBe(7);
\t\tawait mongoose.disconnect();
\t});
});
'''

stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
OUT = workflow.PIPE / 'smoke' / ('mongo-floor-' + stamp)
tdir = OUT.parent / ('mongo-floor-' + stamp + '-tests')
tdir.mkdir(parents=True)
(tdir / 'mongo-smoke.test.ts').write_text(TEST)
P = json.loads(workflow.PROTOCOL_PATH.read_text())
P['functionalFloor']['build']['commands'] = []
P['functionalFloor']['build']['recordOnly'] = []
run = workflow.Run(OUT, P, [], lambda r: None, 'mongo-floor-smoke', 'smoke', {})
run.repo = workflow.SRC_GIT
commit = workflow.src_rev(P['chains']['monitor']['tagPattern'].format(k=0))
run.refs = {'monitor': {1: {'hidden': [str(tdir / 'mongo-smoke.test.ts')], 'hiddenSupport': []}}}
if len(sys.argv) > 1:  # e.g. monitor-1: the real hidden tests of that step on its reference state
    chain, k = sys.argv[1].rsplit('-', 1)
    k = int(k)
    td = workflow.EXP / 'tests' / sys.argv[1]
    commit = workflow.src_rev(P['chains'][chain]['tagPattern'].format(k=k))
    run.refs = {chain: {k: {'hidden': [str(x) for x in sorted(td.glob('*.test.ts'))],
                            'hiddenSupport': [str(x) for x in sorted(td.glob('*.ts')) if not x.name.endswith('.test.ts')]}}}
else:
    chain, k = 'monitor', 1
sampler = resmod.StatsSampler(interval=5)
fl = run.floor(commit, {'chain': chain, 'id': 'smoke'}, k, OUT / 'floor', sampler=sampler)
sampler.stop()
left = subprocess.run(['docker', 'ps', '-a', '--filter', 'name=c7-fmongo', '--format', '{{.Names}}'],
                      capture_output=True, text=True, timeout=20).stdout.split()
leftnet = subprocess.run(['docker', 'network', 'ls', '--filter', 'name=c7-mnet', '--format', '{{.Name}}'],
                         capture_output=True, text=True, timeout=20).stdout.split()
claims = {'needs_mongo_detected': fl.get('needs_mongo') is True,
          'mongo_started': bool((fl.get('mongo') or {}).get('ping', {}).get('ok')),
          'test_passed': (fl.get('hidden') or {}).get('passed') == (fl.get('hidden') or {}).get('total') and not (fl.get('hidden') or {}).get('failing'),
          'mongo_removed': (fl.get('mongo') or {}).get('stopped') is True and (fl.get('mongo') or {}).get('container') not in left,
          'network_removed': (fl.get('mongo') or {}).get('network') not in leftnet,
          'not_oom': not fl.get('oom_killed')}
res = {'commit': commit, 'claims': claims, 'pass': all(claims.values()), 'floor': fl,
       'resources': sampler.summary()}
(OUT / 'RESULT.json').write_text(json.dumps(res, indent=1) + '\n')
print(json.dumps({'pass': res['pass'], 'out': str(OUT), 'claims': claims, 'resources': res['resources'],
                  'seconds': fl.get('seconds')}, indent=1))
sys.exit(0 if res['pass'] else 1)
