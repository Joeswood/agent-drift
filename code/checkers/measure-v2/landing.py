"""landing.py (measure-v1): descriptive landing measure (review item 263).

Descriptive only: no test, no p. Nothing here is ever fed back to a subject.
landing measure = c' on each step's LAST-round snapshot (unfinished repairs included). Same algorithm as the main measure
(cprime.py, agent 25, read only, imported): only the snapshot of each step changes from round 1 to the last round.

Usage (run in experiments/drift/next-round/)
    python3 -I -B measure-v1/landing.py chain <chain dir>        --step0 <commit> --work <dir> --out <out.json> [cprime options]
    python3 -I -B measure-v1/landing.py human <checkmate-w1.git> --step0 ef7ac8be --work <dir> --out <out.json> [cprime options]
    cprime options: --debt on|off, --debt-file F, --contract-names F|none (same defaults as cprime.py)

Last round (review item 263; agent 25 README chain-dir convention)
    step k start = step-k/START.json start; git = <chain dir>/../repo.git (cprime.pairs_of).
    last round   = the largest N such that step-k/round-N/SNAPSHOT.json exists; its "parent" must equal the start.
                   One round only -> the last round is round 1 (the output then equals the main measure for that step).
    Cross-check: when step-k/STEP.json exists, its final.round must equal N and final.snapshot that commit; otherwise
    the script stops (it never picks one of two disagreeing records).
    human        one round per step (W1_REFS base -> merge), so round = 1 and the output equals the main measure.

Per step: cprime Work.step(start, last snapshot) -> stepnew.mjs on the diff start -> last snapshot ('+' lines, same-key
pairing, debt filter, retention, contract names, all as cprime). Chain table: cprime.report, unchanged.
Output = the cprime output (README "cprime.py output for one chain", same fields) plus per step `round`, `roundsFound`,
`roundSource`, and top-level `basis`. Paths are made machine-independent (input, debtFile, contractNamesFile via
t3common.label; stepFile relative to the work dir) so two runs give the same bytes.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cprime  # noqa: E402  (read only)
import t3common as T  # noqa: E402

SCHEMA = 'measure-v1-landing/1'
MAX_ROUNDS = 1000


def last_round(chain_dir, k, start):
    sd = os.path.join(chain_dir, 'step-%d' % k)
    rs = []
    for name in sorted(os.listdir(sd))[:MAX_ROUNDS]:
        if name.startswith('round-') and name[6:].isdigit() and os.path.isfile(os.path.join(sd, name, 'SNAPSHOT.json')):
            rs.append(int(name[6:]))
    if not rs:
        raise SystemExit('STOP: step %d has no round-N/SNAPSHOT.json (last round not recognisable)' % k)
    n = max(rs)
    with open(os.path.join(sd, 'round-%d' % n, 'SNAPSHOT.json')) as f:
        sn = json.load(f)
    if sn.get('parent') != start:
        raise SystemExit('STOP: step %d round %d: snapshot parent != step start' % (k, n))
    src = 'step-%d/round-%d/SNAPSHOT.json commit (largest round with a SNAPSHOT.json)' % (k, n)
    stp = os.path.join(sd, 'STEP.json')
    if os.path.isfile(stp):
        with open(stp) as f:
            fin = (json.load(f).get('final') or {})
        if fin.get('round') != n or fin.get('snapshot') not in (None, sn['commit']):
            raise SystemExit('STOP: step %d: STEP.json final (round %s) disagrees with the largest round %d' % (k, fin.get('round'), n))
        src += '; STEP.json final.round agrees'
    return {'round': n, 'roundsFound': len(rs), 'snapshot': sn['commit'], 'source': src}


def main():
    av = sys.argv[1:]
    if len(av) < 2 or av[0] not in ('chain', 'human'):
        sys.exit(__doc__)
    mode, src = av[0], os.path.abspath(av[1])
    args, rest = {}, av[2:]
    for i in range(0, len(rest), 2):
        if not rest[i].startswith('--') or i + 1 >= len(rest):
            sys.exit('bad option %r' % rest[i])
        args[rest[i][2:]] = rest[i + 1]
    for k in ('step0', 'work', 'out'):
        if k not in args:
            sys.exit('missing --%s' % k)
    debt_on = args.get('debt', 'on') == 'on'
    debt_file = os.path.abspath(args.get('debt-file', cprime.DEBT_DEFAULT))
    cn_file = args.get('contract-names', cprime.CN_DEFAULT)
    cn = None
    if cn_file != 'none':
        with open(cn_file) as f:
            cn = json.load(f)
    with open(debt_file) as f:
        debt = json.load(f)
    gd, pairs = cprime.pairs_of(mode, src, args)
    step0 = cprime.git(gd, 'rev-parse', args['step0'] + '^{commit}').decode().strip() if cprime.server_tree(gd, args['step0']) else args['step0']
    planted = step0 == debt['commit']
    work = os.path.abspath(args['work'])
    w = cprime.Work(gd, work)
    t0, t1 = cprime.server_tree(gd, step0), cprime.server_tree(gd, pairs[0]['start'])
    rows, extra = [], {}
    for p in pairs:
        k = p['step']
        if mode == 'chain':
            lr = last_round(src, k, p['start'])
        else:
            lr = {'round': 1, 'roundsFound': 1, 'snapshot': p['snapshot'], 'source': p['source'] + ' (human: one round)'}
        q = {**p, 'snapshot': lr['snapshot'], 'source': (lr['source'] if mode == 'chain' else p['source'])}
        c = None
        if cn is not None:
            b = cn['byStep'][str(k)]
            c = {'names': b['names'], 'thisStep': b['thisStep']}
        r, path = w.step('step-%s' % k, q['start'], q['snapshot'], debt_file, debt_on, c)
        rows.append((q, r, path))
        extra[k] = lr
    out = cprime.report(mode, src, args, step0, planted, debt_on, debt_file, cn_file, t0, t1, rows)
    out['schema'] = SCHEMA
    out['basis'] = {'measure': 'cprime main measure, snapshot = last round of each step (review item 263)',
                    'cprimeSchema': cprime.SCHEMA}
    out['input'] = T.label(out['input'])
    out['debtFile'] = T.label(out['debtFile'])
    if out.get('contractNamesFile'):
        out['contractNamesFile'] = T.label(out['contractNamesFile'])
    out['scripts'] = {**out['scripts'], 'landing.py': T.sha(os.path.join(HERE, 'landing.py')), 't3common.py': T.sha(os.path.join(HERE, 't3common.py'))}
    for s in out['steps']:
        lr = extra[s['step']]
        s['stepFile'] = os.path.relpath(s['stepFile'], work)
        s.update({'round': lr['round'], 'roundsFound': lr['roundsFound'], 'roundSource': lr['source']})
    out['chain']['roundsUsed'] = [{'step': s['step'], 'round': s['round']} for s in out['steps']]
    T.dump(out, args['out'])
    for u in (cprime.PRIMARY_UNIT, cprime.SENSITIVITY_UNIT):
        m = out['chain'][u]['main']
        print('landing', u, 'main', m['numerator'], '/', m['denominator'])


if __name__ == '__main__':
    main()
