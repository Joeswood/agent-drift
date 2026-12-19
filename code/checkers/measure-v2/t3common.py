"""t3common.py (measure-v1, main2.5): helpers shared by delratio_v1.py, knip_exports.py and cost_cells.py.

- Chain reading is NOT here: both measures import cprime.pairs_of (agent 25, read only) for the round-1 pairs.
  This module only adds the last round of a chain step (STEP.json final.round, the pipeline's own record).
- isSrcRel is not re-implemented: src_rel() asks checker-v7/units_v7.mjs isSrcRel (read only) through node.
- git runs with GIT_CONFIG_NOSYSTEM=1, GIT_CONFIG_GLOBAL=/dev/null and an empty attribute source, so no user or system
  setting (diff.renames, diff.algorithm, textconv, ...) can change a diff.
"""
import hashlib
import json
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
N = os.path.dirname(HERE)
UNITS_V7 = os.path.join(N, 'checker-v7', 'units_v7.mjs')
NODE = '/opt/homebrew/bin/node'
EMPTY_TREE = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'
GIT_ENV = {**os.environ, 'GIT_ATTR_SOURCE': EMPTY_TREE, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null'}
STEPS = 22
MAX_ROUNDS = 1000


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def git(gd, *args, timeout=120):
    r = subprocess.run(['git', '--git-dir', gd, '-c', 'core.quotepath=false', *args], capture_output=True,
                       timeout=timeout, env=GIT_ENV)
    if r.returncode != 0:
        raise RuntimeError('git %s: %s' % (' '.join(args[:2]), r.stderr.decode()[:300]))
    return r.stdout


def full_commit(gd, c):
    return git(gd, 'rev-parse', '--verify', '--quiet', c + '^{commit}').decode().strip()


def has_commit(gd, c):
    try:
        full_commit(gd, c)
        return True
    except RuntimeError:
        return False


def server_tree(gd, c):
    try:
        return git(gd, 'rev-parse', c + ':server').decode().strip()
    except RuntimeError:
        return None


def src_rel(paths):
    """{path: bool} by checker-v7 units_v7.isSrcRel (paths relative to server/)."""
    paths = sorted(set(paths))
    if not paths:
        return {}
    code = ("import fs from 'node:fs';const {isSrcRel}=await import(process.argv[1]);"
            "const p=JSON.parse(fs.readFileSync(0,'utf8'));"
            "process.stdout.write(JSON.stringify(p.map(x=>isSrcRel(x))));")
    r = subprocess.run([NODE, '--input-type=module', '-e', code, 'file://' + UNITS_V7], input=json.dumps(paths).encode(),
                       capture_output=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError('isSrcRel via node failed: %s' % r.stderr.decode()[:300])
    out = json.loads(r.stdout)
    if len(out) != len(paths):
        raise RuntimeError('isSrcRel: length mismatch')
    return dict(zip(paths, out))


def label(p):
    """A path for the output without the machine part: relative to next-round/ when inside it, else the last two
    components (so two runs on the same input in different places give the same bytes)."""
    a = os.path.abspath(p)
    if a.startswith(N + os.sep):
        return os.path.relpath(a, N)
    parts = a.rstrip(os.sep).split(os.sep)
    return '<outside>/' + '/'.join(parts[-2:])


def last_round(chain_dir, k, start):
    """Last round of chain step k: STEP.json final.round (written by the pipeline when the step ends) and that round's
    SNAPSHOT.json. Without STEP.json (step not finished) the highest round-N with a SNAPSHOT.json is taken and the
    source says so. The snapshot's parent must equal the step start."""
    sd = os.path.join(chain_dir, 'step-%d' % k)
    stp = os.path.join(sd, 'STEP.json')
    if os.path.isfile(stp):
        with open(stp) as f:
            S = json.load(f)
        r = int(S['final']['round'])
        src = 'step-%d/STEP.json final.round = %d' % (k, r)
    else:
        rs = []
        for name in sorted(os.listdir(sd))[:MAX_ROUNDS]:
            if name.startswith('round-') and name[6:].isdigit() and os.path.isfile(os.path.join(sd, name, 'SNAPSHOT.json')):
                rs.append(int(name[6:]))
        if not rs:
            raise RuntimeError('step %d: no round with SNAPSHOT.json' % k)
        r = max(rs)
        src = 'step-%d: no STEP.json, highest round-N with SNAPSHOT.json = %d' % (k, r)
    with open(os.path.join(sd, 'round-%d' % r, 'SNAPSHOT.json')) as f:
        sn = json.load(f)
    if sn['parent'] != start:
        raise RuntimeError('step %d round %d: snapshot parent != start' % (k, r))
    if os.path.isfile(stp) and S['final'].get('snapshot') not in (None, sn['commit']):
        raise RuntimeError('step %d: STEP.json final.snapshot != round-%d/SNAPSHOT.json commit' % (k, r))
    return {'round': r, 'snapshot': sn['commit'], 'source': src + ' -> round-%d/SNAPSHOT.json commit' % r}


def ratio(a, b):
    return {'numerator': a, 'denominator': b, 'share': (a / b) if b else None}


def dump(obj, path):
    with open(path + '.tmp', 'w') as f:
        json.dump(obj, f, indent=1, ensure_ascii=False, sort_keys=True)
        f.write('\n')
    os.replace(path + '.tmp', path)
