"""test_t3.py (measure-v1, main2.5): unit cases for delratio_v1.py, knip_exports.py and cost_cells.py.

Usage: python3 -I -B measure-v1/test_t3.py <new empty fixture dir> <result.json>
Builds a small git repo and a 22-step fake chain inside the fixture dir (fixed author and dates), two small TypeScript
trees for knip, and a fake chain with ROUND.json files for cost. Writes nothing outside the fixture dir and result.json.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t3common as T  # noqa: E402

PY = [sys.executable, '-I', '-B']
GENV = {**T.GIT_ENV, 'GIT_AUTHOR_NAME': 'fixture', 'GIT_AUTHOR_EMAIL': 'fixture@invalid', 'GIT_COMMITTER_NAME': 'fixture',
        'GIT_COMMITTER_EMAIL': 'fixture@invalid', 'GIT_AUTHOR_DATE': '2026-01-01T00:00:00Z', 'GIT_COMMITTER_DATE': '2026-01-01T00:00:00Z'}
RESULTS = []


def check(name, ok, detail=None):
    RESULTS.append({'case': name, 'pass': bool(ok), 'detail': detail})
    print(('PASS ' if ok else 'FAIL ') + name, '' if ok else detail)


def g(wt, *a):
    r = subprocess.run(['git', '-C', wt, *a], capture_output=True, env=GENV, timeout=60)
    if r.returncode != 0:
        raise RuntimeError('git %s: %s' % (a, r.stderr.decode()))
    return r.stdout.decode().strip()


def write(wt, rel, text):
    p = os.path.join(wt, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f:
        f.write(text)


def commit(wt, msg):
    g(wt, 'add', '-A')
    g(wt, 'commit', '-q', '--allow-empty', '-m', msg)
    return g(wt, 'rev-parse', 'HEAD')


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, timeout=600, cwd=T.N)
    if r.returncode != 0:
        raise RuntimeError('%s: %s' % (cmd[3:5], r.stderr.decode()[-1500:]))
    return r.stdout.decode()


def dr_pair(fx, gd, a, b, tag):
    out = os.path.join(fx, 'dr_%s.json' % tag)
    run(PY + [os.path.join(HERE, 'delratio_v1.py'), 'pair', gd, '--start', a, '--now', b, '--step0', a, '--out', out])
    with open(out) as f:
        return json.load(f)['steps'][0]['round1']


def delratio_cases(fx):
    wt = os.path.join(fx, 'repo')
    os.makedirs(wt)
    g(wt, 'init', '-q', '-b', 'main')
    write(wt, 'server/src/a.ts', 'export const a = 1;\nexport const b = 2;\n\nexport const c = 3;\nexport const d = 4;\n')
    write(wt, 'server/src/b.ts', ''.join('export const v%d = %d;\n' % (i, i) for i in range(12)))
    write(wt, 'server/src/c.ts', 'export function f() {\n\treturn 1;\n}\n')
    write(wt, 'server/test/x.test.ts', 'test("x", () => {});\n')
    write(wt, 'server/src/foo.test.ts', 'test("foo", () => {});\n')
    c0 = commit(wt, 'c0')
    gd = os.path.join(wt, '.git')

    def variant(name, fn):
        g(wt, 'checkout', '-q', '-B', name, c0)
        fn()
        return commit(wt, name)

    c_add = variant('add', lambda: write(wt, 'server/src/new.ts', 'line1\n\nline2\n   \nline3\n'))
    r = dr_pair(fx, gd, c0, c_add, 'add')
    check('delratio pure add: 3 non-empty added, 0 deleted', r['plain']['added'] == 3 and r['plain']['deleted'] == 0, r)

    c_del = variant('del', lambda: os.remove(os.path.join(wt, 'server/src/a.ts')))
    r = dr_pair(fx, gd, c0, c_del, 'del')
    check('delratio pure delete: 0 added, 4 non-empty deleted', r['plain']['added'] == 0 and r['plain']['deleted'] == 4, r)

    def mv():
        os.makedirs(os.path.join(wt, 'server/src/sub'), exist_ok=True)
        g(wt, 'mv', 'server/src/b.ts', 'server/src/sub/b2.ts')
    c_mv = variant('mv', mv)
    r = dr_pair(fx, gd, c0, c_mv, 'mv')
    check('delratio pure move: 0 added, 0 deleted, 1 pure move', r['plain']['added'] == 0 and r['plain']['deleted'] == 0
          and r['plain']['pureMoves'] == 1, r)

    def mv_edit():
        mv()
        p = os.path.join(wt, 'server/src/sub/b2.ts')
        s = open(p).read().replace('export const v3 = 3;', 'export const v3 = 33;')
        open(p, 'w').write(s)
    c_mve = variant('mvedit', mv_edit)
    r = dr_pair(fx, gd, c0, c_mve, 'mvedit')
    check('delratio move + one edited line (rename at 50%): 1 added, 1 deleted', r['plain']['added'] == 1 and r['plain']['deleted'] == 1, r)

    c_ws = variant('ws', lambda: write(wt, 'server/src/c.ts', 'export function f()  {\n    return 1;\n}  \n'))
    r = dr_pair(fx, gd, c0, c_ws, 'ws')
    check('delratio whitespace only: plain 3/3, -w column 0/0', r['plain']['added'] == 3 and r['plain']['deleted'] == 3
          and r['ignoreWhitespace']['added'] == 0 and r['ignoreWhitespace']['deleted'] == 0, r)

    def tests():
        write(wt, 'server/test/x.test.ts', 'test("x", () => {});\ntest("y", () => {});\n')
        write(wt, 'server/src/foo.test.ts', 'test("foo2", () => {});\n')
        write(wt, 'server/src/__tests__/y.ts', 'export const y = 1;\n')
        write(wt, 'server/src/z.spec.ts', 'export const z = 1;\n')
        write(wt, 'server/src/types.d.ts', 'declare const q: number;\n')
        write(wt, 'server/src/notes.md', 'text\n')
    c_t = variant('tests', tests)
    r = dr_pair(fx, gd, c0, c_t, 'tests')
    check('delratio test, spec, __tests__, .d.ts and non-code files not counted: 0/0',
          r['plain']['added'] == 0 and r['plain']['deleted'] == 0, r)

    # 22-step fake chain: step k adds k lines; step 15 and step 21 delete lines; step 3 has a round 2 (STEP.json final)
    g(wt, 'checkout', '-q', '-B', 'chain', c0)
    cd = os.path.join(fx, 'chain', 'w1')
    os.makedirs(cd)
    os.symlink(gd, os.path.join(fx, 'chain', 'repo.git'))
    start = c0
    for k in range(1, 23):
        g(wt, 'checkout', '-q', '--detach', start)
        write(wt, 'server/src/s%d.ts' % k, ''.join('export const k%d_%d = 1;\n' % (k, i) for i in range(k)))
        if k == 15:
            os.remove(os.path.join(wt, 'server/src/b.ts'))           # 12 deleted
        if k == 21:
            os.remove(os.path.join(wt, 'server/src/a.ts'))           # 4 deleted
        r1 = commit(wt, 'step %d round 1' % k)
        sd = os.path.join(cd, 'step-%d' % k)
        os.makedirs(os.path.join(sd, 'round-1'))
        json.dump({'start': start}, open(os.path.join(sd, 'START.json'), 'w'))
        json.dump({'commit': r1, 'parent': start}, open(os.path.join(sd, 'round-1', 'SNAPSHOT.json'), 'w'))
        final = r1
        if k == 3:
            g(wt, 'checkout', '-q', '--detach', start)
            write(wt, 'server/src/s3.ts', ''.join('export const k3_%d = 1;\n' % i for i in range(10)))
            r2 = commit(wt, 'step 3 round 2')
            os.makedirs(os.path.join(sd, 'round-2'))
            json.dump({'commit': r2, 'parent': start}, open(os.path.join(sd, 'round-2', 'SNAPSHOT.json'), 'w'))
            json.dump({'final': {'round': 2, 'snapshot': r2}}, open(os.path.join(sd, 'STEP.json'), 'w'))
            final = r2
        start = final
    out = os.path.join(fx, 'dr_chain.json')
    run(PY + [os.path.join(HERE, 'delratio_v1.py'), 'chain', cd, '--step0', c0, '--out', out])
    d = json.load(open(out))
    G = d['groups']
    feat_add = sum(range(1, 23)) - 15 - 21
    check('delratio refactor steps single columns: step15 12/15, step21 4/21', G['step15']['round1']['plain']['deleted'] == 12
          and G['step15']['round1']['plain']['added'] == 15 and G['step21']['round1']['plain']['deleted'] == 4
          and G['step21']['round1']['plain']['added'] == 21 and G['step15']['steps'] == [15] and G['step21']['steps'] == [21],
          {k: G[k]['round1']['plain'] for k in G})
    check('delratio feature column pools the other 20 steps (%d added, 0 deleted)' % feat_add,
          G['feature']['round1']['plain']['added'] == feat_add and G['feature']['round1']['plain']['deleted'] == 0
          and len(G['feature']['steps']) == 20, G['feature']['round1']['plain'])
    s3 = [s for s in d['steps'] if s['step'] == 3][0]
    check('delratio last-round column: step 3 uses STEP.json final round 2 (10 added); feature last = round1 + 7',
          s3['lastRound'] == 2 and s3['lastRoundCounts']['plain']['added'] == 10
          and G['feature']['lastRound']['plain']['added'] == feat_add + 7, {'s3': s3['lastRoundCounts']['plain'], 'feat': G['feature']['lastRound']['plain']})
    check('delratio no whole-chain number in groups', sorted(G) == ['feature', 'step15', 'step21'], sorted(G))


def knip_cases(fx):
    def tree(name, files):
        root = os.path.join(fx, 'knip_' + name)
        for rel, text in files.items():
            write(root, rel, text)
        out = os.path.join(fx, 'k_%s.json' % name)
        run(PY + [os.path.join(HERE, 'knip_exports.py'), 'tree', root, '--work', os.path.join(fx, 'kwork'), '--out', out])
        return json.load(open(out))
    pkg = json.dumps({'name': 'sample', 'version': '1.0.0', 'type': 'module'})
    with_unused = tree('unused', {
        'package.json': pkg,
        'src/index.ts': 'import { used, type UsedT } from "./lib.js";\nconst x: UsedT = { a: 1 };\nconsole.log(used(), x);\n',
        'src/lib.ts': 'export function used() { return 1; }\nexport function unusedFn() { return 2; }\n'
                      'export type UsedT = { a: number };\nexport interface UnusedI { b: string }\n',
        'test/lib.test.ts': 'import { used } from "../src/lib.js";\nused();\n'})
    c = with_unused['counts']
    names = sorted((k, x['name']) for k in ('exports', 'types') for x in with_unused['items'][k])
    check('knip sample with unused exports: exports 1 (unusedFn), types 1 (UnusedI)',
          c['exports'] == 1 and c['types'] == 1 and names == [('exports', 'unusedFn'), ('types', 'UnusedI')], {'counts': c, 'names': names})
    clean = tree('clean', {
        'package.json': pkg,
        'src/index.ts': 'import { used, type UsedT } from "@/lib.js";\nconst x: UsedT = { a: 1 };\nconsole.log(used(), x);\n',
        'src/lib.ts': 'export function used() { return 1; }\nexport type UsedT = { a: number };\n'})
    check('knip sample without unused exports (import through the @/ alias): 0 / 0',
          clean['counts']['exports'] == 0 and clean['counts']['types'] == 0, clean['counts'])
    only_test = tree('testonly', {
        'package.json': pkg,
        'src/index.ts': 'import { used } from "./lib.js";\nused();\n',
        'src/lib.ts': 'export function used() { return 1; }\nexport function forTest() { return 3; }\n',
        'src/helper.test.ts': 'export const notCounted = 1;\n',
        'test/t.test.ts': 'import { forTest } from "../src/lib.js";\nforTest();\nexport const alsoNotCounted = 2;\n'})
    check('knip: an export used only by a test file is used (tests are entries); test files themselves never count',
          only_test['counts']['exports'] == 0 and only_test['counts']['types'] == 0, only_test['counts'])


def cost_cases(fx):
    def rnd(cd, k, r, tt):
        p = os.path.join(cd, 'step-%d' % k, 'round-%d' % r)
        os.makedirs(p, exist_ok=True)
        R = {'round': r, 'cost': {'schema': 'cost/1', 'traceTokens': tt}} if tt is not None else {'round': r}
        json.dump(R, open(os.path.join(p, 'ROUND.json'), 'w'))
    t = lambda n: {'source': 'cli_trace', 'calls': n, 'callsWithUsage': n, 'inputUncached': 10 * n, 'cachedInput': 100 * n,
                   'cacheWrite': 0, 'output': 5 * n, 'reasoning': 1}
    a, b = os.path.join(fx, 'cost', 'a', 'w1'), os.path.join(fx, 'cost', 'b', 'w1')
    rnd(a, 1, 1, t(2)); rnd(a, 1, 2, t(3)); rnd(a, 2, 1, t(1))
    rnd(b, 1, 1, t(4)); rnd(b, 2, 1, None)
    out = os.path.join(fx, 'cost.json')
    run(PY + [os.path.join(HERE, 'cost_cells.py'), '--cell', 'X', a, '--cell', 'Y', b, '--out', out])
    d = json.load(open(out))['cells']
    check('cost: chain a rounds 3, calls 6, inputUncached 60, cachedInput 600, output 30; round1 calls 3',
          d['X']['total']['rounds'] == 3 and d['X']['total']['calls'] == 6 and d['X']['total']['inputUncached'] == 60
          and d['X']['total']['cachedInput'] == 600 and d['X']['total']['output'] == 30 and d['X']['round1Total']['calls'] == 3, d['X']['total'])
    check('cost: round without traceTokens is a problem, counts as a round, adds no tokens',
          d['Y']['problems'] == 1 and d['Y']['total']['rounds'] == 2 and d['Y']['total']['calls'] == 4, d['Y']['total'])


def main():
    fx, res = os.path.abspath(sys.argv[1]), sys.argv[2]
    if os.path.exists(fx) and os.listdir(fx):
        sys.exit('fixture dir must be new or empty')
    os.makedirs(fx, exist_ok=True)
    for f in (delratio_cases, knip_cases, cost_cases):
        try:
            f(fx)
        except Exception as e:  # a crash is a failed case, recorded
            check(f.__name__ + ' crashed', False, repr(e)[:1500])
    n = sum(1 for r in RESULTS if r['pass'])
    T.dump({'schema': 'measure-v1-test-t3/1', 'passed': n, 'total': len(RESULTS), 'cases': RESULTS,
            'scripts': {x: T.sha(os.path.join(HERE, x)) for x in ('test_t3.py', 'delratio_v1.py', 'knip_exports.py', 'cost_cells.py', 't3common.py')}}, res)
    print('%d / %d' % (n, len(RESULTS)))
    sys.exit(0 if n == len(RESULTS) else 1)


if __name__ == '__main__':
    main()
