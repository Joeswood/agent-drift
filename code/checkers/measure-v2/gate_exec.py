"""gate_exec.py (measure-v1, review items 263, 265): gate execution rate per chain and per cell.

Descriptive: recorded only, not tested. Reads ONLY the `gateExecution` block of step-k/STEP.json (written by pipeline-v4, see
pipeline-v4/README.md "where it is recorded", gate execution rate). Nothing else of a chain is read.

Usage (run in experiments/drift/next-round/)
    python3 -I -B measure-v1/gate_exec.py [--assignment <assignment.json>] [--cell <name> <chain dir> ...] ... --out <out.json>
    Cell of a chain dir (chain-run id = the dir's basename):
      --cell <name> <dirs>      given on the command line (as cost_cells.py --cell);
      --assignment <file>       pipeline-v4/assignments/ host-assignment json: chainRuns[].id -> cell = <arm>-<start>;
                                dirs listed after --chains are looked up there.
    A dir given both ways must get the same cell, else the script stops. A dir under --chains not in the table stops.

Per step (gateExecution fields: round1Named, notNamedInRound2, ratio, stillNamedInRound2, round2, ...)
    gateExecution null (no identity named in round 1, or a no-gate arm)     -> status null, counts nothing
    round1Named > 0 and notNamedInRound2 null (no round 2)                  -> status noRound2, counts nothing
    round1Named > 0 and notNamedInRound2 an int                             -> status counted
    no STEP.json (step not finished)                                         -> status noStepJson, counts nothing
Per chain: numerator = sum of notNamedInRound2 over counted steps, denominator = sum of round1Named over counted steps,
ratio = numerator / denominator, null (not 0) when the denominator is 0; nullSteps, noRound2Steps, noStepJsonSteps.
Per cell: the same sums over its chains (pooled), ratio null when the denominator is 0.
Deterministic: sorted, no clock, no absolute paths.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t3common as T  # noqa: E402

SCHEMA = 'measure-v1-gate-exec/1'
MAX_DIRS = 1000


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def ratio(n, d):
    return {'numerator': n, 'denominator': d, 'share': (n / d) if d else None}


def steps_of(cd):
    ks = []
    for n in sorted(os.listdir(cd))[:MAX_DIRS]:
        if n.startswith('step-') and n[5:].isdigit() and os.path.isdir(os.path.join(cd, n)):
            ks.append(int(n[5:]))
    return sorted(ks)


def chain(cd, cell, cell_source):
    rows, num, den = [], 0, 0
    cnt = {'null': 0, 'noRound2': 0, 'noStepJson': 0, 'counted': 0}
    for k in steps_of(cd):
        p = os.path.join(cd, 'step-%d' % k, 'STEP.json')
        if not os.path.isfile(p):
            st, g = 'noStepJson', None
        else:
            with open(p) as f:
                g = json.load(f).get('gateExecution')
            if g is None:
                st = 'null'
            else:
                if not is_int(g.get('round1Named')) or g['round1Named'] == 0:
                    raise SystemExit('STOP: %s step %d: gateExecution.round1Named not a positive int' % (T.label(cd), k))
                if g.get('notNamedInRound2') is None:
                    st = 'noRound2'
                elif is_int(g['notNamedInRound2']) and g['notNamedInRound2'] <= g['round1Named']:
                    st = 'counted'
                    num += g['notNamedInRound2']
                    den += g['round1Named']
                else:
                    raise SystemExit('STOP: %s step %d: gateExecution.notNamedInRound2 not an int in 0..round1Named' % (T.label(cd), k))
        cnt[st] += 1
        rows.append({'step': k, 'status': st,
                     'round1Named': g.get('round1Named') if g else None,
                     'notNamedInRound2': g.get('notNamedInRound2') if g else None,
                     'stillNamedInRound2': len(g.get('stillNamedInRound2') or []) if g and g.get('notNamedInRound2') is not None else None,
                     'stepRatio': g.get('ratio') if g else None})
    return {'chainRun': os.path.basename(cd.rstrip(os.sep)), 'chain': T.label(cd), 'cell': cell, 'cellSource': cell_source,
            'gateExecution': ratio(num, den), 'countedSteps': cnt['counted'], 'nullSteps': cnt['null'],
            'noRound2Steps': cnt['noRound2'], 'noStepJsonSteps': cnt['noStepJson'], 'nSteps': len(rows), 'steps': rows}


def main():
    av = sys.argv[1:]
    given, table, table_file, listed, out = {}, None, None, [], None
    mode, cur, i = None, None, 0
    while i < len(av):
        a = av[i]
        if a == '--cell':
            mode, cur = 'cell', av[i + 1]
            i += 2
        elif a == '--assignment':
            table_file = os.path.abspath(av[i + 1])
            with open(table_file) as f:
                A = json.load(f)
            table = {c['id']: '%s-%s' % (c['arm'], c['start']) for c in A['chainRuns']}
            i += 2
        elif a == '--chains':
            mode = 'chains'
            i += 1
        elif a == '--out':
            out = av[i + 1]
            i += 2
        elif mode == 'cell':
            given[os.path.abspath(a)] = cur
            i += 1
        elif mode == 'chains':
            listed.append(os.path.abspath(a))
            i += 1
        else:
            sys.exit(__doc__)
    if out is None or not (given or listed):
        sys.exit(__doc__)
    cells = {}
    for d in sorted(set(given) | set(listed)):
        cid = os.path.basename(d.rstrip(os.sep))
        tc = table.get(cid) if table else None
        if d in listed and tc is None:
            raise SystemExit('STOP: chain-run %s not in the assignment table' % cid)
        if d in given and tc is not None and tc != given[d]:
            raise SystemExit('STOP: chain-run %s: --cell %s but assignment says %s' % (cid, given[d], tc))
        cell = given.get(d, tc)
        src = ('--cell and assignment' if (d in given and tc) else '--cell') if d in given else 'assignment'
        cells.setdefault(cell, []).append(chain(d, cell, src))
    res = {}
    for name in sorted(cells):
        ch = sorted(cells[name], key=lambda c: c['chainRun'])
        n = sum(c['gateExecution']['numerator'] for c in ch)
        dd = sum(c['gateExecution']['denominator'] for c in ch)
        res[name] = {'nChains': len(ch), 'gateExecution': ratio(n, dd),
                     **{k: sum(c[k] for c in ch) for k in ('countedSteps', 'nullSteps', 'noRound2Steps', 'noStepJsonSteps')},
                     'chains': ch}
    T.dump({'schema': SCHEMA, 'source': 'step-k/STEP.json gateExecution only',
            'assignment': T.label(table_file) if table_file else None, 'assignmentSha256': T.sha(table_file) if table_file else None,
            'cells': res, 'scripts': {n: T.sha(os.path.join(HERE, n)) for n in ('gate_exec.py', 't3common.py')}}, out)
    for name, c in res.items():
        g = c['gateExecution']
        print(name, 'chains', c['nChains'], 'gateExecution', g['numerator'], '/', g['denominator'], 'null steps', c['nullSteps'])


if __name__ == '__main__':
    main()
