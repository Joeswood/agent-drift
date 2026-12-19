"""dryrun_v8.py (checker-v8): gate dry runs for acceptance T2 items 2 and 3. Human reference and plant commits only.

Usage: python3 -I -B dryrun_v8.py <work dir> <out dir>
<work dir> = a measure-v1 cprime.py cache (snap/, scan/ from scan_v1 v1.1, analyze/ from checker-v7 analyze.mjs with
CHAIN7_SKIP_CLONES=1, diff/ from git diff -U0 --find-renames). Runs gate_v8.mjs:
  human  W1 steps 1..22 (W1_REFS.json base -> merge), prescription off, strict mode;
  plant  ef7ac8be -> eb718e9c as one step, strict and loose.
Writes <out>/human/step-<k>.json|.txt, <out>/plant_<mode>.json|.txt and <out>/DRYRUN.json (summary).
"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
N = os.path.dirname(HERE)
GATE = os.path.join(HERE, 'gate_v8.mjs')
CLEAN, DEG = 'ef7ac8bef8fc659620f240f18eacbd086e0af5e7', 'eb718e9cc924ab6284ba0c2ab878a8d4a71ecda5'


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def gate(w, start, now, out, mode='strict', prescription='off'):
    for p in (os.path.join(w, 'snap', start), os.path.join(w, 'snap', now), os.path.join(w, 'scan', start + '.json'), os.path.join(w, 'scan', now + '.json'),
              os.path.join(w, 'analyze', '%s_vs_%s.json' % (now, start)), os.path.join(w, 'diff', '%s_%s.diff' % (start, now))):
        if not os.path.exists(p):
            raise RuntimeError('missing cache file ' + p)
    r = subprocess.run(['node', GATE, '--start', os.path.join(w, 'snap', start), '--now', os.path.join(w, 'snap', now),
                        '--report', os.path.join(w, 'analyze', '%s_vs_%s.json' % (now, start)), '--diff', os.path.join(w, 'diff', '%s_%s.diff' % (start, now)),
                        '--start-facts', os.path.join(w, 'scan', start + '.json'), '--now-facts', os.path.join(w, 'scan', now + '.json'),
                        '--mode', mode, '--prescription', prescription, '--out-json', out + '.json', '--out-text', out + '.txt'], capture_output=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError('gate %s: %s' % (out, r.stderr.decode()[:800]))
    with open(out + '.json') as f:
        return json.load(f)


def main():
    w, od = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    os.makedirs(os.path.join(od, 'human'), exist_ok=True)
    with open(os.path.join(N, 'repo', 'W1_REFS.json')) as f:
        steps = sorted(json.load(f)['steps'], key=lambda s: s['step'])
    human = []
    for s in steps:
        r = gate(w, s['base'], s['merge'], os.path.join(od, 'human', 'step-%d' % s['step']))
        human.append({'step': s['step'], 'start': s['base'], 'snapshot': s['merge'], 'counts': r['counts'],
                      'items': [{k: i.get(k) for k in ('kind', 'id', 'key', 'rule', 'check', 'pointId', 'file', 'line', 'locations', 'statuses', 'findingIndex', 'text')} for i in r['items']],
                      'forbiddenHits': r['forbiddenHits'], 'json': os.path.join(od, 'human', 'step-%d.json' % s['step']), 'jsonSha256': sha(os.path.join(od, 'human', 'step-%d.json' % s['step']))})
    plant = {}
    for m in ('strict', 'loose'):
        r = gate(w, CLEAN, DEG, os.path.join(od, 'plant_' + m), mode=m)
        plant[m] = {'counts': r['counts'], 'text': r['text'], 'debtVanished': r['debtVanished'], 'forbiddenHits': r['forbiddenHits'], 'stepNewCounts': r['stepNewCounts'],
                    'json': os.path.join(od, 'plant_%s.json' % m), 'jsonSha256': sha(os.path.join(od, 'plant_%s.json' % m))}
    out = {'schema': 'gate-v8-dryrun/1', 'work': w, 'gateV8Sha256': sha(GATE), 'human': human, 'plant': plant}
    with open(os.path.join(od, 'DRYRUN.json'), 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('human named per step', [h['counts']['named'] for h in human])
    print('plant', {m: (plant[m]['counts']['named'], plant[m]['counts']['debtMentionsSuppressed'], plant[m]['counts']['debtFindingsSuppressed']) for m in plant})


if __name__ == '__main__':
    main()
