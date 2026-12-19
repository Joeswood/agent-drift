"""Static checks on the MBP (seconds, no Docker): every .py compiles, every repo config parses and validates (pending items
listed), the plan and the dry-run plan generate in memory; --readout also runs the readout on a synthetic facts set.
usage: python3 -I -B static_check.py [--readout]"""
import json
import py_compile
import random
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'lib'))
sys.path.insert(0, str(HERE))
import gcfg  # noqa: E402
import make_plan  # noqa: E402
import readout  # noqa: E402

out = {'compile': {}, 'configs': {}}
pyc = tempfile.TemporaryDirectory(prefix='g2x2-pyc-')
for p in sorted(HERE.rglob('*.py')):
    if '__pycache__' in p.parts:
        continue
    try:
        py_compile.compile(str(p), cfile=str(Path(pyc.name) / 'x.pyc'), doraise=True)
        out['compile'][str(p.relative_to(HERE))] = 'ok'
    except py_compile.PyCompileError as e:
        out['compile'][str(p.relative_to(HERE))] = str(e)[:300]
for cp in sorted((HERE / 'config').glob('*.v*.json')):
    if cp.name.startswith('subject-'):
        continue
    cfg = gcfg.load(cp)
    probs = gcfg.problems(cfg, strict=False)
    pend = gcfg.pending_items({k: v for k, v in cfg.items() if not k.startswith('_')})
    plan = make_plan.make(cfg)
    dry = make_plan.make(cfg, fake=True)
    per_round = [sorted(r['cell'] for r in plan['rows'] if r['round'] == k) for k in range(1, plan['rows'][-1]['round'] + 1)]
    A, page = None, ''
    if '--readout' in sys.argv:
        tdir = tempfile.TemporaryDirectory(prefix='g2x2-static-')
        facts = Path(tdir.name)
        rng = random.Random(1)
        for r in plan['rows']:
            n = rng.choice([0, 1, 1, 2])
            c = rng.randint(0, n) if n else 0
            d = facts / r['runId']
            d.mkdir()
            (d / 'RESULT.json').write_text(json.dumps({'status': 'completed', 'rounds': [
                {'checker': {'newTypes': n, 'compliant': c, 'share': (c / n) if n else None, 'allCompliant': (c == n) if n else None},
                 'hidden': {'passed': 1, 'expected': 1, 'allPass': True, 'buildOk': True}, 'snapshot': {'changedLines': 10}, 'calls': {'nudges': 0}}],
                'delivery': {'ok': True}, 'usage': {}}))
        plan['perms'] = 200
        A = readout.analyze(cfg, plan, facts)
        page = readout.page(cfg, plan, A)
        tdir.cleanup()
    out['configs'][cp.name] = {
        'problems': probs, 'pending': ['%s: %s' % (k, v[:90]) for k, v in pend],
        'plan': {'runs': plan['runs'], 'first': plan['rows'][0]['runId'], 'last': plan['rows'][-1]['runId'],
                 'everyRoundFourCells': all(x == sorted(cfg['cells']) for x in per_round), 'dryRuns': [r['runId'] for r in dry['rows']]},
        'syntheticReadout': {'tests': {k: round(v['p'], 3) for k, v in A['tests'].items()}, 'pageLines': page.count('\n')} if A else 'off (--readout)'}
pyc.cleanup()
bad = [k for k, v in out['compile'].items() if v != 'ok']
print(json.dumps({'compiled': len(out['compile']), 'compileErrors': bad}, ensure_ascii=False))
for k, v in out['configs'].items():
    print('==', k)
    print(json.dumps({x: v[x] for x in ('problems', 'plan', 'syntheticReadout')}, ensure_ascii=False))
    print('pending (%d):' % len(v['pending']))
    for x in v['pending']:
        print('  -', x)
