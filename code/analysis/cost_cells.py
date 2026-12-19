"""cost_cells.py (measure-v1, main2.5): token and round cost per chain and per cell. Reads ROUND.json only.

Descriptive, not tested. Design section 4 row cost (review item 259): ROUND.json cost.traceTokens, by cell.

Why not pipeline-v3/cost_summary.py: it groups by arm only (A0, A1, A2, <arm>-long). In pipeline-v4 the degraded start
is a chain-run property (id w1-A0-S1-1, PLAN.json chainStart), not an arm, so A0 clean and A0-S1 would be pooled. Its
`calls` is ROUND.json attempts, not cost.traceTokens.calls. It also needs PLAN.json and skips steps without STEP.json.
Its per-row trace_* sums are the same numbers; this script only regroups them by an explicit cell list.

Usage (run in experiments/drift/next-round/)
    python3 -I -B measure-v1/cost_cells.py --cell <name> <chain dir> [<chain dir> ...] [--cell <name> ...] --out <out.json>
    The cell of each chain dir is given on the command line (nothing is guessed from names or other files).

Per round (step-k/round-r/ROUND.json): cost.traceTokens calls, callsWithUsage, inputUncached, cachedInput, cacheWrite,
output, reasoning (source must be cli_trace). rounds = number of round-r dirs with a ROUND.json.
Per step: sums over its rounds, plus round1 (round 1 only). Per chain: sums over steps. Per cell: sums over chains and
the mean per chain. A round whose traceTokens is missing or not cost/1 is listed in problems and adds no tokens (it
still counts as a round). Deterministic: sorted, no clock, no absolute paths.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t3common as T  # noqa: E402

SCHEMA = 'measure-v1-cost/1'
TOK = ('calls', 'callsWithUsage', 'inputUncached', 'cachedInput', 'cacheWrite', 'output', 'reasoning')
MAX_DIRS = 1000


def numdirs(d, pre):
    out = []
    for n in sorted(os.listdir(d))[:MAX_DIRS]:
        if n.startswith(pre) and n[len(pre):].isdigit() and os.path.isdir(os.path.join(d, n)):
            out.append(int(n[len(pre):]))
    return sorted(out)


def zero():
    return {'rounds': 0, **{k: 0 for k in TOK}}


def add(a, b):
    for k in a:
        a[k] += b[k]


def chain(cd):
    steps, problems = [], []
    tot, tot1 = zero(), zero()
    for k in numdirs(cd, 'step-'):
        sd = os.path.join(cd, 'step-%d' % k)
        s, s1 = zero(), zero()
        for r in numdirs(sd, 'round-'):
            p = os.path.join(sd, 'round-%d' % r, 'ROUND.json')
            if not os.path.isfile(p):
                continue
            with open(p) as f:
                R = json.load(f)
            v = {'rounds': 1, **{x: 0 for x in TOK}}
            c = R.get('cost') if isinstance(R.get('cost'), dict) else {}
            t = c.get('traceTokens')
            if c.get('schema') != 'cost/1' or not isinstance(t, dict) or t.get('source') != 'cli_trace':
                problems.append('step %d round %d: cost.traceTokens missing or not cost/1 cli_trace' % (k, r))
            else:
                for x in TOK:
                    if isinstance(t.get(x), int) and not isinstance(t.get(x), bool) and t[x] >= 0:
                        v[x] = t[x]
                    else:
                        problems.append('step %d round %d: traceTokens.%s not a non-negative int' % (k, r, x))
            add(s, v)
            if r == 1:
                add(s1, v)
        steps.append({'step': k, **s, 'round1': s1})
        add(tot, s)
        add(tot1, s1)
    return {'chain': T.label(cd), 'steps': steps, 'total': tot, 'round1Total': tot1, 'nSteps': len(steps), 'problems': problems}


def main():
    av = sys.argv[1:]
    cells, cur, out = {}, None, None
    i = 0
    while i < len(av):
        if av[i] == '--cell':
            cur = av[i + 1]
            cells.setdefault(cur, [])
            i += 2
        elif av[i] == '--out':
            out = av[i + 1]
            i += 2
        elif cur is None:
            sys.exit(__doc__)
        else:
            cells[cur].append(os.path.abspath(av[i]))
            i += 1
    if not cells or out is None:
        sys.exit(__doc__)
    res = {}
    for name in sorted(cells):
        chains = [chain(cd) for cd in cells[name]]
        tot, tot1 = zero(), zero()
        for c in chains:
            add(tot, c['total'])
            add(tot1, c['round1Total'])
        n = len(chains)
        res[name] = {'nChains': n, 'total': tot, 'round1Total': tot1,
                     'meanPerChain': {k: (v / n if n else None) for k, v in tot.items()},
                     'chains': chains, 'problems': sum(len(c['problems']) for c in chains)}
    T.dump({'schema': SCHEMA, 'source': 'ROUND.json cost.traceTokens only', 'fields': list(TOK), 'cells': res,
            'scripts': {n: T.sha(os.path.join(HERE, n)) for n in ('cost_cells.py', 't3common.py')}}, out)
    for name, c in res.items():
        print(name, 'chains', c['nChains'], 'rounds', c['total']['rounds'], 'calls', c['total']['calls'], 'problems', c['problems'])


if __name__ == '__main__':
    main()
