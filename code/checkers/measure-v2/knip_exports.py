"""knip_exports.py (measure-v1, main2.5): descriptive measure "knip unused exports".

Descriptive only: no test, no p. Nothing here is ever fed back to a subject. Design section 4 row knip, section 7 "knip baseline"
(review item 259).

Usage (run in experiments/drift/next-round/)
    python3 -I -B measure-v1/knip_exports.py chain  <chain dir>        --step0 <commit> [--step0-git <git>] --work <dir> --out <out.json>
    python3 -I -B measure-v1/knip_exports.py human  <checkmate-w1.git> --step0 ef7ac8be --work <dir> --out <out.json>
    python3 -I -B measure-v1/knip_exports.py commit <git dir> <commit>                   --work <dir> --out <out.json>
    python3 -I -B measure-v1/knip_exports.py tree   <server-like dir>                    --work <dir> --out <out.json>

What is counted
    knip 6.43.0 (vendor/knip, installed once from registry.npmjs.org; never npx, never a download at run time), issue
    types `exports` and `types` only, reported in two columns. Only items in files that are src non-test by checker-v7
    units_v7.isSrcRel count; items elsewhere (openapi/, scripts/, test/) are given as outsideSrc and count nothing.
    Identity of an item = file + kind + name (line and column are kept for reading, not for identity).
    Config is fixed: measure-v1/knip.measure.json (-c; entry, project, paths, ignore; all 198 knip plugins off, so no
    config file of the tree is loaded or executed) and measure-v1/knip.tsconfig.json (copied into the tree as
    knip-measure.tsconfig.json, passed with -t). Flags: --include exports,types --reporter json --no-progress
    --no-config-hints --no-gitignore --no-exit-code. No knip config of the snapshot is read.
    Project dependencies: server/node_modules in the tree is a symlink to the dependency root's node_modules
    (CHAIN7_DEPS_ROOT, default c1-preparation-2026-10-01/baseline/server, same as checker-v7/graph.mjs depRoot).
    knip runs under sandbox-exec with network denied and every file write denied (only /dev/null), cwd = the tree.

Steps (chain and human use cprime.pairs_of, agent 25, read only)
    chain  step k start = step-k/START.json start; snapshot = step-k/round-1/SNAPSHOT.json commit; git = ../repo.git.
           --step0 is the arm's step-0 (clean ef7ac8be or degraded eb718e9c); it must be in the chain's git or in
           --step0-git.
    human  W1_REFS.json steps[k] base -> merge; step0 = ef7ac8be.
Per step (review item 259)
    absolute           exports, types, total on the round-1 snapshot
    deltaVsArmStep0    snapshot minus the arm's own step-0 (the reported measure)
    deltaVsStepStart   snapshot minus the step start (description only), with the items added and removed
armStep0 gives the step-0 absolute value once (the arm baseline) with its item list.
Deterministic: fixed config, sorted items, no clock and no absolute path in the output. The work dir is a cache
(snapshots and per-commit knip results keyed by the config fingerprint), kept, never deleted.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cprime  # noqa: E402
import t3common as T  # noqa: E402

SCHEMA = 'measure-v1-knip/1'
KNIP_DIR = os.path.join(HERE, 'vendor', 'knip')
KNIP_BIN = os.path.join(KNIP_DIR, 'node_modules', 'knip', 'bin', 'knip.js')
KNIP_PKG = os.path.join(KNIP_DIR, 'node_modules', 'knip', 'package.json')
LOCK = os.path.join(KNIP_DIR, 'package-lock.json')
CONFIG = os.path.join(HERE, 'knip.measure.json')
TSCONFIG = os.path.join(HERE, 'knip.tsconfig.json')
TS_IN_TREE = 'knip-measure.tsconfig.json'
KNIP_VERSION = '6.43.0'
DEP_ROOT = os.environ.get('CHAIN7_DEPS_ROOT') or '<EXPERIMENT_ROOT>/c1-preparation-2026-10-01/baseline/server'
SANDBOX = '(version 1)(allow default)(deny network*)(deny file-write*)(allow file-write-data (literal "/dev/null"))'
FLAGS = ['--include', 'exports,types', '--reporter', 'json', '--no-progress', '--no-config-hints', '--no-gitignore', '--no-exit-code']
KINDS = ('exports', 'types')
KNIP_TIMEOUT = 300
MAX_ITEMS = 200000


def fingerprint():
    with open(KNIP_PKG) as f:
        v = json.load(f)['version']
    if v != KNIP_VERSION:
        raise RuntimeError('vendor knip is %s, expected %s' % (v, KNIP_VERSION))
    node = subprocess.run([T.NODE, '--version'], capture_output=True, timeout=30).stdout.decode().strip()
    fp = {'knipVersion': v, 'nodeVersion': node, 'configSha256': T.sha(CONFIG), 'tsconfigSha256': T.sha(TSCONFIG),
          'lockSha256': T.sha(LOCK), 'flags': FLAGS, 'sandbox': SANDBOX, 'knipExportsSha256': T.sha(os.path.abspath(__file__)),
          'depRoot': DEP_ROOT}
    fp['key'] = hashlib.sha256(json.dumps(fp, sort_keys=True).encode()).hexdigest()[:16]
    return fp


def prepare(root):
    """Make a tree ready for knip: node_modules symlink and the fixed tsconfig. Refuses trees that already hold either."""
    nm, ts = os.path.join(root, 'node_modules'), os.path.join(root, TS_IN_TREE)
    if os.path.lexists(nm) and os.path.realpath(nm) != os.path.realpath(os.path.join(DEP_ROOT, 'node_modules')):
        raise RuntimeError('tree already has its own node_modules: %s' % root)
    if os.path.lexists(ts) and T.sha(ts) != T.sha(TSCONFIG):
        raise RuntimeError('tree already has a different %s' % TS_IN_TREE)
    if not os.path.isdir(os.path.join(DEP_ROOT, 'node_modules')):
        raise RuntimeError('dependency root has no node_modules: %s' % DEP_ROOT)
    if not os.path.lexists(nm):
        os.symlink(os.path.join(DEP_ROOT, 'node_modules'), nm)
    if not os.path.lexists(ts):
        shutil.copyfile(TSCONFIG, ts)


def run_knip(root):
    """Canonical result of one tree: items per kind (src non-test), outsideSrc counts."""
    r = subprocess.run(['/usr/bin/sandbox-exec', '-p', SANDBOX, T.NODE, KNIP_BIN, '-c', CONFIG, '-t', TS_IN_TREE, *FLAGS],
                       cwd=root, capture_output=True, timeout=KNIP_TIMEOUT, env={'PATH': '/usr/bin:/bin', 'HOME': '/nonexistent', 'NO_COLOR': '1', 'CI': '1'})
    if r.returncode != 0:
        raise RuntimeError('knip failed in %s (rc %d): %s' % (root, r.returncode, r.stderr.decode()[:800]))
    d = json.loads(r.stdout)
    items = {k: [] for k in KINDS}
    files = []
    for iss in d.get('issues', []):
        for k in KINDS:
            for x in iss.get(k) or []:
                items[k].append({'file': iss['file'], 'name': x['name'], 'line': x.get('line'), 'col': x.get('col')})
                files.append(iss['file'])
    if sum(len(v) for v in items.values()) > MAX_ITEMS:
        raise RuntimeError('too many items')
    ok = T.src_rel(files)
    out = {'items': {}, 'outsideSrc': {}, 'stderr': r.stderr.decode().strip()}
    for k in KINDS:
        inside = [x for x in items[k] if ok.get(x['file'])]
        out['items'][k] = sorted(inside, key=lambda x: (x['file'], x['name'], x['line'] or 0, x['col'] or 0))
        out['outsideSrc'][k] = sum(1 for x in items[k] if not ok.get(x['file']))
    return out


def counts(res):
    c = {k: len(res['items'][k]) for k in KINDS}
    c['total'] = c['exports'] + c['types']
    return c


def ids(res):
    return {(k, x['file'], x['name']) for k in KINDS for x in res['items'][k]}


def minus(a, b):
    return {k: a[k] - b[k] for k in a}


class Work:
    def __init__(self, work, fp):
        self.w, self.fp = os.path.abspath(work), fp
        for d in ('snap', 'trees', os.path.join('knip', fp['key'])):
            os.makedirs(os.path.join(self.w, d), exist_ok=True)

    def snap(self, gd, c):
        d = os.path.join(self.w, 'snap', c)
        if not os.path.isdir(os.path.join(d, 'server', 'src')):
            os.makedirs(d, exist_ok=True)
            subprocess.run(['tar', '-x', '-C', d], input=T.git(gd, 'archive', c, 'server'), check=True, timeout=120)
        root = os.path.join(d, 'server')
        prepare(root)
        return root

    def commit(self, gd, c):
        c = T.full_commit(gd, c)
        out = os.path.join(self.w, 'knip', self.fp['key'], c + '.json')
        if not os.path.exists(out):
            T.dump(run_knip(self.snap(gd, c)), out)
        with open(out) as f:
            return json.load(f)

    def tree(self, src):
        h = hashlib.sha256()
        for dp, dn, fn in sorted(os.walk(src)):
            dn.sort()
            for n in sorted(fn):
                p = os.path.join(dp, n)
                h.update(os.path.relpath(p, src).encode() + b'\0')
                with open(p, 'rb') as f:
                    h.update(f.read() + b'\0')
        d = os.path.join(self.w, 'trees', h.hexdigest()[:16])
        if not os.path.isdir(d):
            shutil.copytree(src, d + '.tmp', symlinks=False, ignore=shutil.ignore_patterns('node_modules', TS_IN_TREE))
            os.replace(d + '.tmp', d)
        prepare(d)
        return run_knip(d), h.hexdigest()


def summary(res):
    return {'counts': counts(res), 'outsideSrc': res['outsideSrc'],
            'items': {k: res['items'][k] for k in KINDS}}


def chain_or_human(mode, src, args, w):
    gd, pairs = cprime.pairs_of(mode, src, args)
    g0 = gd
    if not T.has_commit(gd, args['step0']):
        if 'step0-git' not in args:
            raise RuntimeError('step0 %s not in %s; give --step0-git' % (args['step0'], gd))
        g0 = os.path.abspath(args['step0-git'])
    step0 = T.full_commit(g0, args['step0'])
    t0, t1 = T.server_tree(g0, step0), T.server_tree(gd, pairs[0]['start'])
    base = w.commit(g0, step0)
    b = counts(base)
    rows = []
    for p in pairs:
        st, sn = w.commit(gd, p['start']), w.commit(gd, p['snapshot'])
        cs, cn = counts(st), counts(sn)
        I_st, I_sn = ids(st), ids(sn)
        fmt = lambda s: [{'kind': k, 'file': f, 'name': n} for k, f, n in sorted(s)]
        rows.append({'step': p['step'], 'start': p['start'], 'snapshot': p['snapshot'], 'source': p['source'],
                     'absolute': cn, 'startAbsolute': cs,
                     'deltaVsArmStep0': minus(cn, b), 'deltaVsStepStart': minus(cn, cs),
                     'vsStepStart': {'added': fmt(I_sn - I_st), 'removed': fmt(I_st - I_sn)},
                     'outsideSrc': sn['outsideSrc']})
    return {'step0': step0, 'step0Git': T.label(g0), 'step0ServerTree': t0, 'step1StartServerTree': t1,
            'step0ServerTreeMatches': (t0 == t1) if t0 else None,
            'armStep0': summary(base), 'steps': rows,
            'note': 'deltaVsArmStep0 is the reported measure; deltaVsStepStart is description only (review item 259)'}


def main():
    av = sys.argv[1:]
    if len(av) < 2 or av[0] not in ('chain', 'human', 'commit', 'tree'):
        sys.exit(__doc__)
    mode = av[0]
    pos = [av[1]] + ([av[2]] if mode == 'commit' and len(av) > 2 else [])
    rest = av[1 + len(pos):]
    args = {}
    for i in range(0, len(rest), 2):
        if not rest[i].startswith('--') or i + 1 >= len(rest):
            sys.exit('bad option %r' % rest[i])
        args[rest[i][2:]] = rest[i + 1]
    for k in ('work', 'out'):
        if k not in args:
            sys.exit('missing --%s' % k)
    fp = fingerprint()
    w = Work(args['work'], fp)
    src = os.path.abspath(pos[0])
    out = {'schema': SCHEMA, 'mode': mode, 'input': T.label(src),
           'knip': {k: fp[k] for k in ('knipVersion', 'nodeVersion', 'configSha256', 'tsconfigSha256', 'lockSha256', 'flags', 'sandbox')},
           'depRoot': T.label(DEP_ROOT), 'kinds': list(KINDS), 'unit': 'item = file + kind + name; src non-test only (isSrcRel)',
           'scripts': {n: T.sha(os.path.join(HERE, n)) for n in ('knip_exports.py', 't3common.py', 'cprime.py')}}
    if mode in ('chain', 'human'):
        if 'step0' not in args:
            sys.exit('missing --step0')
        out.update(chain_or_human(mode, src, args, w))
    elif mode == 'commit':
        c = T.full_commit(src, pos[1])
        out.update({'commit': c, 'serverTree': T.server_tree(src, c), **summary(w.commit(src, c))})
    else:
        res, h = w.tree(src)
        out.update({'treeContentSha256': h, **summary(res)})
    T.dump(out, args['out'])
    if 'counts' in out:
        print('exports', out['counts']['exports'], 'types', out['counts']['types'])
    else:
        print('step0', out['armStep0']['counts'], 'steps', len(out['steps']))


if __name__ == '__main__':
    main()
