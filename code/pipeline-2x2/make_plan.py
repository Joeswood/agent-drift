"""Plan for one repo: plan.rounds rounds, each the four cells once in a random order; run ids from runIds; the order seed
and the permutation-test seed come from the config, or from the OS when the config leaves them null (write them into
RUN_LOG before the run). --fake: one run per cell, run ids <prefix>dry-<cell>, for the dry run.
usage: python3 -I -B make_plan.py <config.json> <out plan.json> [--fake]"""
import json
import random
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
import gcfg  # noqa: E402
from common import utcnow, write_json  # noqa: E402


def make(cfg, fake=False):
    P = cfg['plan']
    cells = gcfg.cell_names(cfg)
    order_seed = P.get('orderSeed') or secrets.randbelow(2 ** 31 - 1) + 1
    perm_seed = P.get('permSeed') or secrets.randbelow(2 ** 31 - 1) + 1
    rng = random.Random(int(order_seed))
    rows, pos = [], 0
    R = cfg['runIds']
    if fake:
        for c in cells:
            pos += 1
            rows.append({'pos': pos, 'round': 1, 'runId': '%sdry-%s' % (R['prefix'], c), 'cell': c,
                         'rule': cfg['cells'][c]['rule'], 'follow': cfg['cells'][c]['follow']})
    else:
        for rnd in range(1, int(P['rounds']) + 1):
            order = list(cells)
            rng.shuffle(order)
            for c in order:
                rid = '%s%0*d' % (R['prefix'], int(R.get('width', 3)), int(R['start']) + pos)
                pos += 1
                rows.append({'pos': pos, 'round': rnd, 'runId': rid, 'cell': c,
                             'rule': cfg['cells'][c]['rule'], 'follow': cfg['cells'][c]['follow']})
        if R.get('end') is not None and int(R['start']) + pos - 1 > int(R['end']):
            raise SystemExit('run ids %d..%d overflow runIds.end %s' % (R['start'], int(R['start']) + pos - 1, R['end']))
    return {'schema': 'generic-2x2-plan/1', 'repo': cfg['repo'], 'config': cfg['_path'], 'fake': fake, 'madeAt': utcnow(),
            'orderSeed': int(order_seed), 'permSeed': int(perm_seed), 'perms': int(P['perms']), 'runs': len(rows),
            'cells': {c: {k: cfg['cells'][c][k] for k in ('rule', 'follow', 'label')} for c in cells},
            'seedsFrom': 'config' if P.get('orderSeed') and P.get('permSeed') else 'os', 'rows': rows}


def main():
    cfg = gcfg.load_checked(sys.argv[1], strict=False)
    out = Path(sys.argv[2])
    plan = make(cfg, '--fake' in sys.argv[3:])
    write_json(out, plan, exclusive=True)
    print(out, plan['runs'], 'orderSeed', plan['orderSeed'], 'permSeed', plan['permSeed'], [r['cell'] for r in plan['rows'][:8]])


if __name__ == '__main__':
    main()
