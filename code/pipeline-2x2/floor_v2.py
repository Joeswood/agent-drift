"""floor.py plus infrastructure recognition: floor.infraPatterns (regexes from the repo config) are searched in every
log of the floor; a match, a container exit or a timeout sets infrastructure. TMPDIR is a fresh folder per floor call.
Hidden-test floor for one snapshot: prep, build and hidden tests in the repo test image (network none), results parsed
on the host. usage (state check): python3 -I -B floor.py <config.json> <snapshot dir> <out dir>"""
import json
import re
import shlex
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
import gcfg  # noqa: E402
from common import utcnow, write_json  # noqa: E402

WORK = '/tmp/w'


def inner_script(F, tmpdir):
    lines = ['#!/bin/bash', 'set -u', 'mkdir -p %s && export TMPDIR=%s' % (tmpdir, tmpdir), 'cp -a /snap %s || exit 90' % WORK]
    for h in F.get('hiddenFiles') or []:
        dst = h['dst'] if h['dst'].startswith('/') else WORK + '/' + h['dst']
        lines.append('mkdir -p %s && cp -a /hidden-src/%s/. %s/ || exit 91' % (shlex.quote(str(Path(dst))), h['name'], shlex.quote(dst))
                     if h.get('isDir') else
                     'mkdir -p %s && cp -a /hidden-src/%s %s || exit 91' % (shlex.quote(str(Path(dst).parent)), h['name'], shlex.quote(dst)))
    lines.append('step() { local n=$1 d=$2; shift 2; local t0=$(date +%s); (cd "$d" && bash -c "$*") > /out/$n.log 2>&1; local rc=$?; '
                 'printf \'{"step":"%s","exit":%d,"seconds":%d}\\n\' "$n" $rc $(( $(date +%s) - t0 )) >> /out/STEPS.jsonl; return $rc; }')
    for i, c in enumerate(F.get('prep') or []):
        lines.append('step prep%d %s %s' % (i + 1, WORK, shlex.quote(c)))
    for i, c in enumerate(F['build']):
        lines.append('step build%d %s %s' % (i + 1, WORK, shlex.quote(c)))
    H = F['hidden']
    cwd = H.get('cwd') or WORK
    lines.append('step hidden %s %s' % (shlex.quote(cwd), shlex.quote(H['command'])))
    lines.append('exit 0')
    return '\n'.join(lines) + '\n'


def parse_go_test_json(text):
    res = {}
    for ln in text.splitlines():
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        t = e.get('Test')
        if t and '/' not in t and e.get('Action') in ('pass', 'fail', 'skip'):
            res[t] = e['Action']
    return res


def parse_vitest_json(text):
    res = {}
    try:
        d = json.loads(text)
    except ValueError:
        return res
    for f in d.get('testResults') or []:
        for a in f.get('assertionResults') or []:
            name = a.get('fullName') or ' '.join((a.get('ancestorTitles') or []) + [a.get('title') or ''])
            st = a.get('status')
            res[name] = {'passed': 'pass', 'failed': 'fail', 'skipped': 'skip', 'pending': 'skip', 'todo': 'skip'}.get(st, st)
    return res


PARSERS = {'go_test_json': parse_go_test_json, 'vitest_json': parse_vitest_json}


def summarize(F, out):
    steps = []
    p = out / 'STEPS.jsonl'
    if p.exists():
        for ln in p.read_text().splitlines():
            try:
                steps.append(json.loads(ln))
            except ValueError:
                pass
    by = {s['step']: s for s in steps}
    prep_ok = all(by.get('prep%d' % (i + 1), {}).get('exit') == 0 for i in range(len(F.get('prep') or [])))
    build_ok = prep_ok and all(by.get('build%d' % (i + 1), {}).get('exit') == 0 for i in range(len(F['build'])))
    H = F['hidden']
    rf = out / Path(H.get('resultFile') or 'hidden.log').name
    text = rf.read_text(errors='replace') if rf.exists() else ''
    tests = PARSERS[H['parser']](text) if text else {}
    expected = list(H['expectedTests'])
    missing = [t for t in expected if t not in tests]
    extra = sorted(t for t in tests if t not in expected)
    passed = [t for t in expected if tests.get(t) == 'pass']
    failing = [t for t in expected if tests.get(t) != 'pass']
    return {'prepOk': prep_ok, 'buildOk': build_ok, 'hiddenRan': 'hidden' in by, 'hiddenExit': by.get('hidden', {}).get('exit'),
            'steps': steps, 'tests': tests, 'expected': len(expected), 'passed': len(passed), 'failing': failing,
            'missing': missing, 'unexpectedNames': extra, 'allPass': bool(expected) and not failing}


def infra_matches(F, out):
    pats = [re.compile(p) for p in F.get('infraPatterns') or []]
    hits = []
    for f in sorted(Path(out).iterdir()):
        if not f.is_file() or f.suffix not in ('.log', '.json', '.jsonl') or f.name == 'FLOOR.json':
            continue
        text = f.read_text(errors='replace')[-2000000:]
        for p in pats:
            m = p.search(text)
            if m:
                hits.append({'file': f.name, 'pattern': p.pattern, 'match': m.group(0)[:300]})
    return hits


def run_floor(cfg, snap, out, label='floor'):
    F = json.loads(json.dumps(cfg['floor']))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    name = 'g2x2-floor-%s-%s' % (cfg['repo'], uuid.uuid4().hex[:8])
    args = ['docker', 'run', '--rm', '--name', name, '--network', 'none', '--memory', F.get('memory', '6g'),
            '--memory-swap', F.get('memory', '6g'), '--cpus', str(F.get('cpus', '4')), '--pids-limit', str(F.get('pids', 2048)),
            '--mount', 'type=bind,src=%s,dst=/snap,readonly' % snap, '--mount', 'type=bind,src=%s,dst=/out' % out,
            '--mount', 'type=bind,src=%s,dst=/runner/inner.sh,readonly' % (out / 'inner.sh')]
    hs = out.parent / ('%s-hidden-src' % out.name)
    if F.get('hiddenFiles'):
        hs.mkdir()
        for h in F['hiddenFiles']:
            src = Path(h['src'])
            h['name'] = src.name
            h['isDir'] = src.is_dir()
            target = hs / src.name
            subprocess.run(['cp', '-R', str(src), str(target)], check=True, timeout=600)
        args += ['--mount', 'type=bind,src=%s,dst=/hidden-src,readonly' % hs]
    tmpdir = '/tmp/g2x2-tmp/%s-%s' % (label, uuid.uuid4().hex[:8])
    (out / 'inner.sh').write_text(inner_script(F, tmpdir))
    for m in F.get('mounts') or []:
        args += ['--mount', 'type=bind,src=%s,dst=%s,readonly' % (m['src'], m['dst'])]
    for k, v in (F.get('env') or {}).items():
        args += ['-e', '%s=%s' % (k, v)]
    if F.get('imageId'):
        got = subprocess.run(['docker', 'image', 'inspect', '--format', '{{.Id}}', F['image']], capture_output=True, text=True, timeout=60).stdout.strip()
        if got != F['imageId']:
            raise RuntimeError('floor image %s is %r, config wants %s' % (F['image'], got, F['imageId']))
    args += [F['image'], 'bash', '/runner/inner.sh']
    t0 = time.monotonic()
    started = utcnow()
    timeout = int(F.get('timeoutSeconds', 1800))
    infra = None
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        rc = p.returncode
        (out / 'docker.log').write_text((p.stdout or '') + (p.stderr or ''))
    except subprocess.TimeoutExpired:
        subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=60)
        rc, infra = None, 'floor timeout %ds' % timeout
    if rc not in (0, None):
        infra = 'floor container exit %s' % rc
        if rc == 137:
            infra = 'floor container killed (137, OOM or stop)'
    if hs.exists():
        subprocess.run(['rm', '-rf', '--', str(hs)], timeout=600)
    s = summarize(F, out)
    hits = infra_matches(F, out)
    if hits and not infra:
        infra = 'infrastructure pattern in floor logs: %s' % hits[0]['pattern']
    s.update({'label': label, 'startedAt': started, 'seconds': round(time.monotonic() - t0, 1), 'containerExit': rc,
              'infrastructure': infra, 'infraMatches': hits, 'tmpdir': tmpdir, 'image': F['image']})
    write_json(out / 'FLOOR.json', s)
    return s


def main():
    cfg = gcfg.load_checked(sys.argv[1], strict=False)
    s = run_floor(cfg, Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), label='state')
    print(json.dumps({k: s[k] for k in ('buildOk', 'passed', 'expected', 'allPass', 'infrastructure')}))


if __name__ == '__main__':
    main()
