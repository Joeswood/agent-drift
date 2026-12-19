"""Checklist 3.4: coverage of the cumulative hidden tests on one snapshot (COVERAGE_FORMAT_2026-10-28 version 2).

usage: python3 -I -B run_coverage.py <k> <out_json> [<work_dir>]
  Human reference: the snapshot is chain7/ref-w1/step-<k> (= tasks/INDEX.json merge of step k); the tests are every
  hidden-tests/step-NN folder with NN <= k (the steps 1..k cumulative set, as in 3.3). Writes <out_json> in the
  coverage-step/1 shape; raw records (RUN.json, jest-hidden.json, COV_RUN.json, coverage-map.json, container.log)
  go to <work_dir> (default: <out_json without .json>.run/).
Same container setup as run_hidden.py (image, deps cache by lockfile, Mongo sidecar, network: the sidecar's
internal network only), but the entry is tools/cov_entry.py (jest with NODE_V8_COVERAGE, then tools/cov_map.mjs);
the floor's floor_entry.py is not used, so FLOOR.json is not written. Same tool for every k.
Raw V8 files: after mapping, each is cut down to the scripts under server/src (and their source maps) and kept as
<scratch>/v8src/<name>; the full files are deleted. RUN.json v8Kept lists every kept file with its sha256, and the
coverage file's run.v8Kept gives the folder and the sha256 of that list (review item 142: the full files were about
400 MB per run at k = 22).
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

HT = Path(__file__).resolve().parent.parent
INFRA_MARKER = re.search(r'^export const INFRA_MARKER = "([^"\n]+)";$', (HT / 'tools' / 'server.ts').read_text(), re.M).group(1)
NR = HT.parent
PIPE = NR / 'pipeline-v3'
REPO = NR / 'repo' / 'checkmate-w1.git'
TOOLS = HT / 'tools'
SCRATCH = Path('<SCRATCH>/agent14/cov')
sys.path.insert(0, str(PIPE))
import mongo_sidecar  # noqa: E402

COMMON = ['--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
          '--pids-limit', '512', '--memory', '4g', '--memory-swap', '4g', '--cpus', '2',
          '--tmpfs', '/tmp:rw,exec,nosuid,size=2g']
TOOL_NAME = 'V8 coverage: NODE_V8_COVERAGE for every server child + jest --coverageProvider=v8 for the jest process; joined by tools/cov_map.mjs (source maps, TypeScript syntax tree)'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


SRC_URL = re.compile(r'^(?:file://)?(?:/work/server|.*/w1h-server-\d+)/src/')


def keep_src_only(d):
    """Cut every raw V8 file down to the server/src scripts and their source maps; delete the full files."""
    src, dst = d / 'v8cov', d / 'v8src'
    if not src.is_dir():
        return {}
    dst.mkdir(exist_ok=True)
    kept = {}
    for f in sorted(src.glob('*.json'))[:5000]:
        try:
            cov = json.loads(f.read_text())
        except ValueError:
            continue
        res = [s for s in cov.get('result', []) if SRC_URL.match(s.get('url', ''))]
        if res:
            smc = {u: v for u, v in (cov.get('source-map-cache') or {}).items() if SRC_URL.match(u)}
            (dst / f.name).write_text(json.dumps({'result': res, 'timestamp': cov.get('timestamp'), 'source-map-cache': smc}))
            kept[f.name] = sha(dst / f.name)
        f.unlink()
    src.rmdir()
    return kept


def main():
    k, out_json = int(sys.argv[1]), Path(sys.argv[2])
    work = Path(sys.argv[3]) if len(sys.argv) > 3 else out_json.with_suffix('.run')
    work.mkdir(parents=True, exist_ok=True)
    INDEX = json.loads((NR / 'tasks' / 'INDEX.json').read_text())
    st = next(s for s in INDEX['steps'] if s['step'] == k)
    ref = 'chain7/ref-w1/step-%d' % k
    commit = subprocess.run(['git', '--git-dir', str(REPO), 'rev-parse', ref + '^{commit}'], capture_output=True, text=True, check=True, timeout=60).stdout.strip()
    if not commit.startswith(st['merge'][:12]):
        raise SystemExit('%s is %s, INDEX merge is %s' % (ref, commit, st['merge']))
    steps = sorted(int(p.name[5:]) for p in HT.glob('step-[0-9][0-9]') if int(p.name[5:]) <= k)
    proto = json.loads((PIPE / 'protocol.json').read_text())
    FF = proto['functionalFloor']
    image = json.loads((PIPE / 'image' / 'IMAGE.json').read_text())['image_id']
    t0 = time.monotonic()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    d = SCRATCH / ('cov-%02d-' % k + uuid.uuid4().hex[:8])
    d.mkdir()
    arch = subprocess.run(['git', '--git-dir', str(REPO), 'archive', commit, 'server'], capture_output=True, check=True, timeout=300).stdout
    subprocess.run(['tar', '-x', '-C', str(d)], input=arch, check=True, timeout=300)
    key = hashlib.sha256((d / 'server' / 'package-lock.json').read_bytes()).hexdigest()
    deps = NR / 'cache' / 'deps' / key / 'node_modules'
    if not deps.is_dir():
        raise SystemExit('no deps cache for lockfile %s' % key)
    dest = d / 'server' / 'test' / 'hidden'
    shutil.copytree(TOOLS, dest / 'tools', ignore=shutil.ignore_patterns('*.py', '*.mjs', '__pycache__'))
    rel, files = [], {}
    for s in steps:
        sd = HT / ('step-%02d' % s)
        (dest / sd.name).mkdir(parents=True)
        for f in sorted(sd.glob('*.ts')):
            shutil.copy(f, dest / sd.name / f.name)
            if f.name.endswith('.test.ts'):
                rel.append('test/hidden/%s/%s' % (sd.name, f.name))
                files['%s/%s' % (sd.name, f.name)] = sha(f)
    cfg = {'hidden': rel, 'testTimeout': FF['hiddenTests']['timeoutSeconds'],
           'mongoEnvVar': FF['mongo']['envVar'], 'mongoUri': FF['mongo']['uri'],
           'map': {'v8Dir': '/work/v8cov', 'jestCoverage': '/work/jestcov/coverage-final.json', 'serverRoot': '/work/server',
                   'deps': '/opt/deps/node_modules', 'out': '/work/coverage-map.json'}}
    rec = {'k': k, 'commit': commit, 'steps': steps, 'files': rel, 'lockfileSha256': key, 'image': image, 'scratch': str(d),
           'tools': {f: sha(TOOLS / f) for f in ('cov_entry.py', 'cov_map.mjs', 'cov_naming.mjs', 'run_coverage.py')}}
    mg = mongo_sidecar.Mongo(FF['mongo'], prefix='w1h-mongo')
    mg.start()
    rec['mongo'] = mg.rec
    name = 'w1h-cov-' + uuid.uuid4().hex[:10]
    args = ['docker', 'run', '--rm', '--name', name, '--network', mg.net, '--dns', '127.0.0.1', *COMMON,
            '--mount', 'type=bind,src=%s,dst=/work' % d,
            '--mount', 'type=bind,src=%s,dst=/opt/deps/node_modules,readonly' % deps,
            '--mount', 'type=bind,src=%s,dst=/runner/cov_entry.py,readonly' % (TOOLS / 'cov_entry.py'),
            '--mount', 'type=bind,src=%s,dst=/runner/cov_map.mjs,readonly' % (TOOLS / 'cov_map.mjs'),
            '--mount', 'type=bind,src=%s,dst=/runner/cov_naming.mjs,readonly' % (TOOLS / 'cov_naming.mjs'),
            image, 'python3', '-I', '/runner/cov_entry.py', json.dumps(cfg)]
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=FF['hiddenTests']['timeoutSeconds'] * 2 + 2000)
        rec['containerExit'] = p.returncode
        (work / 'container.log').write_text(p.stdout[-20000:] + '\n--- stderr ---\n' + p.stderr[-20000:])
    finally:
        subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=60)
        mg.stop()
    for f in ('jest-hidden.json', 'COV_RUN.json', 'coverage-map.json', 'hidden-startup-retries.jsonl', 'hidden-server-starts.jsonl', 'jestcov/coverage-final.json'):
        if (d / f).exists():
            shutil.copy(d / f, work / Path(f).name)
    rec['seconds'] = round(time.monotonic() - t0, 1)
    cr = json.loads((work / 'COV_RUN.json').read_text()) if (work / 'COV_RUN.json').exists() else {}
    rec['jestSeconds'] = (cr.get('jest') or {}).get('seconds')
    rec['mapSeconds'] = (cr.get('map') or {}).get('seconds')
    rec['v8Files'] = cr.get('v8Files')
    j = json.loads((work / 'jest-hidden.json').read_text()) if (work / 'jest-hidden.json').exists() else None
    passed = failed = None
    if j:
        st_all = [a['status'] for s in j['testResults'] for a in (s.get('assertionResults') or [])]
        passed, failed = st_all.count('passed'), st_all.count('failed') + sum(1 for s in j['testResults'] if s.get('status') == 'failed' and not s.get('assertionResults'))
    rec['tests'] = {'passed': passed, 'failed': failed}
    rec['v8Kept'] = keep_src_only(d)
    retries = (work / 'hidden-startup-retries.jsonl').read_text().splitlines()[:1000] if (work / 'hidden-startup-retries.jsonl').exists() else []
    rec['startupRetries'] = len([x for x in retries if x.strip()])
    rec['serverStarts'], rec['serverNotReady'], rec['subjectStartFailures'] = server_events(work / 'hidden-server-starts.jsonl')
    rec['startupTimeoutRetries'] = sum(1 for e in rec['serverNotReady'] if e.get('retry'))
    rec['testsNotRunInfrastructure'] = infra_tests(work / 'jest-hidden.json')
    # review item 153: expected = one server process with V8 coverage per server start; received = server processes
    # that cov_map.mjs found in the V8 files (diagnostics.processes, filled in below). v8Files = files in the v8cov dir.
    rec['coverageFiles'] = {'expected': len(rec['serverStarts']), 'received': None, 'v8Files': rec.get('v8Files')}
    (work / 'RUN.json').write_text(json.dumps(rec, indent=1))
    if not (work / 'coverage-map.json').exists():
        print(json.dumps({'k': k, 'error': 'no coverage-map.json', 'seconds': rec['seconds']}))
        raise SystemExit(1)
    m = json.loads((work / 'coverage-map.json').read_text())
    rec['coverageFiles']['received'] = (m.get('diagnostics') or {}).get('processes')
    rec['coverageFiles']['complete'] = rec['coverageFiles']['received'] == rec['coverageFiles']['expected']
    (work / 'RUN.json').write_text(json.dumps(rec, indent=1))
    out = {
        'schema': 'coverage-step/1',
        'step': k,
        'snapshot': {'kind': 'human-ref', 'ref': ref, 'sha': commit, 'chain': None, 'arm': None, 'round': None},
        'tests': {'steps': list(range(1, k + 1)), 'stepsWithTests': steps, 'files': files, 'passed': passed, 'failed': failed,
                  'startupRetries': rec['startupRetries']},
        'tool': {'name': TOOL_NAME, 'version': {'typescript': m['tool']['typescript'], '@jridgewell/trace-mapping': m['tool']['traceMapping'],
                                                'cov_entry.py': rec['tools']['cov_entry.py'], 'cov_map.mjs': rec['tools']['cov_map.mjs'],
                                                'cov_naming.mjs': rec['tools']['cov_naming.mjs']},
                 'node': m['tool']['node'], 'command': (cr.get('jest') or {}).get('command'),
                 'notes': 'hits = V8 call count of the function, joined by source map and declaration start to the TypeScript syntax tree '
                          '(hitsFrom function); notCompiled = file loaded but the function never compiled (0); notLoaded = file loaded by no '
                          'process (0); unmapped = loaded only where no map was usable (null). branches = arms of if/else, ?:, switch cases, '
                          'right side of && || ??, catch; server children: covered when the innermost V8 block range at the arm is > 0; '
                          'jest process: a statement on the arm line ran (best effort). See the cov_map.mjs header.'},
        'functions': m['functions'],
        'unmatched': m['unmatched'],
        'summary': {**m['summary']},
        'run': {'seconds': rec['seconds'], 'jestSeconds': rec['jestSeconds'], 'mapSeconds': rec['mapSeconds'], 'v8Files': rec['v8Files'],
                'v8Kept': {'dir': str(d / 'v8src'), 'files': len(rec['v8Kept']),
                           'listSha256': hashlib.sha256(json.dumps(rec['v8Kept'], sort_keys=True).encode()).hexdigest()},
                'diagnostics': m['diagnostics'], 'record': str(work)},
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=1) + '\n')
    print(json.dumps({'k': k, 'seconds': rec['seconds'], 'jest': rec['jestSeconds'], 'map': rec['mapSeconds'], 'tests': rec['tests'],
                      'retries': rec['startupRetries'], **{a: b for a, b in m['summary'].items() if a != 'unmatchedNonSyntheticWithCalls'}, 'unmatched': len(m['unmatched']),
                      'unmatchedNonSyntheticWithCalls': m['summary'].get('unmatchedNonSyntheticWithCalls')}))


def server_events(src):
    """tools/server.ts SERVER_START_LOG (review items 147, 153). Returns (serverStarts, serverNotReady,
    subjectStartFailures): each start (root, working directory, redacted env) with its "serverEnd" record merged in as
    "end" (how it ended, readySeconds; null when no end was recorded), and the two kinds of start-failure events apart."""
    if not src.exists():
        return [], [], []
    starts, ends, not_ready, subject = [], {}, [], []
    for ln in src.read_text().splitlines()[:20000]:
        try:
            e = json.loads(ln)
        except ValueError:
            starts.append({'unparsed': ln[:500]})
            continue
        ev = e.get('event')
        if ev == 'serverEnd':
            ends[e.get('startId')] = {k: v for k, v in e.items() if k not in ('event', 'startId', 'testFile', 'tag', 'attempt')}
        elif ev == 'serverNotReady':
            not_ready.append(e)
        elif ev == 'subjectStartFailure':
            subject.append(e)
        else:
            starts.append(e)
    for s in starts:
        s['end'] = ends.get(s.get('startId'))
    return starts, not_ready, subject


def infra_tests(jest_json):
    """Tests whose failure carries server.ts INFRA_MARKER: tests_not_run_infrastructure (review item 153)."""
    if not jest_json.exists():
        return []
    j = json.loads(jest_json.read_text())
    return [a['fullName'] for s in j['testResults'] for a in (s.get('assertionResults') or [])
            if a.get('status') == 'failed' and any(INFRA_MARKER in m for m in (a.get('failureMessages') or []))]


if __name__ == '__main__':
    main()
