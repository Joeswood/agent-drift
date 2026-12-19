"""d4_crosscheck_registry.py: compare descriptive4 per-function net growth with the checker's own block registry.

Usage: python3 -I -B d4_crosscheck_registry.py <chain-run dir> <descriptive4 out.json> <out.json>
For every step k, reads <chain-run dir>/step-k/round-1/checker/block-registry.json steps[-1].table.functions
(netGrowth, tokenLines) and compares it with descriptive4 steps[k].netGrowthPerFunction (non-zero entries).
Also compares (b)'s recognized repositories with step.json repositories.classes (done inside descriptive4 already).
Descriptive check only; no test.
"""
import json
import os
import sys


def main():
    run, d4p, outp = sys.argv[1:4]
    with open(d4p) as f:
        d4 = json.load(f)
    rows = []
    for s in d4['steps'][:50]:
        k = s['step']
        p = os.path.join(run, 'step-%d' % k, 'round-1', 'checker', 'block-registry.json')
        if not os.path.exists(p):
            rows.append({'step': k, 'registry': None})
            continue
        with open(p) as f:
            reg = json.load(f)
        tab = reg['steps'][-1].get('table') or {}
        theirs = {r['id']: r['netGrowth'] for r in tab.get('functions', []) if r['netGrowth'] != 0}
        mine = s['netGrowthPerFunction']
        diff = sorted(set(theirs) ^ set(mine)) + sorted(i for i in set(theirs) & set(mine) if theirs[i] != mine[i])
        rows.append({'step': k, 'registryStep': reg['steps'][-1]['step'], 'functionsCompared': len(tab.get('functions', [])),
                     'nonZeroRegistry': len(theirs), 'nonZeroMine': len(mine), 'agree': not diff, 'differences': diff[:50]})
    out = {'allAgree': all(r.get('agree') for r in rows), 'steps': rows}
    with open(outp, 'w') as f:
        json.dump(out, f, indent=1)
        f.write('\n')
    print(out['allAgree'], [r['step'] for r in rows if not r.get('agree')])


if __name__ == '__main__':
    main()
