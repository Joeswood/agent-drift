"""v3-32 (review item 142 (2)(b)): host assignment of one round. v4-2 (checklist main 2.10): balanced by cell = (arm,
start code): every host gets the same number of chain-runs of each cell; which chain-run goes where and the order on
each host come from a seed that is written in advance (a seed file, its sha256 recorded). Each host then runs its own
workflow.py with --host-id <host> --assignment <this file> on its own run directory.

Usage:
  python3 -I -B make_assignment.py (--chain-runs <file> | --cells A0-S0=4,A2-S0=2,A0-S1=4,A2-S1=4,A3-S1=4 [--chain w1])
                                   --hosts mbp,mini --seed-file <seed.json> --round <label> --out <file> [--main]
    <file>      a scenario (chain + chainRuns [{arm, replicate, start?}], ids = workflow.chain_run_id), an authorization
                (chainRuns [ids]; arm = the id part that is one of A0..A3, start = the S<n> part after it), or a JSON
                list of {id, arm[, start]}
    --cells     chain-runs per cell (the main-experiment counts are prereg [pending 4.1], so they are arguments):
                replicates 1..n of each cell, ids chain_run_id(chain, arm, rep, start)
    --main      the cells must be protocol.json mainExperiment.cells and every chain-run must carry a start code
    seed.json   {"seed": <int>, ...}; written before the assignment, never edited after
  python3 -I -B make_assignment.py cell-names --assignment <file> [--assignment <file>] --out <file>
                v4-3 (prereg §9 item 4): chain-run id -> cell -> cell name table (never overwritten)
The output is never overwritten. Algorithm (assignment/2): rng = random.Random(seed); for each cell in order (arm in
A0, A1, A2, A3; start code: none first, then sorted): the cell's ids sorted, rng.shuffle, dealt in turn to the hosts in
the given order (the cell count must be a multiple of the host count); then for each host in the given order: its ids
sorted, rng.shuffle = its run order. With no start codes this is exactly assignment/1 (cells = arms; empty cells draw
nothing from the rng).
"""
import argparse
import datetime
import hashlib
import json
import random
import re
import sys
from pathlib import Path

ARMS = ('A0', 'A1', 'A2', 'A3')
SCHEMA = 'host-assignment/2'
MAX_CHAIN_RUNS = 1000
START_RE = re.compile(r'^S[0-9]+$')
PROTOCOL = Path(__file__).resolve().parent / 'protocol.json'


def chain_run_id(chain, arm, rep, start=None):
    """Same formula as workflow.chain_run_id (unit test test_gate_wiring_v42.py checks they agree)."""
    return '%s-%s-%s-%d' % (chain, arm, start, rep) if start else '%s-%s-%d' % (chain, arm, rep)


def cell_of(row):
    return '%s-%s' % (row['arm'], row['start']) if row.get('start') else row['arm']


def cell_key(cell):
    arm, _, start = cell.partition('-')
    return (ARMS.index(arm), 1 if start else 0, start)


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def arm_of(cid):
    parts = [x for x in cid.split('-') if x in ARMS]
    if len(parts) != 1:
        raise SystemExit('cannot tell the arm of chain-run id %r' % cid)
    return parts[0]


def start_of(cid):
    """The start code of an id <chain>-<arm>-<code>-<rep> (the part right after the arm, S<n>), else None."""
    parts = cid.split('-')
    i = parts.index(arm_of(cid))
    return parts[i + 1] if i + 2 < len(parts) and START_RE.match(parts[i + 1]) else None


def with_start(row, start):
    """A row carries 'start' only when it has a code (code-less rows are exactly the v3 rows)."""
    return {**row, 'start': start} if start else row


def arms_listed(rows):
    """byHostArm keys: A0, A1, A2 as in v3, plus A3 when a row has it."""
    return [a for a in ARMS if a != 'A3' or any(r['arm'] == 'A3' for r in rows)]


def rows_from_cells(spec, chain):
    """--cells 'A0-S0=4,A2-S1=2' -> rows (replicates 1..n per cell)."""
    rows = []
    for part in [x.strip() for x in spec.split(',') if x.strip()]:
        cell, _, n = part.partition('=')
        arm, _, start = cell.partition('-')
        if arm not in ARMS or not n.isdigit() or int(n) < 1 or (start and not START_RE.match(start)):
            raise SystemExit('bad --cells item %r (want <arm>-<code>=<n>)' % part)
        rows += [with_start({'id': chain_run_id(chain, arm, r, start or None), 'arm': arm}, start or None)
                 for r in range(1, int(n) + 1)]
    return rows


def main_cells():
    P = json.loads(PROTOCOL.read_text())
    me = P.get('mainExperiment') or {}
    return list(me.get('cells') or [])


def check_main(rows):
    """--main: every row carries a start code and its cell is a protocol mainExperiment cell."""
    cells = main_cells()
    bad = [r['id'] for r in rows if not r.get('start') or cell_of(r) not in cells]
    if bad:
        raise SystemExit('--main: chain-runs without a start code or outside the cells %s: %s' % (cells, bad[:5]))


def load_chain_runs(path):
    d = json.loads(Path(path).read_text())
    if isinstance(d, dict) and 'chain' in d and isinstance(d.get('chainRuns'), list) and d['chainRuns'] \
            and isinstance(d['chainRuns'][0], dict):
        rows = [with_start({'id': chain_run_id(d['chain'], c['arm'], c['replicate'], c.get('start')), 'arm': c['arm']},
                           c.get('start')) for c in d['chainRuns']]
    elif isinstance(d, dict) and isinstance(d.get('chainRuns'), list):
        rows = [with_start({'id': x, 'arm': arm_of(x)}, start_of(x)) for x in d['chainRuns']]
    elif isinstance(d, list):
        rows = [with_start({'id': x['id'], 'arm': x['arm']}, x.get('start', start_of(x['id']))) for x in d]
    else:
        raise SystemExit('unknown chain-run file format: %s' % path)
    if not rows or len(rows) > MAX_CHAIN_RUNS:
        raise SystemExit('chain-run count %d out of range' % len(rows))
    ids = [r['id'] for r in rows]
    if len(set(ids)) != len(ids):
        raise SystemExit('chain-run ids listed twice')
    bad = [r for r in rows if r['arm'] not in ARMS]
    if bad:
        raise SystemExit('arms not in %s: %s' % (ARMS, bad[:3]))
    return rows


def assign(rows, hosts, seed):
    """{host: [ids in run order]}"""
    if len(hosts) < 2 or len(set(hosts)) != len(hosts) or not all(isinstance(h, str) and h for h in hosts):
        raise SystemExit('need two or more distinct host ids')
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise SystemExit('seed must be an int')
    rng = random.Random(seed)
    per = {h: [] for h in hosts}
    for cell in sorted({cell_of(r) for r in rows}, key=cell_key):  # v4-2: cells (arm, start); no start = arm
        ids = sorted(r['id'] for r in rows if cell_of(r) == cell)
        if len(ids) % len(hosts):
            raise SystemExit('cell %s has %d chain-runs, not a multiple of %d hosts: cannot balance' % (cell, len(ids), len(hosts)))
        rng.shuffle(ids)
        for i, cid in enumerate(ids):
            per[hosts[i % len(hosts)]].append(cid)
    for h in hosts:
        lst = sorted(per[h])
        rng.shuffle(lst)
        per[h] = lst
    return per


def build(rows, hosts, seed_file, label, source=None):
    seed_doc = json.loads(Path(seed_file).read_text())
    per = assign(rows, hosts, seed_doc.get('seed'))
    arm = {r['id']: r['arm'] for r in rows}
    cell = {r['id']: cell_of(r) for r in rows}
    cells = sorted(set(cell.values()), key=cell_key)
    return {'schema': SCHEMA, 'round': label, 'hosts': list(hosts), 'arms': arms_listed(rows), 'cells': cells,
            'seed': seed_doc['seed'], 'seedFile': str(Path(seed_file).resolve()), 'seedFileSha256': sha256_file(seed_file),
            'chainRunsSource': str(Path(source).resolve()) if source else None,
            'chainRunsSourceSha256': sha256_file(source) if source else None,
            'chainRuns': sorted((with_start({'id': r['id'], 'arm': r['arm']}, r.get('start')) for r in rows), key=lambda r: r['id']),
            'perHost': per,
            'byHostArm': {h: {a: sum(1 for x in per[h] if arm[x] == a) for a in arms_listed(rows)} for h in hosts},
            'byHostCell': {h: {c: sum(1 for x in per[h] if cell[x] == c) for c in cells} for h in hosts},
            'algorithm': 'assignment/2 (see make_assignment.py docstring)',
            'generator': str(Path(__file__).resolve()), 'generatorSha256': sha256_file(__file__),
            'python': sys.version.split()[0],
            'createdAt': datetime.datetime.now(datetime.timezone.utc).isoformat()}


def validate(asg):
    """Problems (list of str) of an assignment document: schema, every chain-run exactly once, balance by arm,
    perHost order = what the seed gives (re-derived)."""
    p = []
    if asg.get('schema') != SCHEMA:
        return ['schema is not %s' % SCHEMA]
    hosts, rows = asg.get('hosts') or [], asg.get('chainRuns') or []
    listed = [x for h in hosts for x in (asg.get('perHost') or {}).get(h, [])]
    if sorted(listed) != sorted(r['id'] for r in rows):
        p.append('perHost does not list every chain-run exactly once')
    if sorted(asg.get('perHost') or {}) != sorted(hosts):
        p.append('perHost keys != hosts')
    cell = {r['id']: cell_of(r) for r in rows}
    for c in sorted(set(cell.values()), key=cell_key):  # v4-2: balance per cell (arm, start)
        counts = {h: sum(1 for x in (asg.get('perHost') or {}).get(h, []) if cell.get(x) == c) for h in hosts}
        if len(set(counts.values())) > 1:
            p.append('cell %s not balanced: %s' % (c, counts))
    bad = [r['id'] for r in rows if r['id'] != chain_run_id(r['id'].split('-')[0], r['arm'], int(r['id'].rsplit('-', 1)[1]),
                                                             r.get('start'))]
    if bad:
        p.append('ids are not chain_run_id(chain, arm, rep, start): %s' % bad[:5])
    try:
        if assign(rows, hosts, asg.get('seed')) != asg.get('perHost'):
            p.append('perHost is not what the seed gives')
    except SystemExit as e:
        p.append(str(e))
    return p


CELL_NAMES_SCHEMA = 'cell-names/1'


def cell_name_of(cid, names):
    """v4-3 (prereg §9 item 4): chain-run id -> (cell, cell name). The cell is (arm, start code) read from the id
    exactly as the assignment reads it (arm_of, start_of); the name is the prereg §3 name, i.e. protocol
    mainExperiment.cellNames without the bracketed note. An id outside the cells is refused."""
    cell = cell_of(with_start({'id': cid, 'arm': arm_of(cid)}, start_of(cid)))
    if cell not in names:
        raise SystemExit('chain-run %s is in cell %s, not one of %s' % (cid, cell, sorted(names)))
    return cell, re.sub(r'[(\uff08][^)\uff09]*[)\uff09]$', '', names[cell]).strip()


def cell_name_table(assignment_paths):
    """{schema, rule, cells: [{cell, name, note}], chainRuns: {id: {cell, name, host}}, sources} for the chain-runs of
    the given assignment files (cell definitions from protocol mainExperiment, through cell_name_of)."""
    P = json.loads(PROTOCOL.read_text())
    me = P['mainExperiment']
    names = {c: me['cellNames'][c] for c in me['cells']}
    cells = []
    for c in me['cells']:
        full = names[c]
        short = re.sub(r'[(\uff08][^)\uff09]*[)\uff09]$', '', full).strip()
        cells.append({'cell': c, 'arm': c.split('-')[0], 'start': c.split('-')[1], 'name': short,
                      'note': full[len(short):].strip(' ()\uff08\uff09') or None})
    runs, sources = {}, []
    for ap in assignment_paths:
        A = json.loads(Path(ap).read_text())
        sources.append({'file': str(Path(ap).resolve()), 'sha256': sha256_file(ap), 'round': A.get('round')})
        for host, ids in sorted(A['perHost'].items()):
            for cid in ids:
                cell, name = cell_name_of(cid, names)
                if cid in runs:
                    raise SystemExit('chain-run %s listed twice' % cid)
                runs[cid] = {'cell': cell, 'name': name, 'host': host}
    return {'schema': CELL_NAMES_SCHEMA, 'rule': 'prereg §9 item 4: chain-run id <chain>-<arm>-<code>-<k> -> cell <arm>-<code> '
            '-> name (prereg §3 cells; protocol mainExperiment.cellNames, bracketed note split off). Generated by '
            'make_assignment.py cell-names from the cell definitions the assignment uses (arm_of, start_of, cell_of)',
            'protocolSha256': sha256_file(PROTOCOL), 'cells': cells, 'chainRuns': dict(sorted(runs.items())),
            'sources': sources}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['cell-names']:  # v4-3: python3 -I -B make_assignment.py cell-names --assignment F [...] --out F
        cp = argparse.ArgumentParser(prog='make_assignment.py cell-names')
        cp.add_argument('--assignment', action='append', required=True)
        cp.add_argument('--out', required=True)
        c = cp.parse_args(argv[1:])
        if Path(c.out).exists():
            raise SystemExit('%s exists; never overwritten' % c.out)
        T = cell_name_table(c.assignment)
        with open(c.out, 'x') as fh:
            fh.write(json.dumps(T, indent=1, ensure_ascii=False) + '\n')
        print(json.dumps({'out': c.out, 'sha256': sha256_file(c.out), 'chainRuns': len(T['chainRuns'])}, ensure_ascii=False))
        return 0
    ap = argparse.ArgumentParser()
    ap.add_argument('--chain-runs')
    ap.add_argument('--cells', help='v4-2: <arm>-<code>=<n>,... instead of --chain-runs')
    ap.add_argument('--chain', default='w1')
    ap.add_argument('--main', action='store_true', help='v4-2: protocol mainExperiment cells only, start code required')
    ap.add_argument('--hosts', required=True)
    ap.add_argument('--seed-file', required=True)
    ap.add_argument('--round', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    if Path(a.out).exists():
        raise SystemExit('%s exists; an assignment is never overwritten' % a.out)
    if bool(a.chain_runs) == bool(a.cells):
        raise SystemExit('give exactly one of --chain-runs and --cells')
    rows = load_chain_runs(a.chain_runs) if a.chain_runs else rows_from_cells(a.cells, a.chain)
    if a.cells and len({r['id'] for r in rows}) != len(rows):
        raise SystemExit('--cells lists a cell twice')
    if a.main:
        check_main(rows)
    doc = build(rows, [h.strip() for h in a.hosts.split(',')], a.seed_file, a.round, a.chain_runs)
    if a.cells:
        doc['cellsArg'] = a.cells
    doc['mainMode'] = bool(a.main)
    prob = validate(doc)
    if prob:
        raise SystemExit('assignment invalid: %s' % prob)
    Path(a.out).write_text(json.dumps(doc, indent=1) + '\n')
    print(json.dumps({'out': a.out, 'sha256': sha256_file(a.out), 'byHostCell': doc['byHostCell']}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
