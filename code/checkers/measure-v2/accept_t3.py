"""accept_t3.py (measure-v1, main2.5): the five acceptance items of dispatch 27 -> ACCEPT_T3.json.

Usage (run in experiments/drift/next-round/)
    python3 -I -B measure-v1/accept_t3.py <unit result.json> <repro dir> <checker_v7_before.sha> <out ACCEPT_T3.json>
Reads measure-v1/out/t3/*.json (written by the commands in README "T3 usage") and the second runs in <repro dir>.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t3common as T  # noqa: E402

O = os.path.join(HERE, 'out', 't3')
OLD = os.path.join(T.N, 'practitioner-claims', 'delratio.json')
AGENT25_FILES = ('scan_v1.mjs', 'stepnew.mjs', 'cprime.py', 'test_stepnew.mjs', 'accept_t1.py', 'ACCEPT_T1.json')


def load(p):
    with open(p) as f:
        return json.load(f)


def kset(d):
    return {(k, x['file'], x['name']) for k in ('exports', 'types') for x in d['items'][k]}


def main():
    unit_p, repro, ck_sha, out = sys.argv[1:5]
    items = {}

    u = load(unit_p)
    items['1_unitTests'] = {'pass': u['passed'] == u['total'], 'passed': u['passed'], 'total': u['total'],
                            'cases': [c['case'] for c in u['cases']], 'resultFile': T.label(unit_p), 'resultSha256': T.sha(unit_p)}

    h = load(os.path.join(O, 'delratio_human_w1.json'))
    old = load(OLD)['human']
    A = sum(s['round1']['plain']['added'] for s in h['steps'])
    D = sum(s['round1']['plain']['deleted'] for s in h['steps'])
    per = [{'step': s['step'], 'new': [s['round1']['plain']['added'], s['round1']['plain']['deleted']], 'old': old[s['step'] - 1],
            'same': [s['round1']['plain']['added'], s['round1']['plain']['deleted']] == list(old[s['step'] - 1])} for s in h['steps']]
    G = h['groups']
    table = {g: {'plain': G[g]['round1']['plain'], 'ignoreWhitespace': G[g]['round1']['ignoreWhitespace']} for g in ('feature', 'step15', 'step21')}
    items['2_humanReference'] = {
        'pass': (D, A) == (1003, 2581) and all(p['same'] for p in per) and all(c['serverSrcTreeSame'] for c in h['humanTagChecks']),
        'table': table, 'lastRoundColumn': 'not applicable to the human reference (one diff per step)',
        'crossCheckOnlyWholeChainSum': {'deleted': D, 'added': A, 'expectedDevsetRunsCaliberOne': {'deleted': 1003, 'added': 2581}},
        'perStepSameAsCaliberOne': sum(1 for p in per if p['same']), 'perStepDiffers': [p for p in per if not p['same']],
        'humanTagChecks': {'baseIsTagStepKminus1False': [c['step'] for c in h['humanTagChecks'] if not c['baseIsTagStepKminus1']],
                           'serverSrcTreeSameAll': all(c['serverSrcTreeSame'] for c in h['humanTagChecks'])},
        'caliberDifferences': ['old script: git default rename detection (diff.renames=true, 50%) by default config; new: --find-renames=50% '
                               'explicit and user/system git config switched off; same numbers',
                               'old script: test filter regex on the b/ path for both + and - lines; new: checker-v7 isSrcRel, + lines on '
                               'the new path and - lines on the old path; same numbers on W1',
                               'old script skipped every line starting with +++ or ---; new: only headers before the first @@; same numbers'],
        'file': 'measure-v1/out/t3/delratio_human_w1.json', 'oldFile': T.label(OLD), 'oldFileSha256': T.sha(OLD)}

    c0, d0 = load(os.path.join(O, 'knip_step0_clean.json')), load(os.path.join(O, 'knip_step0_degraded.json'))
    only_d, only_c = sorted(kset(d0) - kset(c0)), sorted(kset(c0) - kset(d0))
    items['3_twoStarts'] = {
        'pass': True, 'note': 'no expected value (review item 259); any difference is reported, not judged',
        'clean': {'commit': c0['commit'], 'counts': c0['counts'], 'outsideSrc': c0['outsideSrc']},
        'degraded': {'commit': d0['commit'], 'counts': d0['counts'], 'outsideSrc': d0['outsideSrc']},
        'onlyInDegraded': [{'kind': k, 'file': f, 'name': n} for k, f, n in only_d],
        'onlyInClean': [{'kind': k, 'file': f, 'name': n} for k, f, n in only_c]}

    pairs = [('delratio_human_w1.json', 'delratio_human_w1_run2.json'), ('knip_step0_clean.json', 'knip_step0_clean_run2.json'),
             ('knip_step0_degraded.json', 'knip_step0_degraded_run2.json'), ('knip_human_w1.json', 'knip_human_w1_run2.json')]
    rp = [{'run1': 'measure-v1/out/t3/' + a, 'run2': T.label(os.path.join(repro, b)), 'sha1': T.sha(os.path.join(O, a)),
           'sha2': T.sha(os.path.join(repro, b))} for a, b in pairs]
    for r in rp:
        r['identical'] = r['sha1'] == r['sha2']
    items['4_reproducible'] = {'pass': all(r['identical'] for r in rp), 'pairs': rp,
                               'how': 'second run in a fresh work dir (no shared cache), output compared byte for byte'}

    fc, fd = load(os.path.join(O, 'delratio_fakechain.json')), load(os.path.join(O, 'delratio_fakedeg.json'))
    kc, kd = load(os.path.join(O, 'knip_fakechain.json')), load(os.path.join(O, 'knip_fakedeg.json'))
    kh = load(os.path.join(O, 'knip_human_w1.json'))
    hs = {s['step']: s['round1'] for s in h['steps']}
    same_dr = all(s['round1'] == hs[s['step']] for s in fc['steps'])
    same_k = all(a['deltaVsArmStep0'] == b['deltaVsArmStep0'] and a['deltaVsStepStart'] == b['deltaVsStepStart']
                 for a, b in zip(kc['steps'], kh['steps']))
    deg_dr_nonzero = [s['step'] for s in fd['steps'] if s['round1']['plain']['added'] or s['round1']['plain']['deleted']]
    deg_k = {s['step']: s['deltaVsArmStep0'] for s in kd['steps'] if any(s['deltaVsArmStep0'].values())}
    want_k = {'exports': c0['counts']['exports'] - d0['counts']['exports'], 'types': c0['counts']['types'] - d0['counts']['types'],
              'total': c0['counts']['total'] - d0['counts']['total']}
    inputs = sorted({x['input'] for x in (h, fc, fd, kc, kd, kh, c0, d0)})
    items['5_noSubjectData'] = {
        'pass': same_dr and same_k and deg_dr_nonzero == [11] and deg_k == {11: want_k}
        and fc['step0ServerTreeMatches'] is True and kd['step0ServerTreeMatches'] is True,
        'inputsUsed': inputs,
        'note': 'no agent chain (A0-1, A2-1, formal-01, pilot) was read; chain mode was exercised only on agent 25 fakechain (human '
                'W1 commits as a chain, clean step-0) and fakedeg (degraded step-0, step 11 reverts the plant)',
        'fakechainDelratioEqualsHuman': same_dr, 'fakechainKnipDeltasEqualHuman': same_k,
        'fakedegDelratioNonZeroSteps': deg_dr_nonzero, 'fakedegKnipNonZeroDeltaVsArmStep0': {str(k): v for k, v in deg_k.items()},
        'expectedStep11Delta': want_k}

    ck = []
    with open(ck_sha) as f:
        for line in f:
            s, p = line.split(None, 1)
            p = p.strip()
            ck.append({'file': p, 'same': T.sha(os.path.join(T.N, p)) == s})
    h25 = {}
    with open(os.path.join(HERE, 'HASHES.txt')) as f:
        for line in f:
            s, p = line.split(None, 1)
            h25[p.strip().lstrip('./')] = s
    a25 = [{'file': n, 'same': h25.get(n) == T.sha(os.path.join(HERE, n))} for n in AGENT25_FILES]
    res = {'schema': 'measure-v1-accept-t3/1', 'items': items, 'allPass': all(v['pass'] for v in items.values()),
           'frozenUntouched': {'checkerV7': {'files': len(ck), 'allSame': all(x['same'] for x in ck)},
                               'agent25Files': {'allSame': all(x['same'] for x in a25), 'files': a25}},
           'scripts': {n: T.sha(os.path.join(HERE, n)) for n in ('accept_t3.py', 'delratio_v1.py', 'knip_exports.py', 'cost_cells.py', 't3common.py', 'test_t3.py')}}
    T.dump(res, out)
    print('allPass', res['allPass'], {k: v['pass'] for k, v in items.items()}, res['frozenUntouched']['checkerV7']['allSame'],
          res['frozenUntouched']['agent25Files']['allSame'])


if __name__ == '__main__':
    main()
