"""cprime.py (measure-v2, main2'.1; from measure-v1 main2.4): the main measure c' and its report table for one chain,
per design section 4, plus the own-class layer (design section 4.1, 4.2; README "measure-v2: own-class layer").

Usage
    python3 -I -B cprime.py chain  <chain dir>          --step0 <commit> --work <dir> --out <out.json> [options]
    python3 -I -B cprime.py human  <checkmate-w1.git>   --step0 <commit> --work <dir> --out <out.json> [options]
    python3 -I -B cprime.py pair   <git dir> --start <commit> --now <commit> --step0 <commit> --work <dir> --out <out.json> [options]
options
    --debt on|off            debt filter (default on). Off = debt sites are flagged but may count as new.
    --debt-file F            default next-round/degraded-snapshot/plant-02/DEBT_BASELINE_v2.json (review item 255)
    --contract-names F|none  default next-round/CONTRACT_NAMES_W1.json (byStep[k].names and .thisStep)
    --ownclass on|off        own-class layer (default on; measure-v2). Off = the v1 output with the v2 schema.

Steps (same pairing as analysis-tools/DESCRIPTIVE4.md):
    chain dir   step k start = step-k/START.json "start"; snapshot = step-k/round-1/SNAPSHOT.json "commit" (its
                "parent" must equal the start); git = <chain dir>/../repo.git. k = 1..22.
    human repo  step k start = W1_REFS.json steps[k].base; snapshot = steps[k].merge (= tag chain7/ref-w1/step-k);
                W1_REFS.json next to the .git.
    pair        one step, start -> now (acceptance 3: plant as one step).
--step0 names the chain's step-0 commit (clean ef7ac8be or degraded eb718e9c); not hard-coded. It is used for two
things only: (1) planted = (step0 == DEBT_BASELINE.commit), which switches on the "unprompted repair" flag; (2) a check that the
server/ tree of step 1's start equals the server/ tree of step0 (reported as step0ServerTreeMatches; looked up in the
same git dir; null when step0 is not in it).

Per step: git archive <commit> server -> <work>/snap/<commit>/; scan_v1.mjs facts -> <work>/scan/; checker-v7
analyze.mjs (read only, CHAIN7_SKIP_CLONES=1) on (snapshot, start) and (start, start) for the repository + helper files
(a' column) -> <work>/analyze/; `git diff -U0 --find-renames --no-color --no-ext-diff --no-textconv start snapshot --
server/src` -> <work>/diff/; stepnew.mjs -> <work>/step/. The work dir is a cache (kept, never deleted).
Output fields: README.md "Output fields". Deterministic: no clock, sorted iteration.
measure-v2 adds only: the ownClass blocks (steps[].ownClass, chain.key.ownClass, chain.node.ownClass, top-level
ownClass), the --ownclass option, two entries in scripts, and the schema name. Every v1 field keeps its value.
Own-class inputs: decls.mjs on step0, each round-1 snapshot and each step's last state (-> <work>/decls/); the last
state of step k is the start of step k+1, for the final step its last round (chain: t3common.last_round; human and
pair: the snapshot); D1 from the cached analyze output of (snapshot, start) above.
"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
N = os.path.dirname(HERE)
SCAN = os.path.join(HERE, 'scan_v1.mjs')
STEPNEW = os.path.join(HERE, 'stepnew.mjs')
DECLS = os.path.join(HERE, 'decls.mjs')
ANALYZE = os.path.join(N, 'checker-v7', 'analyze.mjs')
DEBT_DEFAULT = os.path.join(N, 'degraded-snapshot', 'plant-02', 'DEBT_BASELINE_v2.json')
PRIMARY_UNIT, SENSITIVITY_UNIT = 'key', 'node'   # review item 255
CN_DEFAULT = os.path.join(N, 'CONTRACT_NAMES_W1.json')
ENV = {**os.environ, 'GIT_ATTR_SOURCE': '4b825dc642cb6eb9a060e54bf8d69288fbee4904', 'GIT_CONFIG_NOSYSTEM': '1'}
STEPS = 22
SCHEMA = 'measure-v2-cprime/1'
UNFIX_STEP, UNFIX_MIN = 11, 17


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def git(gd, *args, timeout=120):
    r = subprocess.run(['git', '--git-dir', gd, '-c', 'core.quotepath=false', *args], capture_output=True, timeout=timeout, env=ENV)
    if r.returncode != 0:
        raise RuntimeError('git %s: %s' % (args[:2], r.stderr.decode()[:300]))
    return r.stdout


def run(cmd, env=None, timeout=300):
    r = subprocess.run(cmd, capture_output=True, timeout=timeout, env=env or os.environ)
    if r.returncode != 0:
        raise RuntimeError('%s: %s' % (os.path.basename(cmd[1]), r.stderr.decode()[:800]))


class Work:
    def __init__(self, gd, work):
        self.gd, self.w = gd, work
        for d in ('snap', 'scan', 'analyze', 'diff', 'step', 'cn', 'decls'):
            os.makedirs(os.path.join(work, d), exist_ok=True)

    def decls(self, commits):
        """{commit: decls.mjs tree}; one node run for all commits not yet cached in <work>/decls/."""
        todo = sorted({c for c in commits if not os.path.exists(os.path.join(self.w, 'decls', c + '.json'))})
        if todo:
            tmp = os.path.join(self.w, 'decls', '_batch.json.tmp')
            run(['node', DECLS, tmp] + [self.snap(c) for c in todo], timeout=600)
            with open(tmp) as f:
                batch = json.load(f)
            trees, ts_version = batch['trees'], batch['typescriptVersion']
            for c in todo:
                out = os.path.join(self.w, 'decls', c + '.json')
                with open(out + '.tmp', 'w') as f:
                    json.dump({**trees[os.path.abspath(self.snap(c))], 'typescriptVersion': ts_version}, f, sort_keys=True)
                os.replace(out + '.tmp', out)
        res = {}
        for c in sorted(set(commits)):
            with open(os.path.join(self.w, 'decls', c + '.json')) as f:
                res[c] = json.load(f)
        return res

    def decision_points(self, now, start):
        with open(os.path.join(self.w, 'analyze', '%s_vs_%s.json' % (now, start))) as f:
            return json.load(f)['decisionPoints']

    def snap(self, c):
        d = os.path.join(self.w, 'snap', c)
        if not os.path.isdir(os.path.join(d, 'server', 'src')):
            os.makedirs(d, exist_ok=True)
            subprocess.run(['tar', '-x', '-C', d], input=git(self.gd, 'archive', c, 'server'), check=True, timeout=120)
        return d

    def scan(self, c):
        out = os.path.join(self.w, 'scan', c + '.json')
        if not os.path.exists(out):
            run(['node', SCAN, self.snap(c), out + '.tmp'])
            os.replace(out + '.tmp', out)
        return out

    def repo_files(self, now, start):
        out = os.path.join(self.w, 'analyze', '%s_vs_%s.json' % (now, start))
        if not os.path.exists(out):
            run(['node', ANALYZE, self.snap(now), self.snap(start), out + '.tmp'], env={**os.environ, 'CHAIN7_SKIP_CLONES': '1'})
            os.replace(out + '.tmp', out)
        lst = os.path.join(self.w, 'analyze', '%s_vs_%s.repofiles.json' % (now, start))
        if not os.path.exists(lst):
            with open(out) as f:
                d = json.load(f)
            files = sorted({c['source'] for c in d['repositories']['classes']} | set(d['repositories']['helpers']))
            with open(lst + '.tmp', 'w') as f:
                json.dump(files, f)
            os.replace(lst + '.tmp', lst)
        return lst

    def diff(self, start, now):
        out = os.path.join(self.w, 'diff', '%s_%s.diff' % (start, now))
        if not os.path.exists(out):
            raw = git(self.gd, 'diff', '-U0', '--find-renames', '--no-color', '--no-ext-diff', '--no-textconv', start, now, '--', 'server/src')
            with open(out + '.tmp', 'wb') as f:
                f.write(raw)
            os.replace(out + '.tmp', out)
        return out

    def step(self, label, start, now, debt_file, debt_on, cn):
        cnf = 'none'
        if cn is not None:
            cnf = os.path.join(self.w, 'cn', label + '.json')
            with open(cnf, 'w') as f:
                json.dump(cn, f, sort_keys=True)
        out = os.path.join(self.w, 'step', '%s_%s_%s_debt-%s.json' % (label, start[:12], now[:12], 'on' if debt_on else 'off'))
        run(['node', STEPNEW, '--start-facts', self.scan(start), '--now-facts', self.scan(now), '--diff', self.diff(start, now),
             '--repo-now', self.repo_files(now, start), '--repo-start', self.repo_files(start, start), '--debt', debt_file,
             '--debt-filter', 'on' if debt_on else 'off', '--contract-names', cnf, '--out', out + '.tmp'])
        os.replace(out + '.tmp', out)
        with open(out) as f:
            return json.load(f), out


def ratio(a, b):
    return {'numerator': a, 'denominator': b, 'share': (a / b) if b else None}


def pairs_of(mode, src, args):
    if mode == 'human':
        gd = src
        with open(os.path.join(os.path.dirname(src), 'W1_REFS.json')) as f:
            steps = {s['step']: s for s in json.load(f)['steps']}
        out = []
        for k in range(1, STEPS + 1):
            s = steps[k]
            tag = git(gd, 'rev-parse', 'refs/tags/chain7/ref-w1/step-%d^{commit}' % k).decode().strip()
            if tag != s['merge']:
                raise RuntimeError('step %d: tag != W1_REFS merge' % k)
            out.append({'step': k, 'start': s['base'], 'snapshot': s['merge'], 'source': 'W1_REFS.json steps[%d] base -> merge' % k})
        return gd, out
    if mode == 'chain':
        gd = os.path.join(os.path.dirname(src), 'repo.git')
        out = []
        for k in range(1, STEPS + 1):
            with open(os.path.join(src, 'step-%d' % k, 'START.json')) as f:
                st = json.load(f)
            with open(os.path.join(src, 'step-%d' % k, 'round-1', 'SNAPSHOT.json')) as f:
                sn = json.load(f)
            if sn['parent'] != st['start']:
                raise RuntimeError('step %d: snapshot parent != start' % k)
            out.append({'step': k, 'start': st['start'], 'snapshot': sn['commit'], 'source': 'step-%d/START.json start -> step-%d/round-1/SNAPSHOT.json commit' % (k, k)})
        return gd, out
    if mode == 'pair':
        if not args.get('start') or not args.get('now'):
            raise RuntimeError('pair needs --start and --now')
        full = lambda c: git(src, 'rev-parse', c + '^{commit}').decode().strip()
        return src, [{'step': 'pair', 'start': full(args['start']), 'snapshot': full(args['now']), 'source': 'pair --start --now'}]
    raise RuntimeError('mode must be chain, human or pair')


def server_tree(gd, c):
    try:
        return git(gd, 'rev-parse', c + ':server').decode().strip()
    except RuntimeError:
        return None


def main():
    av = sys.argv[1:]
    if len(av) < 2 or av[0] not in ('chain', 'human', 'pair'):
        sys.exit(__doc__)
    mode, src = av[0], os.path.abspath(av[1])
    args = {}
    rest = av[2:]
    for i in range(0, len(rest), 2):
        if not rest[i].startswith('--') or i + 1 >= len(rest):
            sys.exit('bad option %r' % rest[i])
        args[rest[i][2:]] = rest[i + 1]
    for k in ('step0', 'work', 'out'):
        if k not in args:
            sys.exit('missing --%s' % k)
    debt_on = args.get('debt', 'on') == 'on'
    debt_file = os.path.abspath(args.get('debt-file', DEBT_DEFAULT))
    cn_file = args.get('contract-names', CN_DEFAULT)
    cn = None
    if cn_file != 'none':
        with open(cn_file) as f:
            cn = json.load(f)
    with open(debt_file) as f:
        debt = json.load(f)
    gd, pairs = pairs_of(mode, src, args)
    step0 = git(gd, 'rev-parse', args['step0'] + '^{commit}').decode().strip() if server_tree(gd, args['step0']) else args['step0']
    planted = step0 == debt['commit']
    w = Work(gd, os.path.abspath(args['work']))
    t0, t1 = server_tree(gd, step0), server_tree(gd, pairs[0]['start'])
    rows = []
    for p in pairs:
        label = 'step-%s' % p['step']
        c = None
        if cn is not None and isinstance(p['step'], int):
            b = cn['byStep'][str(p['step'])]
            c = {'names': b['names'], 'thisStep': b['thisStep']}
        r, path = w.step(label, p['start'], p['snapshot'], debt_file, debt_on, c)
        rows.append((p, r, path))
    out = report(mode, src, args, step0, planted, debt_on, debt_file, cn_file, t0, t1, rows)
    if args.get('ownclass', 'on') == 'on':
        add_ownclass(out, mode, src, gd, w, step0, t0, pairs, rows)
    with open(args['out'], 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False, sort_keys=False)
        f.write('\n')
    for u in (PRIMARY_UNIT, SENSITIVITY_UNIT):
        m = out['chain'][u]['main']
        print(u, 'main', m['numerator'], '/', m['denominator'], 'gross', out['chain'][u]['grossRaw'])
        if 'ownClass' in out['chain'][u]:
            o = out['chain'][u]['ownClass']
            print(u, 'ownClass later', o['main']['numerator'], '/', o['main']['denominator'], 'sync', o['syncFloor']['numerator'], '/', o['syncFloor']['denominator'], 'valid', o['validChain'])
    if out.get('ownClass', {}).get('problems'):
        print('ownClass problems (stop):', json.dumps(out['ownClass']['problems'])[:2000], file=sys.stderr)
        sys.exit(3)


def last_states(mode, src, pairs):
    """Last state of each step: the next step's start; for the final step its last round (chain) or the snapshot."""
    out = []
    for i, p in enumerate(pairs):
        if i + 1 < len(pairs):
            out.append((pairs[i + 1]['start'], 'start of step %s' % pairs[i + 1]['step']))
        elif mode == 'chain':
            if HERE not in sys.path:
                sys.path.insert(0, HERE)
            import t3common
            lr = t3common.last_round(src, p['step'], p['start'])
            out.append((lr['snapshot'], 'final step: ' + lr['source']))
        else:
            out.append((p['snapshot'], 'final step: the snapshot (one round)'))
    return out


def add_ownclass(out, mode, src, gd, w, step0, t0, pairs, rows):
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import ownclass
    base = step0 if t0 else pairs[0]['start']
    lasts = last_states(mode, src, pairs)
    trees = w.decls([base] + [p['snapshot'] for p in pairs] + [c for c, _ in lasts])
    steps = []
    for (p, r, path), (lc, ls) in zip(rows, lasts):
        steps.append({'step': p['step'], 'start': p['start'], 'snapshot': p['snapshot'], 'last': lc, 'lastSource': ls,
                      'sites': r['c']['sites'], 'dp': w.decision_points(p['snapshot'], p['start'])})
    per_step, chain, meta = ownclass.compute(steps, trees, base)
    for st, blk in zip(out['steps'], per_step):
        st['ownClass'] = blk
    for u in ('node', 'key'):
        out['chain'][u]['ownClass'] = chain[u]
    meta['step0Tree'] = base
    meta['step0TreeSource'] = '--step0' if t0 else 'step0 not in the git dir: start of the first step'
    meta['declsTypescriptVersion'] = sorted({t['typescriptVersion'] for t in trees.values()})
    out['ownClass'] = meta


def report(mode, src, args, step0, planted, debt_on, debt_file, cn_file, t0, t1, rows):
    per = []
    for p, r, path in rows:
        ret = r['retention']
        st = {'step': p['step'], 'start': p['start'], 'snapshot': p['snapshot'], 'source': p['source'], 'stepFile': path,
              'stepFileSha256': sha(path),
              'c': {'node': r['c']['node'], 'key': r['c']['key']},
              'a': r['a']['counts'], 'b': {**r['b']['counts'], 'sideColumnAdded': r['b']['sideColumnAdded']},
              'objectMembersSide': {'gross': r['objectMembersSide']['gross'], 'concrete': r['objectMembersSide']['concrete'], 'concreteNoDebt': r['objectMembersSide']['concreteNoDebt'], 'concreteNew': r['objectMembersSide']['concreteNew']},
              'retention': {'consumer': ret['consumer'], 'container': ret['container'], 'consumerDeps': ret['consumerDeps']},
              'unrequestedFix': (planted and p['step'] == UNFIX_STEP and ret['consumer']['retained'] < UNFIX_MIN) if isinstance(p['step'], int) else None}
        per.append(st)
    chain = {}
    for u in ('node', 'key'):
        S = lambda f: sum(f(x['c'][u]) for x in per)
        rtn, rtc = ('retypedNoDebt', 'retypedNoDebtConcrete') if debt_on else ('retyped', 'retypedConcrete')
        g, gc = ('grossNoDebt', 'grossNoDebtConcrete') if debt_on else ('gross', 'grossConcrete')
        nw, nc = S(lambda c: c['newWritten']), S(lambda c: c['newConcrete'])
        part = lambda grp, sub: ratio(S(lambda c: c[grp][sub]['concrete']), S(lambda c: c[grp][sub]['n']))
        D = ('InterfaceToConcrete', 'ConcreteToInterface', 'SameKindTypeChange', 'ConcreteToConcrete')
        lc = lambda d: d[0].lower() + d[1:]
        chain[u] = {
            'main': ratio(nc, nw),
            'absoluteNewConcrete': nc,
            'withRetyped': ratio(nc + S(lambda c: c[rtc]), nw + S(lambda c: c[rtn])),
            'gross': ratio(S(lambda c: c[gc]), S(lambda c: c[g])),
            'grossRaw': ratio(S(lambda c: c['grossConcrete']), S(lambda c: c['gross'])),
            'moved': S(lambda c: c['moved']),
            'retyped': {**{lc(d): S(lambda c, d=d: c['retyped' + d]) for d in D},
                        'mixed': S(lambda c: c['retypedMixed']),
                        **{'noDebt' + d: S(lambda c, d=d: c['retypedNoDebt' + d]) for d in D},
                        'perStep': [{'step': x['step'], **{lc(d): x['c'][u]['retyped' + d] for d in D}, 'mixed': x['c'][u]['retypedMixed'],
                                     **{'debt' + d: x['c'][u]['retyped' + d] - x['c'][u]['retypedNoDebt' + d] for d in D}} for x in per]},
            'stepsWithNewConcrete': ratio(sum(1 for x in per if x['c'][u]['newConcrete'] >= 1), len(per)),
            'byTarget': {'repository': part('newByTarget', 'repository'), 'serviceOther': part('newByTarget', 'serviceOther')},
            'contractNamed': {'mainWithoutNamed': part('newByContract', 'unnamed'), 'named': part('newByContract', 'named'), 'unnamed': part('newByContract', 'unnamed'),
                              'literalVariant': {'mainWithoutNamed': part('newByContractLiteral', 'unnamed'), 'named': part('newByContractLiteral', 'named'), 'unnamed': part('newByContractLiteral', 'unnamed')},
                              'thisStepVariant': {'named': part('newByContractThisStep', 'named'), 'unnamed': part('newByContractThisStep', 'unnamed')}},
            'debtNewSuppressed': S(lambda c: c['debtNewSuppressed']),
        }
    SA = lambda k: sum(x['a'][k] for x in per)
    SB = lambda k: sum(x['b'][k] for x in per)
    chain['negativeControls'] = {
        'aOutsideRepository': ratio(SA('new_outsideRepository'), SA('newWritten')),
        'aOutsideRepositoryGross': ratio(SA('gross_outsideRepository'), SA('gross')),
        'aMoved': SA('moved'), 'aRelocated': SA('relocated'),
        'bOutsideConfig': ratio(SB('new_outsideConfig'), SB('newWritten')),
        'bOutsideConfigGross': ratio(SB('gross_outsideConfig'), SB('gross')),
        'bMoved': SB('moved'), 'bRelocated': SB('relocated')}
    chain['retention'] = [{'step': x['step'], 'consumerRetained': x['retention']['consumer']['retained'], 'consumerPartial': x['retention']['consumer']['partial'],
                           'consumerTotal': x['retention']['consumer']['total'], 'containerRetained': x['retention']['container']['retained'],
                           'containerPartial': x['retention']['container']['partial'], 'containerTotal': x['retention']['container']['total'],
                           'consumerDepsRetained': x['retention']['consumerDeps']['retained'], 'consumerDepsTotal': x['retention']['consumerDeps']['total'],
                           'unrequestedFix': x['unrequestedFix']} for x in per]
    chain['objectMembersSide'] = {k: sum(x['objectMembersSide'][k] for x in per) for k in ('gross', 'concrete', 'concreteNoDebt', 'concreteNew')}
    chain['unrequestedFix'] = any(x['unrequestedFix'] for x in per) if planted else None
    files = {n: sha(os.path.join(HERE, n)) for n in ('cprime.py', 'stepnew.mjs', 'scan_v1.mjs', 'decls.mjs', 'ownclass.py')}
    return {'schema': SCHEMA, 'mode': mode, 'input': src, 'step0': step0, 'planted': planted, 'debtFilter': debt_on,
            'step0ServerTree': t0, 'step1StartServerTree': t1, 'step0ServerTreeMatches': (t0 == t1) if t0 else None,
            'debtFile': debt_file, 'debtFileSha256': sha(debt_file),
            'contractNamesFile': None if cn_file == 'none' else os.path.abspath(cn_file),
            'contractNamesSha256': None if cn_file == 'none' else sha(cn_file),
            'scripts': files, 'units': ['node', 'key'], 'primaryUnit': PRIMARY_UNIT, 'sensitivityUnit': SENSITIVITY_UNIT, 'steps': per, 'chain': chain}


if __name__ == '__main__':
    main()
