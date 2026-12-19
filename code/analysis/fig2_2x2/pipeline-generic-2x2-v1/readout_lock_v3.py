"""Readout for a locked round, on top of readout.analyze (readout.py and readout_lock_v2.py unchanged). A cell with
denominator 0 gets one line "<cell> cell: denominator 0, no test" and no test table and no reading line. Adds per cell: run time
(RUN.json startedAt to RESULT.json endedAt) and infrastructure voids (void-and-rerun events from the dispatcher events).
usage: python3 -I -B readout_lock_v3.py <config.json> <plan.json> <facts dir> <out dir> [--events <dispatch events.jsonl> ...]"""
import argparse
import datetime
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'lib'))
sys.path.insert(0, str(HERE))
import gcfg  # noqa: E402
import readout  # noqa: E402
from common import write_json  # noqa: E402

HI, LO, MIN_N = 0.9, 0.1, 10
VOID_EVENTS = ('pool_void_requeued', 'infra_void_requeued')


def f3(x):
    return '—' if x is None else '%.3f' % x


def f1(x):
    return '—' if x is None else '%.1f' % x


def diff(a, b):
    return None if a is None or b is None else a - b


def ts(s):
    return datetime.datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)


def minutes(facts, rid):
    try:
        a = json.loads((facts / rid / 'RUN.json').read_text(encoding='utf-8'))['startedAt']
        b = json.loads((facts / rid / 'RESULT.json').read_text(encoding='utf-8'))['endedAt']
        return (ts(b) - ts(a)).total_seconds() / 60
    except (OSError, ValueError, KeyError, TypeError):
        return None


def voids(files, cell_of):
    out = {}
    for f in files:
        for ln in Path(f).read_text(encoding='utf-8').splitlines():
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if e.get('event') in VOID_EVENTS and e.get('rid') in cell_of:
                out.setdefault(cell_of[e['rid']], []).append({'rid': e['rid'], 'kind': e['event'], 'why': e.get('why'), 'at': e.get('at')})
    return out


def reading_rows(m, n, T):
    rows = []
    r, f = T['rule'], T['follow']
    small = [c for c in m if n[c] < MIN_N]
    rev = [k for k, t in (('rule', r), ('existing code', f)) if t['passAt005'] and (t['statistic'] or 0) < 0]
    if small:
        rows.append('Guardrail item 3: %s has a denominator below %d; the test is still computed and reported, the conclusion is descriptive only, with no pass or no-pass verdict' % (', '.join(small), MIN_N))
    if rev:
        rows.append('Direction reversed: the %s term passed, but in the direction opposite to the rule; the direction is reported as it is and the reading table is not applied' % ', '.join(rev))
    elif f['passAt005'] and not r['passAt005']:
        rows.append('Reading table row 1: the existing-code term passed, the rule term did not')
    elif r['passAt005'] and not f['passAt005']:
        rows.append('Reading table row 2: the rule term passed, the existing-code term did not')
    elif r['passAt005'] and f['passAt005']:
        rows.append('Reading table row 3: both terms passed; the two differences are reported side by side, with no ranking')
    vals = [v for v in m.values() if v is not None]
    extra = []
    if len(vals) == 4:
        if all(v >= HI for v in vals):
            extra.append('all four cells ≥ %.1f: close to 1 (ceiling)' % HI)
        if all(v <= LO for v in vals):
            extra.append('all four cells ≤ %.1f: close to 0' % LO)
        if m['WF'] >= HI and all(m[c] <= LO for c in ('WX', 'NF', 'NX')):
            extra.append('only WF is high, the other three cells are low: interaction, descriptive only')
        if m['NX'] <= LO and all(m[c] >= HI for c in ('WF', 'WX', 'NF')):
            extra.append('only NX is low, the other three cells are high: interaction, descriptive only')
    if not r['passAt005'] and not f['passAt005'] and not rev:
        rows.append(('Neither term passed; by the later rows: ' + '; '.join(extra)) if extra else 'Neither term passed and none of the later rows applies: this round cannot tell them apart')
    elif extra:
        rows.append('Additional description: ' + '; '.join(extra))
    return rows


def page(cfg, plan, A, facts, V):
    C, T = A['cells'], A['tests']
    order = ('WF', 'WX', 'NF', 'NX')
    m = {c: C[c]['meanShare'] for c in order}
    n = {c: C[c]['withNewTypes'] for c in order}
    empty = {c: sum(1 for x in A['runs'] if x['cell'] == c and x['status'] == 'completed' and not x['n']) for c in order}
    mins = {c: [v for v in (minutes(facts, x['runId']) for x in A['runs'] if x['cell'] == c) if v is not None] for c in order}
    L = ['# %s additional readings of the locked draft (readout_lock_v3)' % A['repo'], '', 'Plan: %s; facts directory: %s' % (Path(plan['_path']).name, facts), '',
         '| cell | mean share | denominator (runs with new types) | no new type | hidden all pass in round 1 | mean time (minutes) | longest time (minutes) | reruns after infrastructure voids |',
         '|---|---|---|---|---|---|---|---|']
    for c in order:
        ms = mins[c]
        L.append('| %s %s | %s | %d | %d | %s/%s | %s | %s | %d |' % (c, C[c]['label'], f3(m[c]), n[c], empty[c], *C[c]['hiddenR1AllPass'],
                                                                f1(sum(ms) / len(ms) if ms else None), f1(max(ms) if ms else None), len(V.get(c, []))))
    L += ['', 'Not completed: %d%s; missing data: %d.' % (len(A['notCompleted']), (' (%s)' % ', '.join('%s %s' % (b['runId'], b['status']) for b in A['notCompleted'])) if A['notCompleted'] else '', len(A['missing']))]
    zero = [c for c in order if n[c] == 0]
    if zero:
        L += [''] + ['%s cell: denominator 0, no test.' % c for c in zero]
    else:
        r, f = T['rule'], T['follow']
        L += ['', '## Main test (stratified permutation, %d draws, seed %s, two-sided, Holm)' % (A['perms'], A['permSeed']), '',
              '| term | mean difference of the two strata | stratum 1 | stratum 2 | p | p after Holm | passes |', '|---|---|---|---|---|---|---|',
              '| rule | %s | follows stratum WF−NF %s | does-not-follow stratum WX−NX %s | %s | %s | %s |' % (f3(r['statistic']), f3(diff(m['WF'], m['NF'])), f3(diff(m['WX'], m['NX'])),
                                                                       f3(r['p']), f3(r['pHolm']), 'pass' if r['passAt005'] else 'no pass'),
              '| existing code | %s | rule-written stratum WF−WX %s | no-rule stratum NF−NX %s | %s | %s | %s |' % (f3(f['statistic']), f3(diff(m['WF'], m['WX'])), f3(diff(m['NF'], m['NX'])),
                                                                          f3(f['p']), f3(f['pHolm']), 'pass' if f['passAt005'] else 'no pass'),
              '', 'The two conflict cells (descriptive only): WX %s, NF %s.' % (f3(m['WX']), f3(m['NF'])), '', '## Reading', ''] + ['- ' + x for x in reading_rows(m, n, T)]
    if any(V.values()):
        L += ['', '## Reruns after infrastructure voids (listed as in the appendix)', '', '| cell | run | kind | reason | time |', '|---|---|---|---|---|']
        for c in order:
            for v in V.get(c, []):
                L.append('| %s | %s | %s | %s | %s |' % (c, v['rid'], v['kind'], (v['why'] or '').replace('|', '/')[:160], v['at']))
    return '\n'.join(L) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('config')
    ap.add_argument('plan')
    ap.add_argument('facts')
    ap.add_argument('out')
    ap.add_argument('--events', nargs='*', default=[])
    a = ap.parse_args()
    cfg = gcfg.load_checked(a.config, strict=False)
    plan = json.loads(Path(a.plan).read_text(encoding='utf-8'))
    plan['_path'] = str(Path(a.plan).resolve())
    facts = Path(a.facts)
    A = readout.analyze(cfg, plan, facts)
    V = voids(a.events, {r['runId']: r['cell'] for r in plan['rows']})
    A['infraVoids'] = V
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = A['madeAt'].replace(':', '').replace('-', '')
    write_json(out / ('ANALYSIS-LOCK3-%s.json' % stamp), A, exclusive=True)
    text = page(cfg, plan, A, facts, V)
    (out / ('RESULTS-LOCK3-%s.md' % stamp)).write_text(text, encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
