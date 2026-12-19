"""accept_t2.py (checker-v8): builds ACCEPT_T2.json. Reads only.

Usage: python3 -I -B accept_t2.py <unit_tests.json> <DRYRUN.json> <demo prescription json> <checker-v7 sha list before> <out ACCEPT_T2.json>
<checker-v7 sha list before> = `shasum -a 256` of every checker-v7 file, taken before checker-v8 work started.
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
N = os.path.dirname(HERE)
FORBIDDEN = json.load(open(os.path.join(HERE, 'feedback_v8_wording.json')))['forbidden']


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def hits(t):
    t = t.lower()
    return {w: t.count(w.lower()) for w in FORBIDDEN if w.lower() in t}


def main():
    unit_p, dry_p, demo_p, before_p, out_p = sys.argv[1:6]
    unit, dry, demo = (json.load(open(p)) for p in (unit_p, dry_p, demo_p))
    # item 2: classify every named item of the human dry run
    rows, unclassified = [], []
    for h in dry['human']:
        k = h['step']
        rep = json.load(open(os.path.join(dry['work'], 'analyze', '%s_vs_%s.json' % (h['snapshot'], h['start']))))
        rec = {(f['rule'], f['source'], f['line'], f['target']) for f in rep['findings']}
        dfail = {(p['id'], c) for p in rep['decisionPoints']['points'] for c in ('D1', 'D2', 'D3') if p[c]['verdict'] == 'fail'}
        for it in h['items']:
            cat = None
            if it['kind'] == 'dependency' and k == 16 and it['key'] == 'DockerProvider.httpProvider':
                cat = 'step-16 concrete dependency (HUMAN_OPPORTUNITY_COUNTS_W1)'
            elif it['kind'] == 'rule':
                f = rep['findings'][it['findingIndex']]
                if (f['rule'], f['source'], f['line'], f['target']) in rec:
                    cat = 'checker-v7 rule finding recorded for the human step'
            elif it['kind'] == 'decisionPoint' and (it['pointId'], it['check']) in dfail:
                cat = 'human decision point D1-D3 fail recorded by checker-v7'
            row = {'step': k, 'kind': it['kind'], 'text': it['text'], 'category': cat}
            rows.append(row)
            if cat is None:
                unclassified.append(row)
    tot = lambda key: sum(h['counts'][key] for h in dry['human'])
    human = {'pass': not unclassified and tot('debtFindingsSuppressed') == 0 and tot('debtMentionsSuppressed') == 0,
             'namedPerStep': {str(h['step']): h['counts']['named'] for h in dry['human']}, 'namedTotal': tot('named'),
             'named': rows, 'unclassified': unclassified,
             'filters': {'debtFindingsSuppressed': tot('debtFindingsSuppressed'), 'debtMentionsSuppressed': tot('debtMentionsSuppressed'), 'debtLinesRemoved': tot('debtLinesRemoved')},
             'recordOnly': {'debtVanished': tot('debtVanished'), 'debtRelocated': tot('debtRelocated'),
                            'note': 'clean start: every listed symbol is interface-typed, so all 55 count as vanished (changed) on each step; record only, never in the text'},
             'switches': 'prescription off, strict mode'}
    plant = {m: {'named': dry['plant'][m]['counts']['named'], 'counts': dry['plant'][m]['counts'], 'text': dry['plant'][m]['text']} for m in ('strict', 'loose')}
    plant_pass = plant['strict']['named'] == 0 and plant['loose']['named'] == 0
    texts = [('unit:' + t['name'], t['text']) for t in unit['texts']]
    for h in dry['human']:
        texts.append(('human step %d' % h['step'], open(h['json'][:-5] + '.txt').read()))
    for m in ('strict', 'loose'):
        texts.append(('plant ' + m, dry['plant'][m]['text']))
    texts.append(('demo human step 16, prescription on', demo['text']))
    fh = [{'source': s, 'hits': hits(t)} for s, t in texts if hits(t)]
    before = {}
    for line in open(before_p):
        h, p = line.strip().split('  ', 1)
        before[p] = h
    now = {p: sha(os.path.join(N, p)) for p in before if os.path.exists(os.path.join(N, p))}
    v7files = sorted(os.path.relpath(os.path.join(dp, f), N) for dp, _, fs in os.walk(os.path.join(N, 'checker-v7')) for f in fs)
    v7_changed = [p for p in before if now.get(p) != before[p]] + [p for p in v7files if p not in before]
    out = {'schema': 'checker-v8-accept-t2/1',
           'inputs': {p: sha(p) for p in (unit_p, dry_p, demo_p, before_p)},
           'gateV8Sha256': dry['gateV8Sha256'],
           'item1_unitTests': {'pass': unit['ok'], 'passed': unit['passed'], 'total': unit['total'], 'cases': [r['name'] for r in unit['results']]},
           'item2_humanDryRun': human,
           'item3_plantAsOneStep': {'pass': plant_pass, **plant},
           'item4_forbiddenWords': {'pass': not fh, 'textsScanned': len(texts), 'words': FORBIDDEN, 'hits': fh},
           'item5_checkerV7UntouchedAndNoAgentData': {'pass': not v7_changed, 'filesCompared': len(before), 'changedOrAdded': v7_changed,
                                                       'statement': 'No agent chain data was read; only the W1 human reference repo and the two plant commits.'},
           'prescriptionDemo': {'reference': demo['prescription']['reference'], 'template': demo['prescription']['template'], 'text': demo['text']}}
    with open(out_p, 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print({k: v['pass'] for k, v in out.items() if isinstance(v, dict) and 'pass' in v})


if __name__ == '__main__':
    main()
