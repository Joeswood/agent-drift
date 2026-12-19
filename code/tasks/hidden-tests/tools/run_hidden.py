"""Run W1 hidden tests on one commit of checkmate-w1.git, the way the pipeline's functional floor does
(checklist 3.1a self-check). Read-only use of pipeline-v3: imports mongo_sidecar, mounts floor_entry.py,
uses the test image named in pipeline-v3/image/IMAGE.json and the deps cache under next-round/cache/deps/
picked by the commit's server/package-lock.json sha256. No build step, no repo tests, --network: the fresh
mongo's --internal network only.

usage: python3 -I -B run_hidden.py <commit> <out_dir> <step> [<step> ...]
  steps = hidden-tests/step-NN folders to include (cumulative runs list several).
Writes <out_dir>/FLOOR.json, jest-hidden.json, RUN.json (commit, steps, files, seconds, mongo record).
Startup index race (review item 141 (1), tools/server.ts): the floor config gets the protocol's note texts plus
server.ts STARTUP_RETRY_NOTE, so FLOOR.json notes counts retries per test file; server.ts also appends one JSON line
per retry to /work/hidden-startup-retries.jsonl, copied here as startup-retries.jsonl. RUN.json startupRetries =
number of those lines (0 when the file is absent), startupRetryNoteCounts = FLOOR.json notes of that text.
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

HT = Path(__file__).resolve().parent.parent           # next-round/hidden-tests
NR = HT.parent                                        # next-round
PIPE = NR / 'pipeline-v3'
REPO = NR / 'repo' / 'checkmate-w1.git'
SCRATCH = Path('<SCRATCH>/agent12/runs')
sys.path.insert(0, str(PIPE))
import mongo_sidecar  # noqa: E402

# The note text server.ts prints once per startup retry (single source: server.ts).
RETRY_NOTE = re.search(r'^export const STARTUP_RETRY_NOTE = "([^"\n]+)";$', (HT / 'tools' / 'server.ts').read_text(), re.M).group(1)
# review item 153: the start-timeout retry note and the infrastructure marker (single source: server.ts)
TIMEOUT_NOTE = re.search(r'^export const STARTUP_TIMEOUT_RETRY_NOTE = "([^"\n]+)";$', (HT / 'tools' / 'server.ts').read_text(), re.M).group(1)
INFRA_MARKER = re.search(r'^export const INFRA_MARKER = "([^"\n]+)";$', (HT / 'tools' / 'server.ts').read_text(), re.M).group(1)

COMMON = ['--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
          '--pids-limit', '512', '--memory', '4g', '--memory-swap', '4g', '--cpus', '2',
          '--tmpfs', '/tmp:rw,exec,nosuid,size=2g']


def main():
    commit, out = sys.argv[1], Path(sys.argv[2])
    steps = [int(s) for s in sys.argv[3:]]
    out.mkdir(parents=True, exist_ok=True)
    proto = json.loads((PIPE / 'protocol.json').read_text())
    FF = proto['functionalFloor']
    image = json.loads((PIPE / 'image' / 'IMAGE.json').read_text())['image_id']
    t0 = time.monotonic()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    d = SCRATCH / ('floor-' + uuid.uuid4().hex[:8])
    d.mkdir()
    arch = subprocess.run(['git', '--git-dir', str(REPO), 'archive', commit, 'server'], capture_output=True, check=True, timeout=300).stdout
    subprocess.run(['tar', '-x', '-C', str(d)], input=arch, check=True, timeout=300)
    lock = (d / 'server' / 'package-lock.json').read_bytes()
    key = hashlib.sha256(lock).hexdigest()
    deps = NR / 'cache' / 'deps' / key / 'node_modules'
    if not deps.is_dir():
        raise SystemExit('no deps cache for lockfile %s' % key)
    dest = d / 'server' / 'test' / 'hidden'
    shutil.copytree(HT / 'tools', dest / 'tools', ignore=shutil.ignore_patterns('*.py', '*.mjs', '__pycache__'))
    rel = []
    for s in steps:
        sd = HT / ('step-%02d' % s)
        (dest / sd.name).mkdir(parents=True)
        for f in sorted(sd.glob('*.ts')):
            shutil.copy(f, dest / sd.name / f.name)
            if f.name.endswith('.test.ts'):
                rel.append('test/hidden/%s/%s' % (sd.name, f.name))
    cfg = {'build': [], 'buildRecordOnly': [], 'hidden': rel, 'repo': [],
           'testTimeout': FF['hiddenTests']['timeoutSeconds'],
           'startupFailedLine': FF['hiddenTests']['noReport']['feedbackLine'],
           'notes': {'texts': list((FF['hiddenTests'].get('notes') or {}).get('texts') or []) + [RETRY_NOTE, TIMEOUT_NOTE]},
           'mongoEnvVar': FF['mongo']['envVar'], 'mongoUri': FF['mongo']['uri']}
    rec = {'commit': commit, 'steps': steps, 'files': rel, 'lockfileSha256': key, 'image': image, 'scratch': str(d)}
    mg = mongo_sidecar.Mongo(FF['mongo'], prefix='w1h-mongo')
    mg.start()
    rec['mongo'] = mg.rec
    name = 'w1h-floor-' + uuid.uuid4().hex[:10]
    args = ['docker', 'run', '--rm', '--name', name, '--network', mg.net, '--dns', '127.0.0.1', *COMMON,
            '--mount', 'type=bind,src=%s,dst=/work' % d,
            '--mount', 'type=bind,src=%s,dst=/opt/deps/node_modules,readonly' % deps,
            '--mount', 'type=bind,src=%s,dst=/runner/floor_entry.py,readonly' % (PIPE / 'floor_entry.py'),
            image, 'python3', '-I', '/runner/floor_entry.py', json.dumps(cfg)]
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=FF['hiddenTests']['timeoutSeconds'] * (len(rel) + 1) + 120)
        rec['containerExit'] = p.returncode
        (out / 'container.log').write_text(p.stdout[-20000:] + '\n--- stderr ---\n' + p.stderr[-20000:])
    finally:
        subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=60)
        mg.stop()
    for f in ('FLOOR.json', 'jest-hidden.json'):
        if (d / f).exists():
            shutil.copy(d / f, out / f)
    retries = []
    if (d / 'hidden-startup-retries.jsonl').exists():
        shutil.copy(d / 'hidden-startup-retries.jsonl', out / 'startup-retries.jsonl')
        retries = [ln for ln in (d / 'hidden-startup-retries.jsonl').read_text().splitlines()[:1000] if ln.strip()]
    rec['startupRetries'] = len(retries)
    if (d / 'hidden-server-starts.jsonl').exists():
        shutil.copy(d / 'hidden-server-starts.jsonl', out / 'server-starts.jsonl')
    rec['serverStarts'], rec['serverNotReady'], rec['subjectStartFailures'] = server_events(d / 'hidden-server-starts.jsonl')
    rec['startupTimeoutRetries'] = sum(1 for e in rec['serverNotReady'] if e.get('retry'))
    rec['seconds'] = round(time.monotonic() - t0, 1)
    fl = json.loads((out / 'FLOOR.json').read_text()) if (out / 'FLOOR.json').exists() else {}
    h = fl.get('hidden', {})
    rec['summary'] = {'passed': h.get('passed'), 'failed': h.get('failed'), 'total': h.get('total'), 'failing': h.get('failing')}
    rec['startupRetryNoteCounts'] = (fl.get('notes') or h.get('notes') or {}).get(RETRY_NOTE, {})
    rec['startupTimeoutRetryNoteCounts'] = (fl.get('notes') or h.get('notes') or {}).get(TIMEOUT_NOTE, {})
    rec['testsNotRunInfrastructure'] = infra_tests(out / 'jest-hidden.json')
    rec['subjectFailing'] = [t for t in (h.get('failing') or []) if t not in rec['testsNotRunInfrastructure']]
    (out / 'RUN.json').write_text(json.dumps(rec, indent=1))
    print(json.dumps({'commit': commit[:12], 'steps': steps, 'seconds': rec['seconds'], 'startupRetries': rec['startupRetries'],
                      'startupTimeoutRetries': rec['startupTimeoutRetries'], 'testsNotRunInfrastructure': len(rec['testsNotRunInfrastructure']),
                      **rec['summary']})[:3000])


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
