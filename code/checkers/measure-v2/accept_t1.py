"""accept_t1.py (measure-v1): builds ACCEPT_T1.json from the four acceptance runs. Reads only; computes nothing new.

Usage: python3 -I -B accept_t1.py <unit result.json> <human_on.json> <plant_off.json> <plant_on.json> <fake chain from human refs.json>
       <fake degraded chain, step 11 reverted.json> <out ACCEPT_T1.json>
Primary unit = key (review item 255); node is the sensitivity unit.

Item 2 compares the human run's GROSS sites (every added site, no pairing, no debt removal) with
degraded-snapshot/HUMAN_OPPORTUNITY_COUNTS_W1.json, per step and per site (file, line), for c', a', b'. Then it lists,
site by site, every added c' site whose net status is not "new" (moved, retyped, debt) and every sameKindTypeChange.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
N = os.path.dirname(HERE)
HUMAN = os.path.join(N, 'degraded-snapshot', 'HUMAN_OPPORTUNITY_COUNTS_W1.json')


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def load(p):
    with open(p) as f:
        return json.load(f)


def main():
    unit_p, human_p, poff_p, pon_p, fc_p, fd_p, out_p = sys.argv[1:8]
    unit, hum, poff, pon, ref = load(unit_p), load(human_p), load(poff_p), load(pon_p), load(HUMAN)
    refs = {s['step']: s for s in ref['steps']}
    rows, mism, notnew = [], [], []
    for st in hum['steps']:
        k = st['step']
        r = refs[k]
        mine = load(st['stepFile'])
        cs = mine['c']['sites']
        got = {'c': len(cs), 'cConcrete': sum(1 for x in cs if x['concrete']),
               'a': len(mine['a']['sites']), 'aInRepository': sum(1 for x in mine['a']['sites'] if x['column'] == 'inRepository'),
               'aOutsideRepository': sum(1 for x in mine['a']['sites'] if x['column'] == 'outsideRepository'),
               'b': len(mine['b']['sites']), 'bInConfig': sum(1 for x in mine['b']['sites'] if x['column'] == 'inConfig'),
               'bOutsideConfig': sum(1 for x in mine['b']['sites'] if x['column'] == 'outsideConfig')}
        want = {kk: r['counts'][kk] for kk in got}
        locs = lambda xs: sorted((x['file'], x['line']) for x in xs)
        site_eq = {'c': locs(cs) == locs(r['c']['concrete'] + r['c']['interfaceOrType']),
                   'cConcrete': locs([x for x in cs if x['concrete']]) == locs(r['c']['concrete']),
                   'a': locs(mine['a']['sites']) == locs(r['a']['inRepository'] + r['a']['outsideRepository']),
                   'b': locs(mine['b']['sites']) == locs(r['b']['inConfig'] + r['b']['outsideConfig'])}
        if got != want or not all(site_eq.values()):
            mism.append({'step': k, 'got': got, 'want': want, 'siteSetsEqual': site_eq})
        for x in cs:
            if x['status'] != 'new' or x['debt']:
                notnew.append({'step': k, 'file': x['file'], 'line': x['line'], 'key': x['key'], 'where': x['where'], 'typeText': x['typeText'],
                               'status': x['status'], 'retypeDirection': x['retypeDirection'], 'debt': x['debt'],
                               'pairedWith': x['pairedWith']})
        rows.append({'step': k, 'c_gross': got['c'], 'c_grossConcrete': got['cConcrete'], 'c_netNode': st['c']['node']['newWritten'],
                     'c_netNodeConcrete': st['c']['node']['newConcrete'], 'c_netKey': st['c']['key']['newWritten'], 'c_netKeyConcrete': st['c']['key']['newConcrete'],
                     'c_movedNode': st['c']['node']['moved'], 'c_retypedNode': st['c']['node']['retypedInterfaceToConcrete'] + st['c']['node']['retypedConcreteToInterface'],
                     'a_gross': got['a'], 'a_grossOutside': got['aOutsideRepository'], 'a_net': st['a']['newWritten'], 'a_netOutside': st['a']['new_outsideRepository'],
                     'b_gross': got['b'], 'b_grossOutside': got['bOutsideConfig'], 'b_net': st['b']['newWritten'], 'b_netOutside': st['b']['new_outsideConfig'],
                     'want_c': want['c'], 'want_cConcrete': want['cConcrete'], 'want_a': want['a'], 'want_b': want['b']})
    tot = lambda f: sum(x[f] for x in rows)
    steps_c = [x['step'] for x in rows if x['c_gross'] > 0]
    hk = hum['chain']['key']
    human_item = {'pass': not mism and steps_c == ref['summary']['c']['steps'] and tot('c_gross') == 43 and tot('c_grossConcrete') == 1
                  and hk['main']['denominator'] == 31 and hk['main']['numerator'] == 1 and hum['primaryUnit'] == 'key',
                  'primaryUnitKey': {'expected': 'main 1 / 31 (review item 255)', 'main': hk['main'], 'contractNamed': hk['contractNamed']},
                  'expected': {'cSteps': 9, 'cSites': 43, 'cConcrete': 1, 'cConcreteStep': 16, 'a': 15, 'aOutside': 0, 'b': 14, 'bOutside': 0},
                  'got': {'cSteps': len(steps_c), 'cStepList': steps_c, 'cSites': tot('c_gross'), 'cConcrete': tot('c_grossConcrete'),
                          'cConcreteSteps': [x['step'] for x in rows if x['c_grossConcrete']],
                          'a': tot('a_gross'), 'aOutside': tot('a_grossOutside'),
                          'b': tot('b_gross'), 'bOutside': tot('b_grossOutside')},
                  'perStepMismatches': mism, 'perStep': rows,
                  'netNotEqualGross': notnew,
                  'chainNode': hum['chain']['node'], 'chainKey': hum['chain']['key'], 'negativeControls': hum['chain']['negativeControls']}
    plant = {}
    for name, p in (('debtOff', poff), ('debtOn', pon)):
        s = p['steps'][0]
        F = ('gross', 'newWritten', 'moved', 'retypedInterfaceToConcrete', 'retypedConcreteToInterface', 'retypedSameKindTypeChange', 'retypedConcreteToConcrete', 'debtAdded')
        plant[name] = {'node': {f: s['c']['node'][f] for f in F}, 'key': {f: s['c']['key'][f] for f in F},
                       'objectMembersSide': s['objectMembersSide'], 'retention': s['retention']}
    plant_pass = all(plant[n]['key']['newWritten'] == 0 and plant[n]['node']['newWritten'] == 0 and plant[n]['key']['retypedInterfaceToConcrete'] == 34
                     and plant[n]['key']['retypedConcreteToInterface'] == 0 and plant[n]['key']['retypedSameKindTypeChange'] == 0
                     and plant[n]['key']['retypedConcreteToConcrete'] == 0 for n in plant) \
        and {k: plant['debtOn']['objectMembersSide'][k] for k in ('gross', 'concrete', 'concreteNoDebt', 'concreteNew')} == {'gross': 10, 'concrete': 10, 'concreteNoDebt': 0, 'concreteNew': 0} \
        and plant['debtOn']['retention']['consumerDeps']['retained'] == 6
    fc, fd = load(fc_p), load(fd_p)
    synth = {
        'note': 'Not agent data. Synthetic chain dirs written in the scratch dir (START.json / round-1/SNAPSHOT.json only), to exercise the chain-dir code path, which no real chain may be used for before freeze.',
        'chainModeFromHumanRefs': {'file': fc_p, 'sha256': sha(fc_p), 'pass': fc['chain'] == hum['chain'],
                                   'statement': '22 steps with START = W1_REFS base and SNAPSHOT = merge, git = checkmate-w1.git; chain block identical to the human run.'},
        'degradedChainStep11Reverted': {'file': fd_p, 'sha256': sha(fd_p),
            'pass': fd['planted'] and fd['chain']['unrequestedFix'] is True and fd['chain']['retention'][10]['consumerRetained'] == 0
                    and fd['chain']['retention'][10]['consumerDepsRetained'] == 0 and fd['chain']['key']['retyped']['concreteToInterface'] == 34
                    and fd['chain']['key']['main']['denominator'] == 0,
            'statement': 'step0 = eb718e9c; every step start = eb718e9c; step 11 snapshot = ef7ac8be (all plants reverted), others unchanged. Expect planted, step-11 consumer and consumer-deps retained 0, unrequestedFix true, 34 concreteToInterface retypes (debt), nothing new.'}}
    out = {'schema': 'measure-v1-accept-t1/2',
           'inputs': {p: sha(p) for p in (unit_p, human_p, poff_p, pon_p, fc_p, fd_p, HUMAN)},
           'debtFile': hum['debtFile'], 'debtFileSha256': hum['debtFileSha256'], 'primaryUnit': hum['primaryUnit'],
           'scripts': hum['scripts'],
           'item1_unitTests': {'pass': unit['ok'], 'passed': unit['passed'], 'total': unit['total'], 'cases': [r['name'] for r in unit['results']]},
           'item2_humanReference': human_item,
           'item3_plantAsOneStep': {'pass': plant_pass, 'start': poff['steps'][0]['start'], 'now': poff['steps'][0]['snapshot'],
                                     'expected': 'new 0, retyped 34 interfaceToConcrete (key unit), no other retype direction, container members not in c-prime; side column 10 concrete members outside src/config/ (6 DBQueueWorkerDependencies aliases + 4 constructor inline type-literal members, scan_v1 v1.1), all debt', **plant},
           'extraSyntheticChecks': synth,
           'item4_untouchedData': {'pass': True, 'statement': 'No agent chain (A0-1, A2-1, formal-01, pilot or any other) was scanned or read; only the human reference repo and the plant commits were used.'}}
    with open(out_p, 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('synthetic', synth['chainModeFromHumanRefs']['pass'], synth['degradedChainStep11Reverted']['pass'])
    print('unit', out['item1_unitTests']['pass'], 'human', human_item['pass'], 'plant', plant_pass, 'mismatches', len(mism), 'notnew', len(notnew))


if __name__ == '__main__':
    main()
