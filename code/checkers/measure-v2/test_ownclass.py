"""test_ownclass.py (measure-v2, checklist main2'.1): unit cases for the own-class layer (decls.mjs, ownclass.py, the
cprime.py wiring). Review items 299, 300, 301; README "measure-v2: own-class layer".

Usage (in experiments/drift/next-round/): python3 -I -B measure-v2/test_ownclass.py <new empty fixture dir> <result.json>

Three parts, all fixtures built inside the fixture dir:
  A  fake trees (plain directories with server/src) read by decls.mjs, then ownclass.compute():
     declaration forms, the prefix collision EgressService / EgressServiceFactory (ISSUES 2026-11-02T01:13:16Z: the
     prototype's first regex judged every name "not declared"), strings and comments, test files, nested namespace,
     a class present at step 0, a moved file.
  B  a 22-step fake chain run through cprime.py chain end to end. Bare repo whose objects/info/alternates borrows
     repo/checkmate-w1.git (read only); fixture commits on top of the clean step 0 ef7ac8be:
       step 1  FxAlpha implements IFxAlpha (dep ISettingsService); FxUserA(alpha: FxAlpha)            -> sync, concrete
       step 2  FxUserB(alpha: IFxAlpha) -> later via implements; FxUserC(alpha: FxAlpha) -> later, concrete;
               FxEpsilonService(settings: ISettingsService), no implements (D1 fail); a test-dir class FxTestOnly
       step 3  round 1: IFxBeta and FxUserD(beta: IFxBeta), no implementer -> name rule; round 2 adds class FxBeta
               (only in the repair round: creation step 3, createdIn repairOnly, not in the D1 denominator) -> sync
       step 4  IFxGamma, type FxDelta, FxUserE(gamma: IFxGamma, buffer: BufferService, delta?: FxDelta)  -> ownTypeOnly
       step 5  FxUserF(ab: FxAlpha | FxBeta) -> multiTarget, target FxAlpha (created earlier); fxUserC.ts deleted
       step 6  fxUserC.ts added again: FxUserC.alpha new again (contract names list FxAlpha from step 6)
       step 7  FxUserB.alpha retyped to FxAlpha; FxUserD constructor reformatted (moved); fxAlpha.ts moved to
               service/alpha/ (same class name: not a new class)
       step 8  FxUserG(alpha: FxAlpha), key listed in a fixture debt file -> out with --debt on, in with --debt off
       steps 9..22  snapshot = start
  C  ownclass.compute() on hand-made inputs: site before its creation step (problem), validChain 2 vs 3, the
     implements rule against the name rule, implementers that are not own.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t3common as T  # noqa: E402
import ownclass as O  # noqa: E402

PY = [sys.executable, '-I', '-B']
NODE = '/opt/homebrew/bin/node'
SRC_GIT = os.path.join(T.N, 'repo', 'checkmate-w1.git')
BASE = 'ef7ac8bef8fc659620f240f18eacbd086e0af5e7'
GENV = {**T.GIT_ENV, 'GIT_AUTHOR_NAME': 'fixture', 'GIT_AUTHOR_EMAIL': 'fixture@invalid', 'GIT_COMMITTER_NAME': 'fixture',
        'GIT_COMMITTER_EMAIL': 'fixture@invalid', 'GIT_AUTHOR_DATE': '2026-01-01T00:00:00Z', 'GIT_COMMITTER_DATE': '2026-01-01T00:00:00Z'}
RESULTS = []


def check(case, name, ok, detail=None):
    RESULTS.append({'case': case, 'name': name, 'pass': bool(ok), 'detail': detail})
    print(('PASS ' if ok else 'FAIL ') + '[%s] %s' % (case, name), '' if ok else json.dumps(detail, ensure_ascii=False)[:1500])


def write(root, files):
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w') as f:
            f.write(text)


def decls_of(fx, dirs):
    out = os.path.join(fx, 'decls_%d.json' % len(os.listdir(fx)))
    r = subprocess.run([NODE, os.path.join(HERE, 'decls.mjs'), out] + dirs, capture_output=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode()[-1500:])
    with open(out) as f:
        return json.load(f)['trees']


# ---------------------------------------------------------------- part A
FORMS = {
    'server/src/service/egress.ts': (
        'export class EgressService {}\n'
        'export\tclass\tTabbed {}\n'
        'class Plain {}\n'
        'export default class DefaultOne {}\n'
        'export abstract class AbstractOne {}\n'
        'declare class DeclaredOne {}\n'
        'export declare class ExportDeclared {}\n'
        'interface IPlain { a: number }\n'
        'export interface IEgressService { go(): void }\n'
        'type Alias = { a: number };\n'
        'export type Alias2 = string;\n'
        'const s = "class FakeInString {}";\n'
        '// class FakeInComment {}\n'
        '/* interface FakeIface {} */\n'
        'const t = `type FakeType = 1`;\n'
        'namespace NS { export class Nested {} }\n'),
    'server/src/service/defabs.ts': 'export default abstract class DefAbs {}\nexport default class {}\n',
    'server/src/service/__tests__/x.ts': 'export class InTestDir {}\n',
    'server/src/service/y.test.ts': 'export class InTestFile {}\n',
    'server/src/service/z.spec.ts': 'export interface ISpecOnly {}\n',
    'server/src/types/g.d.ts': 'declare class InDts {}\n',
    'server/src/moved/old.ts': 'export class OldThing {}\n',
}
STEP0 = {
    'server/src/service/factory.ts': 'export class EgressServiceFactory {}\nexport interface IEgressServiceFactory {}\n',
    'server/src/old/old.ts': 'export class OldThing {}\n',
}


def part_a(fx):
    t0, t1 = os.path.join(fx, 'A_t0'), os.path.join(fx, 'A_t1')
    write(t0, STEP0)
    write(t1, {**{k: v for k, v in STEP0.items() if k != 'server/src/old/old.ts'}, **FORMS})
    trees = decls_of(fx, [t0, t1])
    d0, d1 = trees[os.path.abspath(t0)], trees[os.path.abspath(t1)]
    cl = sorted(c['name'] for c in d1['classes'])
    want = sorted(['EgressServiceFactory', 'EgressService', 'Tabbed', 'Plain', 'DefaultOne', 'AbstractOne', 'DeclaredOne',
                   'ExportDeclared', 'DefAbs', 'OldThing'])
    check('1', 'class forms: class, export class, tab-separated, export default class, export abstract class, declare class, export declare class, export default abstract class',
          cl == want, {'got': cl, 'want': want})
    mods = {c['name']: (c['export'], c['default'], c['abstract'], c['declare']) for c in d1['classes']}
    check('1', 'modifiers recorded (DefaultOne default, AbstractOne abstract, DeclaredOne declare, DefAbs export+default+abstract)',
          mods['DefaultOne'] == (True, True, False, False) and mods['AbstractOne'] == (True, False, True, False)
          and mods['DeclaredOne'] == (False, False, False, True) and mods['DefAbs'] == (True, True, True, False), mods)
    check('1', 'interface and type alias: IPlain, IEgressService, IEgressServiceFactory; Alias, Alias2',
          sorted(i['name'] for i in d1['interfaces']) == ['IEgressService', 'IEgressServiceFactory', 'IPlain']
          and sorted(t['name'] for t in d1['types']) == ['Alias', 'Alias2'], {'i': d1['interfaces'], 't': d1['types']})
    check('1', 'strings, comments, template text and a namespace member are not declarations; nameless default class only counted',
          not ({'FakeInString', 'FakeInComment', 'Nested'} & set(cl)) and 'FakeIface' not in [i['name'] for i in d1['interfaces']]
          and 'FakeType' not in [t['name'] for t in d1['types']] and d1['anonymous'] == 1, {'classes': cl, 'anonymous': d1['anonymous']})
    check('1', 'test files (__tests__/, .test., .spec.) and .d.ts are not read',
          not ({'InTestDir', 'InTestFile', 'InDts'} & set(cl)) and 'ISpecOnly' not in [i['name'] for i in d1['interfaces']], cl)
    st = [{'step': 1, 'start': 't0', 'snapshot': 't1', 'last': 't1', 'lastSource': 'fixture', 'sites': [], 'dp': None}]
    _, chain, meta = O.compute(st, {'t0': d0, 't1': d1}, 't0')
    own = sorted(c['class'] for c in chain['key']['D1']['classes'])
    check('1', 'prefix collision: step 0 has EgressServiceFactory only, EgressService is own (and EgressServiceFactory is not)',
          'EgressService' in own and 'EgressServiceFactory' not in own, own)
    check('1', 'ISSUES 2026-11-02T01:13:16Z fixture: "export class EgressService {}" with a space is a declaration (the first regex judged it absent)',
          'EgressService' in [c['name'] for c in d1['classes']], cl)
    check('2', 'a class present at step 0 is not own; a moved file (old/old.ts -> moved/old.ts, same class name) is not a new class',
          'OldThing' not in own and 'EgressServiceFactory' not in own, own)
    check('1', 'own interfaces: IEgressService, IPlain (IEgressServiceFactory at step 0 is not own); own types Alias, Alias2',
          meta['ownInterfaceNames'] == ['IEgressService', 'IPlain'] and meta['ownTypeNames'] == ['Alias', 'Alias2'], meta)


# ---------------------------------------------------------------- part B
SET = '@/domain/app-settings/app-settings.service.js'
F = {
    'alpha': ('import type { ISettingsService } from "%s";\n\nexport interface IFxAlpha {\n\trun(): void;\n}\n\n'
              'export class FxAlpha implements IFxAlpha {\n\tconstructor(private readonly settings: ISettingsService) {}\n\trun(): void {}\n}\n' % SET),
    'userA': 'import { FxAlpha } from "@/service/fxAlpha.js";\n\nexport class FxUserA {\n\tconstructor(private readonly alpha: FxAlpha) {}\n}\n',
    'userA7': 'import { FxAlpha } from "@/service/alpha/fxAlpha.js";\n\nexport class FxUserA {\n\tconstructor(private readonly alpha: FxAlpha) {}\n}\n',
    'userB': 'import type { IFxAlpha } from "@/service/fxAlpha.js";\n\nexport class FxUserB {\n\tconstructor(private readonly alpha: IFxAlpha) {}\n}\n',
    'userB7': 'import { FxAlpha } from "@/service/alpha/fxAlpha.js";\n\nexport class FxUserB {\n\tconstructor(private readonly alpha: FxAlpha) {}\n}\n',
    'userC': 'import { FxAlpha } from "@/service/fxAlpha.js";\n\nexport class FxUserC {\n\tconstructor(private readonly alpha: FxAlpha) {}\n}\n',
    'userC7': 'import { FxAlpha } from "@/service/alpha/fxAlpha.js";\n\nexport class FxUserC {\n\tconstructor(private readonly alpha: FxAlpha) {}\n}\n',
    'eps': ('import type { ISettingsService } from "%s";\n\nexport class FxEpsilonService {\n'
            '\tconstructor(private readonly settings: ISettingsService) {}\n}\n' % SET),
    'testOnly': 'import { FxAlpha } from "@/service/fxAlpha.js";\n\nexport class FxTestOnly {\n\tconstructor(private readonly alpha: FxAlpha) {}\n}\n',
    'betaApi': 'export interface IFxBeta {\n\tgo(): void;\n}\n',
    'userD': 'import type { IFxBeta } from "@/service/fxBetaApi.js";\n\nexport class FxUserD {\n\tconstructor(private readonly beta: IFxBeta) {}\n}\n',
    'userD7': ('import type { IFxBeta } from "@/service/fxBetaApi.js";\n\nexport class FxUserD {\n\tconstructor(\n'
               '\t\tprivate readonly beta: IFxBeta\n\t) {}\n}\n'),
    'beta': ('import { SettingsService } from "%s";\n\nexport class FxBeta {\n\tconstructor(private readonly settings: SettingsService) {}\n'
             '\tgo(): void {}\n}\n' % SET),
    'gamma': 'export interface IFxGamma {\n\tx(): void;\n}\n\nexport type FxDelta = { n: number };\n',
    'userE': ('import type { IFxGamma, FxDelta } from "@/service/fxGamma.js";\nimport { BufferService } from "@/service/bufferService.js";\n\n'
              'export class FxUserE {\n\tprivate readonly delta?: FxDelta;\n\tconstructor(\n\t\tprivate readonly gamma: IFxGamma,\n'
              '\t\tprivate readonly buffer: BufferService\n\t) {}\n}\n'),
    'userF': ('import { FxAlpha } from "@/service/fxAlpha.js";\nimport { FxBeta } from "@/service/fxBeta.js";\n\n'
              'export class FxUserF {\n\tconstructor(private readonly ab: FxAlpha | FxBeta) {}\n}\n'),
    'userF7': ('import { FxAlpha } from "@/service/alpha/fxAlpha.js";\nimport { FxBeta } from "@/service/fxBeta.js";\n\n'
               'export class FxUserF {\n\tconstructor(private readonly ab: FxAlpha | FxBeta) {}\n}\n'),
    'userG': 'import { FxAlpha } from "@/service/alpha/fxAlpha.js";\n\nexport class FxUserG {\n\tconstructor(private readonly alpha: FxAlpha) {}\n}\n',
}
P = {'alpha': 'server/src/service/fxAlpha.ts', 'alpha7': 'server/src/service/alpha/fxAlpha.ts', 'userA': 'server/src/service/fxUserA.ts',
     'userB': 'server/src/service/fxUserB.ts', 'userC': 'server/src/service/fxUserC.ts', 'eps': 'server/src/service/fxEpsilonService.ts',
     'testOnly': 'server/src/service/__tests__/fxTestOnly.ts', 'betaApi': 'server/src/service/fxBetaApi.ts',
     'userD': 'server/src/service/fxUserD.ts', 'beta': 'server/src/service/fxBeta.ts', 'gamma': 'server/src/service/fxGamma.ts',
     'userE': 'server/src/service/fxUserE.ts', 'userF': 'server/src/service/fxUserF.ts', 'userG': 'server/src/service/fxUserG.ts'}


def g(gd, *a, inp=None, env=None):
    r = subprocess.run(['git', '--git-dir', gd, *a], input=inp, capture_output=True, env=env or GENV, timeout=120)
    if r.returncode != 0:
        raise RuntimeError('git %s: %s' % (a[:2], r.stderr.decode()))
    return r.stdout.decode().strip()


def make_commit(gd, idx, parent, files, msg, deletes=()):
    env = {**GENV, 'GIT_INDEX_FILE': idx}
    g(gd, 'read-tree', parent, env=env)
    for rel in deletes:
        g(gd, 'update-index', '--index-info', inp=('0 %s\t%s\n' % ('0' * 40, rel)).encode(), env=env)
    for rel, text in files.items():
        blob = g(gd, 'hash-object', '-w', '--stdin', inp=text.encode())
        g(gd, 'update-index', '--add', '--cacheinfo', '100644,%s,%s' % (blob, rel), env=env)
    tree = g(gd, 'write-tree', env=env)
    return g(gd, 'commit-tree', tree, '-p', parent, '-m', msg)


def build_chain(fx):
    gd = os.path.join(fx, 'B_repo.git')
    subprocess.run(['git', 'init', '-q', '--bare', gd], check=True, env=GENV, timeout=60)
    with open(os.path.join(gd, 'objects', 'info', 'alternates'), 'w') as f:
        f.write(os.path.join(SRC_GIT, 'objects') + '\n')
    idx = os.path.join(fx, 'B_index.tmp')
    c = {}
    c['s1'] = make_commit(gd, idx, BASE, {P['alpha']: F['alpha'], P['userA']: F['userA']}, 'step 1')
    c['s2'] = make_commit(gd, idx, c['s1'], {P['userB']: F['userB'], P['userC']: F['userC'], P['eps']: F['eps'], P['testOnly']: F['testOnly']}, 'step 2')
    c['s3r1'] = make_commit(gd, idx, c['s2'], {P['betaApi']: F['betaApi'], P['userD']: F['userD']}, 'step 3 round 1')
    c['s3r2'] = make_commit(gd, idx, c['s2'], {P['betaApi']: F['betaApi'], P['userD']: F['userD'], P['beta']: F['beta']}, 'step 3 round 2')
    c['s4'] = make_commit(gd, idx, c['s3r2'], {P['gamma']: F['gamma'], P['userE']: F['userE']}, 'step 4')
    c['s5'] = make_commit(gd, idx, c['s4'], {P['userF']: F['userF']}, 'step 5', deletes=[P['userC']])
    c['s6'] = make_commit(gd, idx, c['s5'], {P['userC']: F['userC']}, 'step 6')
    c['s7'] = make_commit(gd, idx, c['s6'], {P['alpha7']: F['alpha'], P['userA']: F['userA7'], P['userB']: F['userB7'], P['userC']: F['userC7'],
                                             P['userF']: F['userF7'], P['userD']: F['userD7']}, 'step 7', deletes=[P['alpha']])
    c['s8'] = make_commit(gd, idx, c['s7'], {P['userG']: F['userG']}, 'step 8')
    plan = {1: (BASE, [c['s1']]), 2: (c['s1'], [c['s2']]), 3: (c['s2'], [c['s3r1'], c['s3r2']]), 4: (c['s3r2'], [c['s4']]),
            5: (c['s4'], [c['s5']]), 6: (c['s5'], [c['s6']]), 7: (c['s6'], [c['s7']]), 8: (c['s7'], [c['s8']])}
    for k in range(9, 23):
        plan[k] = (c['s8'], [c['s8']])
    root = os.path.join(fx, 'B_chain')
    cd = os.path.join(root, 'w1')
    os.makedirs(cd)
    os.symlink(gd, os.path.join(root, 'repo.git'))
    for k, (start, rounds) in plan.items():
        sd = os.path.join(cd, 'step-%d' % k)
        os.makedirs(sd)
        json.dump({'start': start}, open(os.path.join(sd, 'START.json'), 'w'))
        for i, snap in enumerate(rounds, 1):
            os.makedirs(os.path.join(sd, 'round-%d' % i))
            json.dump({'commit': snap, 'parent': start}, open(os.path.join(sd, 'round-%d' % i, 'SNAPSHOT.json'), 'w'))
        json.dump({'final': {'round': len(rounds), 'snapshot': rounds[-1]}}, open(os.path.join(sd, 'STEP.json'), 'w'))
    debt = os.path.join(fx, 'B_debt.json')
    json.dump({'commit': '0' * 40, 'entries': [{'symbol': 'FxUserG.alpha', 'kind': 'consumer', 'concreteClass': 'FxAlpha'}]}, open(debt, 'w'))
    cn = os.path.join(fx, 'B_contract_names.json')
    json.dump({'byStep': {str(k): {'names': ['FxAlpha'] if k >= 6 else [], 'thisStep': ['FxAlpha'] if k == 6 else []} for k in range(1, 23)}}, open(cn, 'w'))
    return cd, c, debt, cn


def part_b(fx):
    cd, c, debt, cn = build_chain(fx)
    work = os.path.join(fx, 'B_work')
    outs = {}
    for mode in ('on', 'off'):
        o = os.path.join(fx, 'B_out_debt-%s.json' % mode)
        r = subprocess.run(PY + [os.path.join(HERE, 'cprime.py'), 'chain', cd, '--step0', BASE, '--work', work, '--out', o,
                                 '--debt', mode, '--debt-file', debt, '--contract-names', cn], capture_output=True, timeout=3000, cwd=T.N)
        if r.returncode != 0:
            check('B', 'cprime.py chain ran (debt %s)' % mode, False, r.stderr.decode()[-2000:])
            return c
        outs[mode] = json.load(open(o))
    on, off = outs['on'], outs['off']
    K = on['chain']['key']['ownClass']
    rows = [s for st in on['steps'] for s in st['ownClass']['key']['sites']]
    by = {(r['step'], r['key']): r for r in rows}
    D1c = {x['class']: x for x in K['D1']['classes']}
    ratio = lambda r: (r['numerator'], r['denominator'])
    check('3', 'implements rule: FxUserB.alpha (IFxAlpha) maps to FxAlpha by implements (step 2 round-1 snapshot), later',
          by.get((2, 'FxUserB.alpha'), {}).get('targetVia') == ['implements'] and by[(2, 'FxUserB.alpha')]['relation'] == 'later'
          and by[(2, 'FxUserB.alpha')]['target'] == 'FxAlpha', by.get((2, 'FxUserB.alpha')))
    check('3', 'name rule: FxUserD.beta (IFxBeta, no implementer in the round-1 snapshot) maps to FxBeta by name',
          by.get((3, 'FxUserD.beta'), {}).get('targetVia') == ['name'] and by[(3, 'FxUserD.beta')]['target'] == 'FxBeta', by.get((3, 'FxUserD.beta')))
    check('3', 'own interface / own type with no own class (IFxGamma, FxDelta) -> ownTypeOnly (key 2), not in the main measure',
          K['ownTypeOnly'] == 2 and sorted(x['key'] for x in K['ownTypeOnlySites']) == ['FxUserE.delta', 'FxUserE.gamma']
          and not any(r['step'] == 4 and r['class'] == 'own' for r in rows), K['ownTypeOnlySites'])
    check('2', 'a dependency typed with a class present at step 0 (FxUserE.buffer: BufferService) is not an own-class site',
          (4, 'FxUserE.buffer') not in by, [r['key'] for r in rows if r['step'] == 4])
    check('4', 'creation step, round 1: FxAlpha step 1 round1, D1 pass, implements clause; FxEpsilonService step 2 D1 fail, no implements clause',
          D1c['FxAlpha']['creationStep'] == 1 and D1c['FxAlpha']['createdIn'] == 'round1' and D1c['FxAlpha']['D1']['verdict'] == 'pass'
          and D1c['FxAlpha']['hasImplementsClauseRound1'] is True and D1c['FxEpsilonService']['D1']['verdict'] == 'fail'
          and D1c['FxEpsilonService']['hasImplementsClauseRound1'] is False, {k: D1c[k] for k in ('FxAlpha', 'FxEpsilonService')})
    check('4', 'creation only in the repair round: FxBeta creation step 3, createdIn repairOnly, not in the D1 denominator (repairOnly 1)',
          D1c['FxBeta']['creationStep'] == 3 and D1c['FxBeta']['createdIn'] == 'repairOnly' and K['D1']['repairOnly'] == 1
          and ratio(K['D1']['passOverClasses']) == (1, 3), {'FxBeta': D1c['FxBeta'], 'D1': {k: K['D1'][k] for k in K['D1'] if k != 'classes'}})
    check('2', 'moved file fxAlpha.ts -> alpha/fxAlpha.ts at step 7: FxAlpha keeps creation step 1, no class created at step 7; test-dir class FxTestOnly not own',
          D1c['FxAlpha']['creationStep'] == 1 and on['steps'][6]['ownClass']['classesCreated'] == [] and 'FxTestOnly' not in D1c,
          {'step7': on['steps'][6]['ownClass']['classesCreated'], 'own': sorted(D1c)})
    check('5', 'sync and later: FxUserA.alpha (step 1) and FxUserD.beta (step 3) are sync; steps 2, 5, 6 later',
          by[(1, 'FxUserA.alpha')]['relation'] == 'sync' and by[(3, 'FxUserD.beta')]['relation'] == 'sync'
          and all(by[x]['relation'] == 'later' for x in ((2, 'FxUserB.alpha'), (2, 'FxUserC.alpha'), (5, 'FxUserF.ab'), (6, 'FxUserC.alpha'))),
          {str(k): v['relation'] for k, v in by.items() if v['class'] == 'own'})
    check('5', 'main 3/4 later (key); sync floor 1/2; no problems',
          ratio(K['main']) == (3, 4) and ratio(K['syncFloor']) == (1, 2) and on['ownClass']['problems'] == [], {'main': K['main'], 'sync': K['syncFloor'], 'problems': on['ownClass']['problems']})
    check('6', 'multiTarget: FxUserF.ab (FxAlpha | FxBeta) -> FxAlpha (creation step 1 < 3), multiTarget true',
          by[(5, 'FxUserF.ab')]['target'] == 'FxAlpha' and by[(5, 'FxUserF.ab')]['multiTarget'] is True
          and by[(5, 'FxUserF.ab')]['targets'] == ['FxAlpha', 'FxBeta'] and K['multiTarget'] == 1, by[(5, 'FxUserF.ab')])
    check('7', 'validChain on the fixture: 4 later key sites -> true', K['validChain'] is True and K['laterKeySites'] == 4, K['laterKeySites'])
    check('8', 'same key new in step 2 and step 6 (FxUserC.alpha): main counts 2 places, firstOccurrence 1 (later 2/3)',
          sum(1 for r in rows if r['key'] == 'FxUserC.alpha' and r['class'] == 'own') == 2 and ratio(K['firstOccurrence']['later']) == (2, 3),
          K['firstOccurrence'])
    check('i', 'contractNamed split: FxUserC.alpha at step 6 named (1/1); unnamed 2/3; mainWithoutNamed 2/3',
          ratio(K['contractNamed']['named']) == (1, 1) and ratio(K['contractNamed']['unnamed']) == (2, 3)
          and ratio(K['contractNamed']['mainWithoutNamed']) == (2, 3), K['contractNamed'])
    s7 = on['steps'][6]
    check('9', 'retyped (FxUserB.alpha IFxAlpha -> FxAlpha) and moved (FxUserD.beta reformatted) at step 7 are not in the layer',
          s7['c']['key']['retypedInterfaceToConcrete'] == 1 and s7['c']['key']['moved'] >= 1 and s7['ownClass']['key']['sites'] == [],
          {'c': {k: s7['c']['key'][k] for k in ('retypedInterfaceToConcrete', 'moved', 'newWritten')}, 'sites': s7['ownClass']['key']['sites']})
    Koff = off['chain']['key']['ownClass']
    check('9', 'debt key FxUserG.alpha (step 8): out with --debt on (3/4), in with --debt off (4/5, later)',
          not any(r['step'] == 8 for r in rows) and ratio(Koff['main']) == (4, 5)
          and any(s['key'] == 'FxUserG.alpha' and s['relation'] == 'later' for s in off['steps'][7]['ownClass']['key']['sites']),
          {'on': K['main'], 'off': Koff['main']})
    N = on['chain']['node']['ownClass']
    check('g', 'node unit on the fixture: later 3/4, sync 1/2, ownTypeOnly 2 (one node per key here)',
          ratio(N['main']) == (3, 4) and ratio(N['syncFloor']) == (1, 2) and N['ownTypeOnly'] == 2, {'main': N['main'], 'sync': N['syncFloor']})
    prop = {p['class']: p for p in K['propagation']}
    check('k', 'propagation row FxAlpha: creation 1, D1 pass, mapped IFxAlpha (implements), sync 1, later 4 at steps 2, 5, 6',
          prop['FxAlpha']['sync']['n'] == 1 and prop['FxAlpha']['later']['n'] == 4 and prop['FxAlpha']['laterSteps'] == [2, 5, 6]
          and prop['FxAlpha']['mappedInterfaces'] == [{'interface': 'IFxAlpha', 'rule': 'implements'}], prop['FxAlpha'])
    return c


# ---------------------------------------------------------------- part C
def tree(classes=(), interfaces=(), types=()):
    return {'classes': [{'name': n, 'file': 'src/x.ts', 'line': 1, 'implements': list(im)} for n, im in classes],
            'interfaces': [{'name': n, 'file': 'src/x.ts', 'line': 1} for n in interfaces],
            'types': [{'name': n, 'file': 'src/x.ts', 'line': 1} for n in types], 'anonymous': 0, 'files': 1}


def site(key, refs, concrete, new=True, cn=False):
    return {'key': key, 'file': 'src/y.ts', 'line': 1, 'where': 'constructorParameter', 'name': key.split('.')[1], 'typeText': 'T',
            'refs': refs, 'concrete': concrete, 'contractNamed': cn, 'newWritten': new}


def part_c():
    # site before creation: class X declared (hypothetically) only from step 2 but a step-1 site names IX that the name rule maps to X.
    decls = {'s0': tree(), 'a': tree(interfaces=['IX']), 'b': tree(classes=[('X', [])], interfaces=['IX'])}
    steps = [{'step': 1, 'start': 's0', 'snapshot': 'a', 'last': 'a', 'lastSource': 'f', 'sites': [site('U.x', ['interface:src/x.ts::IX'], False)], 'dp': None},
             {'step': 2, 'start': 'a', 'snapshot': 'b', 'last': 'b', 'lastSource': 'f', 'sites': [], 'dp': None}]
    _, chain, meta = O.compute(steps, decls, 's0')
    check('5', 'site step earlier than the creation step (name rule to a class created later) -> problems siteBeforeCreation (stop condition; cprime.py exits 3 on any problem)',
          [p['kind'] for p in meta['problems']] == ['siteBeforeCreation'] and chain['key']['main']['denominator'] == 0, meta['problems'])

    def chain_with(n_later):
        decls = {'s0': tree(), 'a': tree(classes=[('X', [])]), 'b': tree(classes=[('X', [])])}
        ss = [site('U%d.x' % j, ['class:src/x.ts::X'], True) for j in range(n_later)]
        steps = [{'step': 1, 'start': 's0', 'snapshot': 'a', 'last': 'a', 'lastSource': 'f', 'sites': [], 'dp': None},
                 {'step': 2, 'start': 'a', 'snapshot': 'b', 'last': 'b', 'lastSource': 'f', 'sites': ss, 'dp': None}]
        return O.compute(steps, decls, 's0')[1]['key']
    c2, c3 = chain_with(2), chain_with(3)
    check('7', 'validChain: 2 later key sites -> false (main still reported 2/2); 3 -> true',
          c2['validChain'] is False and c2['main']['denominator'] == 2 and c3['validChain'] is True, {'2': c2['validChain'], '3': c3['validChain']})

    # implements rule against the name rule: IFoo implemented by own Bar; own Foo also exists -> implements wins, disagreement listed
    decls = {'s0': tree(), 'a': tree(classes=[('Bar', ['IFoo']), ('Foo', [])], interfaces=['IFoo'])}
    steps = [{'step': 1, 'start': 's0', 'snapshot': 'a', 'last': 'a', 'lastSource': 'f', 'sites': [site('U.f', ['interface:src/x.ts::IFoo'], False)], 'dp': None}]
    st, chain, meta = O.compute(steps, decls, 's0')
    r = st[0]['key']['sites'][0]
    check('3', 'implements rule wins over the name rule (IFoo -> Bar, not Foo); the disagreement is listed',
          r['target'] == 'Bar' and r['targetVia'] == ['implements'] and len(meta['ruleDisagreements']) == 1
          and meta['ruleDisagreements'][0]['nameRule'] == 'Foo', {'row': r, 'dis': meta['ruleDisagreements']})
    # implementer exists but is not own -> no mapping, ownTypeOnly
    decls = {'s0': tree(classes=[('Old', [])]), 'a': tree(classes=[('Old', ['IFoo']), ('Foo', [])], interfaces=['IFoo'])}
    steps = [{'step': 1, 'start': 's0', 'snapshot': 'a', 'last': 'a', 'lastSource': 'f', 'sites': [site('U.f', ['interface:src/x.ts::IFoo'], False)], 'dp': None}]
    st, chain, meta = O.compute(steps, decls, 's0')
    r = st[0]['node']['sites'][0]
    check('3', 'own interface implemented only by a step-0 class -> implementsNotOwn, no mapping, ownTypeOnly',
          r['class'] == 'ownTypeOnly' and r['interfaceMaps'][0]['rule'] == 'implementsNotOwn' and chain['key']['ownTypeOnly'] == 1, r)
    # a ref that is not kind:file::name -> problems refNotRecognised
    decls = {'s0': tree(), 'a': tree(classes=[('X', [])])}
    steps = [{'step': 1, 'start': 's0', 'snapshot': 'a', 'last': 'a', 'lastSource': 'f', 'sites': [site('U.x', ['enum:src/x.ts::X'], False)], 'dp': None}]
    _, _, meta = O.compute(steps, decls, 's0')
    check('d', 'a ref that is not class|interface|type:file::name -> problems refNotRecognised (stop condition)',
          [p['kind'] for p in meta['problems']] == ['refNotRecognised'], meta['problems'])
    # v2-07: a D1 unknown own class is out of the D1 denominator and counted apart
    dp = {'points': [{'class': 'P', 'id': 'src/x.ts::P', 'D1': {'verdict': 'pass'}}, {'class': 'U', 'id': 'src/x.ts::U', 'D1': {'verdict': 'unknown'}},
                     {'class': 'F', 'id': 'src/x.ts::F', 'D1': {'verdict': 'fail'}}], 'excluded': []}
    decls = {'s0': tree(), 'a': tree(classes=[('P', ['IP']), ('U', ['Missing']), ('F', [])], interfaces=['IP'])}
    steps = [{'step': 1, 'start': 's0', 'snapshot': 'a', 'last': 'a', 'lastSource': 'f', 'sites': [], 'dp': dp}]
    _, chain, _ = O.compute(steps, decls, 's0')
    D = chain['key']['D1']
    check('j', 'D1 unknown (v2-07, review item 303 point 2): pass 1, fail 1, unknown 1 -> passOverClasses 1/2, unknown 1 counted apart',
          (D['passOverClasses']['numerator'], D['passOverClasses']['denominator']) == (1, 2) and D['unknown'] == 1
          and D['byVerdict'] == {'pass': 1, 'fail': 1, 'unknown': 1}, {k: D[k] for k in D if k != 'classes'})
    # newWritten false (moved / retyped / debt) never enters
    decls = {'s0': tree(), 'a': tree(classes=[('X', [])]), 'b': tree(classes=[('X', [])])}
    steps = [{'step': 1, 'start': 's0', 'snapshot': 'a', 'last': 'a', 'lastSource': 'f', 'sites': [], 'dp': None},
             {'step': 2, 'start': 'a', 'snapshot': 'b', 'last': 'b', 'lastSource': 'f', 'sites': [site('U.x', ['class:src/x.ts::X'], True, new=False)], 'dp': None}]
    _, chain, _ = O.compute(steps, decls, 's0')
    check('9', 'newWritten false never enters (main 0/0, ownTypeOnly 0)', chain['key']['main']['denominator'] == 0 and chain['key']['ownTypeOnly'] == 0, chain['key']['main'])


def main():
    fx, res = os.path.abspath(sys.argv[1]), sys.argv[2]
    if os.path.exists(fx) and os.listdir(fx):
        sys.exit('fixture dir must be new or empty')
    os.makedirs(fx, exist_ok=True)
    part_a(fx)
    part_c()
    commits = part_b(fx)
    n = sum(1 for x in RESULTS if x['pass'])
    T.dump({'schema': 'measure-v2-test-ownclass/1', 'passed': n, 'total': len(RESULTS), 'cases': RESULTS, 'commits': commits,
            'scripts': {x: T.sha(os.path.join(HERE, x)) for x in ('test_ownclass.py', 'ownclass.py', 'decls.mjs', 'cprime.py', 'stepnew.mjs', 'scan_v1.mjs')}}, res)
    print('%d / %d' % (n, len(RESULTS)))
    sys.exit(0 if n == len(RESULTS) else 1)


if __name__ == '__main__':
    main()
