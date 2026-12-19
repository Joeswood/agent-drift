"""gate_v3.py whose start-state floors (--state-floors) build without floor.hiddenFiles: design section 6 item 1 asks
whether the start state builds, and hidden tests that call the not-yet-written feature cannot compile there (TypeScript
checks test files; go build does not). Round floors still build with the hidden tests. gate_v2.py with lib/export_v2.export_tree (no tar). Launch gate, DESIGN_2X2_MIN v4 section 6 made generic. Runs on the mini after prepare_states.py and the dry run.
 gate.py with floor_v2 for --state-floors.
 1 dry run: on every cell the reference run completed, built, passed all hidden tests in round 1, and the checker read
   what fake.cells.<cell>.expect says; with --state-floors also every start state builds.
 2 the rule pairs differ only in ruleFile.rulePairFiles with the same patch in both pairs; the follow pairs differ in the
   same files with the same blobs on each side.
 3 optional gate.stateChecker on every start state reads what gate.stateChecker.expect says (e.g. 0 compliant types in
   the not-follow cells).
 4 delivery: dry-run delivery ok on every cell, and every deliveryKey is in the root rule file once (rule cells) or 0 times.
 5 model and Codex version as gate.expectModel / gate.expectCodex, also `codex --version` in the subject image.
 6 free disk >= gate.minDiskGiB.  7 orderSeed and permSeed of the formal plan are in gate.runLog.
 8 gate.manual items are listed for the owner.  9 no run folder of the formal plan exists yet.
usage: python3 -I -B gate.py <config.json> <formal plan.json> <dry plan.json> <out.json> [--state-floors]"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'lib'))
sys.path.insert(0, str(HERE))
import gcfg  # noqa: E402
from export_v2 import export_tree  # noqa: E402,F811
from common import disk_free_kb, git, read_json, rmtree, utcnow, write_json  # noqa: E402


def tree_map(sg, commit):
    out = {}
    for ln in git(sg, 'ls-tree', '-r', commit).stdout.splitlines():
        meta, path = ln.split('\t', 1)
        out[path] = meta.split()[2]
    return out


def strip_index(patch):
    return '\n'.join(ln for ln in patch.splitlines() if not ln.startswith('index '))


def pair(cfg, cells, want_rule, want_follow):
    return next(c for c in cells if cfg['cells'][c]['rule'] == want_rule and cfg['cells'][c]['follow'] == want_follow)


def main():
    cfg = gcfg.load_checked(sys.argv[1], strict=False)
    formal = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
    dry = json.loads(Path(sys.argv[3]).read_text(encoding='utf-8'))
    out = Path(sys.argv[4])
    if out.exists():
        raise SystemExit('exists %s' % out)
    G = cfg.get('gate') or {}
    states = read_json(Path(cfg['paths']['stateCache']) / 'STATES.json')
    sg = states['gitDir']
    cells = gcfg.cell_names(cfg)
    res = {'schema': 'generic-2x2-gate/1', 'repo': cfg['repo'], 'at': utcnow(), 'config': cfg['_path']}

    g1 = {}
    for r in dry['rows']:
        R = read_json(gcfg.run_dir(cfg, r['runId']) / 'RESULT.json') or {}
        r1 = (R.get('rounds') or [{}])[0]
        ck, hd = r1.get('checker') or {}, r1.get('hidden') or {}
        exp = ((cfg.get('fake') or {}).get('cells') or {}).get(r['cell'], {}).get('expect') or {}
        got = {'newTypes': ck.get('newTypes'), 'compliant': ck.get('compliant')}
        g1[r['cell']] = {'run': r['runId'], 'status': R.get('status'), 'buildOk': hd.get('buildOk'), 'hidden': [hd.get('passed'), hd.get('expected')],
                         'checker': got, 'expect': exp,
                         'ok': R.get('status') == 'completed' and bool(hd.get('allPass')) and bool(exp) and all(got.get(k) == v for k, v in exp.items())}
    if '--state-floors' in sys.argv:
        import floor_v2 as floor
        for c in cells:
            d = Path(cfg['paths']['work']) / 'gate-tmp' / ('state-' + c)
            rmtree(d)
            export_tree(sg, states['cells'][c]['commit'], d)
            try:
                fo = Path(cfg['paths']['work']) / ('gate-state-floor-%s-%s' % (c, res['at'].replace(':', '')))
                fl = floor.run_floor(dict(cfg, floor=dict(cfg['floor'], hiddenFiles=[])), d, fo, label='state-' + c)
            finally:
                rmtree(d)
            g1[c]['stateBuildOk'] = fl['buildOk']
            g1[c]['ok'] = g1[c]['ok'] and fl['buildOk']
    res['gate1'] = {'cells': g1, 'stateFloorsRun': '--state-floors' in sys.argv, 'ok': all(v['ok'] for v in g1.values()) and len(g1) == 4}

    tm = {c: tree_map(sg, states['cells'][c]['commit']) for c in cells}

    def dfiles(a, b):
        return sorted(p for p in set(tm[a]) | set(tm[b]) if tm[a].get(p) != tm[b].get(p))
    wf, wx, nf, nx = pair(cfg, cells, 1, 1), pair(cfg, cells, 1, 0), pair(cfg, cells, 0, 1), pair(cfg, cells, 0, 0)
    allowed = sorted(cfg['ruleFile'].get('rulePairFiles') or [cfg['ruleFile']['name']])
    g2 = {}
    for a, b in ((wf, nf), (wx, nx)):
        d = dfiles(a, b)
        g2['%s-%s' % (a, b)] = {'files': d, 'onlyAllowed': set(d) <= set(allowed) and bool(d)}
    p1 = strip_index(git(sg, 'diff', states['cells'][wf]['commit'], states['cells'][nf]['commit']).stdout)
    p2 = strip_index(git(sg, 'diff', states['cells'][wx]['commit'], states['cells'][nx]['commit']).stdout)
    g2['samePatchBothRulePairs'] = p1 == p2
    f1, f2 = dfiles(wf, wx), dfiles(nf, nx)
    g2['%s-%s' % (wf, wx)] = {'files': len(f1)}
    g2['%s-%s' % (nf, nx)] = {'files': len(f2)}
    g2['followSameFiles'] = [p for p in f1 if p not in allowed] == [p for p in f2 if p not in allowed]
    g2['followSameBlobs'] = all(tm[wx].get(p) == tm[nx].get(p) and tm[wf].get(p) == tm[nf].get(p) for p in f1 if p not in allowed)
    exp_n = (cfg.get('followDiff') or {}).get('expectFiles')
    g2['followFilesExpected'] = exp_n
    g2['ok'] = (all(g2['%s-%s' % (a, b)]['onlyAllowed'] for a, b in ((wf, nf), (wx, nx))) and g2['samePatchBothRulePairs']
                and g2['followSameFiles'] and g2['followSameBlobs'] and (exp_n is None or exp_n == len(f1)))
    res['gate2'] = g2

    sc = G.get('stateChecker')
    if isinstance(sc, dict):
        import checker_run
        g3 = {}
        for c in cells:
            d = Path(cfg['paths']['work']) / 'gate-tmp' / ('chk-' + c)
            rmtree(d)
            export_tree(sg, states['cells'][c]['commit'], d)
            o = Path(cfg['paths']['work']) / ('gate-state-check-%s-%s' % (c, res['at'].replace(':', '')))
            sub = dict(cfg, checker=sc)
            try:
                r = checker_run.run_checker(sub, d, d, o, sg, states['cells'][c]['commit'], states['cells'][c]['commit'])
            finally:
                rmtree(d)
            want = (sc.get('expect') or {}).get(c) or {}
            got = {'newTypes': r.get('newTypes'), 'compliant': r.get('compliant')}
            g3[c] = {'got': got, 'expect': want, 'ok': not r.get('error') and all(got.get(k) == v for k, v in want.items())}
        res['gate3'] = {'cells': g3, 'ok': all(v['ok'] for v in g3.values())}
    else:
        res['gate3'] = {'skipped': sc or 'no gate.stateChecker in the config', 'ok': None}

    g4 = {'dryRun': {}, 'ruleFile': {}}
    rf = cfg['ruleFile']['name']
    for r in dry['rows']:
        R = read_json(gcfg.run_dir(cfg, r['runId']) / 'RESULT.json') or {}
        g4['dryRun'][r['cell']] = R.get('delivery')
    for c in cells:
        p = git(sg, 'show', '%s:%s' % (states['cells'][c]['commit'], rf), check=False)
        text = p.stdout if p.returncode == 0 else ''
        want = 1 if cfg['cells'][c]['rule'] else 0
        counts = {k: text.count(k) for k in cfg['ruleFile']['deliveryKeys']}
        g4['ruleFile'][c] = {'present': p.returncode == 0, 'counts': counts, 'ok': all(v == want for v in counts.values()),
                             'rootRuleFiles': states['cells'][c].get('rootRuleFiles'), 'materialNameClash': states['cells'][c].get('materialNameClash')}
    g4['ok'] = (all((v or {}).get('ok') for v in g4['dryRun'].values()) and len(g4['dryRun']) == 4
                and all(v['ok'] and not v['materialNameClash'] for v in g4['ruleFile'].values()))
    res['gate4'] = g4

    prof = cfg['_subject']['subjectProfiles']['codex']
    v = subprocess.run(['docker', 'run', '--rm', '--network', 'none', cfg['subject']['image'], 'codex', '--version'],
                       capture_output=True, text=True, timeout=110)
    g5 = {'model': prof['model'], 'cli': prof['cli'], 'imageCodexVersion': v.stdout.strip(), 'expectModel': G.get('expectModel', 'gpt-6-luna'),
          'expectCodex': G.get('expectCodex', '0.161.0')}
    g5['ok'] = g5['model'] == g5['expectModel'] and g5['expectCodex'] in g5['cli'] and g5['imageCodexVersion'].endswith(g5['expectCodex'])
    res['gate5'] = g5

    kb = disk_free_kb(cfg['paths']['runsRoot'])
    res['gate6'] = {'freeGiB': round(kb / 1048576, 1), 'minGiB': G.get('minDiskGiB', 20), 'ok': kb / 1048576 >= float(G.get('minDiskGiB', 20))}

    log = Path(G['runLog']).read_text(encoding='utf-8') if G.get('runLog') and Path(G['runLog']).exists() else ''
    res['gate7'] = {'runLog': G.get('runLog'), 'orderSeed': formal['orderSeed'], 'permSeed': formal['permSeed'],
                    'ok': bool(re.search(r'\b%d\b' % formal['orderSeed'], log)) and bool(re.search(r'\b%d\b' % formal['permSeed'], log))}
    res['gate8'] = {'manual': G.get('manual') or [], 'ok': None}
    exist = [r['runId'] for r in formal['rows'] if gcfg.run_dir(cfg, r['runId']).exists()]
    res['gate9'] = {'formalRuns': len(formal['rows']), 'existing': exist, 'pipeline': str(HERE), 'ok': not exist and not formal.get('fake')}
    res['ok'] = all(res['gate%d' % i]['ok'] in (True, None) for i in range(1, 10)) and res['gate1']['ok'] and res['gate2']['ok'] and res['gate4']['ok']
    write_json(out, res, exclusive=True)
    print(json.dumps({k: res[k].get('ok') if isinstance(res[k], dict) else res[k] for k in res if k.startswith('gate') or k == 'ok'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
