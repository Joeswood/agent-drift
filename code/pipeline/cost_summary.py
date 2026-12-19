"""Checklist 5.4 (review item 126): cost summary by arm. Reads a finished run directory; never starts anything.

Per round it reads ROUND.json: the new 5.4 block `cost` and the existing fields protocol.json cost.mapping points at
(usageAllAttempts, attempts, nudgeCount, infraRetries, continuations, compaction.count, callSecondsIncludingPausedAttempts,
seconds.floor, checker.step.seconds, checker.cum.seconds, ...). Nothing is copied into the run records.

Groups: the chain-run's arm (A0, A1, A2); long-session chain-runs (PLAN.json longSession) form their own group
'<arm>-long' (checklist 6.4: described, not an arm).

Output (default: the run directory; --out <dir> elsewhere):
  COST_SUMMARY.json   {perArm: totals, perArmStep: per-step means over chain-runs, rows, problems}
  cost_by_arm.tsv     one row per group
  cost_by_arm_step.tsv one row per group x step (means over the chain-runs that reached the step)

Usage: python3 -I -B cost_summary.py <run dir> [--out <dir>] [--check]
  --check  exit 1 when a round or step misses a field or has a wrong type (validate_round / validate_step)
"""
import argparse
import json
import sys
from pathlib import Path

TOKEN_KEYS = ('inputUncached', 'cachedInput', 'cacheWrite', 'output', 'reasoning')
# relay usage keys (driver USAGE_KEYS + codex reasoning) -> the same names as traceTokens
RELAY_MAP = {'input': 'inputUncached', 'cache_read': 'cachedInput', 'cache_creation': 'cacheWrite', 'output': 'output',
             'reasoning': 'reasoning'}
SOURCES = ('tests', 'checker', 'both')
MAX_ROUNDS = 100000
NUM = (int, float)


def _num(v):
    return isinstance(v, NUM) and not isinstance(v, bool)


def validate_round(R):
    """Problems (list of str) of one ROUND.json for the 5.4 fields and the existing fields they reference."""
    p = []
    c = R.get('cost')
    if not isinstance(c, dict) or c.get('schema') != 'cost/1':
        return ['cost block missing or not cost/1']
    if R.get('round') == 1:
        if c.get('repairTriggerSource') is not None:
            p.append('round 1 has a repairTriggerSource')
    elif c.get('repairTriggerSource') not in SOURCES:
        p.append('repair round without repairTriggerSource in %s' % (SOURCES,))
    if not _num(c.get('roundWallSeconds')):
        p.append('roundWallSeconds not a number')
    t = c.get('traceTokens')
    if not isinstance(t, dict) or t.get('source') != 'cli_trace':
        p.append('traceTokens missing')
    else:
        for k in TOKEN_KEYS + ('calls', 'callsWithUsage'):
            if not isinstance(t.get(k), int) or isinstance(t.get(k), bool) or t[k] < 0:
                p.append('traceTokens.%s not a non-negative int' % k)
    cs = c.get('checkerSeconds')
    if not isinstance(cs, dict):
        p.append('checkerSeconds missing')
    else:
        for k in ('selector', 'feedbackV7'):
            if not (cs.get(k) is None or _num(cs.get(k))):
                p.append('checkerSeconds.%s not a number or null' % k)
    if not isinstance(c.get('longSession'), bool):
        p.append('longSession not a bool')
    # referenced existing fields
    u = R.get('usageAllAttempts')
    if not isinstance(u, dict) or not all(isinstance(u.get(k), int) for k in ('requests', 'input', 'output', 'cache_read', 'cache_creation')):
        p.append('usageAllAttempts missing or not ints')
    for k in ('attempts', 'nudgeCount', 'infraRetries'):
        if not isinstance(R.get(k), int):
            p.append('%s not an int' % k)
    if not isinstance(R.get('continuations'), list):
        p.append('continuations not a list')
    if R.get('driver') == 'codex' and not isinstance((R.get('compaction') or {}).get('count'), int):
        p.append('compaction.count not an int (codex)')
    if not _num(R.get('callSecondsIncludingPausedAttempts')):
        p.append('callSecondsIncludingPausedAttempts not a number')
    if not (_num((R.get('seconds') or {}).get('floor')) or (R.get('seconds') or {}).get('floor') is None):
        p.append('seconds.floor not a number or null')
    ck = R.get('checker') or {}
    for k in ('step', 'cum'):
        if not (isinstance(ck.get(k), dict) and (_num(ck[k].get('seconds')))):
            p.append('checker.%s.seconds not a number' % k)
    if R.get('repairTrigger') is not None and not isinstance(R['repairTrigger'], dict):
        p.append('repairTrigger not a dict or null')
    return p


def validate_step(S, rounds):
    p = []
    c = S.get('cost')
    if not isinstance(c, dict) or c.get('schema') != 'cost/1':
        return ['step cost block missing']
    rb = c.get('repairBySource')
    if not isinstance(rb, dict) or sorted(rb) != sorted(SOURCES) or not all(isinstance(v, int) for v in rb.values()):
        p.append('repairBySource not {tests, checker, both} ints')
    elif sum(rb.values()) != S.get('roundsUsed', 0) - 1:
        p.append('repairBySource sum %d != roundsUsed - 1 (%s)' % (sum(rb.values()), S.get('roundsUsed')))
    if not _num(c.get('stepWallSeconds')):
        p.append('stepWallSeconds not a number')
    if not isinstance(c.get('longSession'), bool):
        p.append('longSession not a bool')
    return p


def round_values(R):
    """The summable values of one round (new fields + referenced existing ones)."""
    c = R['cost']
    u = R.get('usageAllAttempts') or {}
    ck = R.get('checker') or {}
    cs = c.get('checkerSeconds') or {}
    an_step = (ck.get('step') or {}).get('seconds') or 0
    an_cum = (ck.get('cum') or {}).get('seconds') or 0
    sel, fbv = cs.get('selector') or 0, cs.get('feedbackV7') or 0
    return {
        'rounds': 1, 'repairRounds': 0 if R['round'] == 1 else 1,
        'repair_tests': int(c.get('repairTriggerSource') == 'tests'),
        'repair_checker': int(c.get('repairTriggerSource') == 'checker'),
        'repair_both': int(c.get('repairTriggerSource') == 'both'),
        'calls': R.get('attempts') or 0, 'nudges': R.get('nudgeCount') or 0, 'infraRetries': R.get('infraRetries') or 0,
        # v3-31 (review item 141 (1)): hidden-test harness startup retries, infrastructure (not a subject event)
        'startupRetries': (R.get('startupRetries') or {}).get('count') or 0,
        # v3-42 (review items 154, 155): timing-sensitive single-file reruns (floor machine time, per arm)
        'timingSensitiveReruns': R.get('timingSensitiveReruns') or 0,
        'continuations': len(R.get('continuations') or []),
        'compactions': (R.get('compaction') or {}).get('count') or 0,
        'relayRequests': u.get('requests') or 0,
        **{'relay_' + v: u.get(k) or 0 for k, v in RELAY_MAP.items()},
        **{'trace_' + k: (c.get('traceTokens') or {}).get(k) or 0 for k in TOKEN_KEYS},
        'subjectSeconds': R.get('callSecondsIncludingPausedAttempts') or 0,
        'roundWallSeconds': c.get('roundWallSeconds') or 0,
        'floorSeconds': (R.get('seconds') or {}).get('floor') or 0,
        'checkerAnalyzeStepSeconds': an_step, 'checkerAnalyzeCumSeconds': an_cum,
        'checkerSelectorSeconds': sel, 'checkerFeedbackV7Seconds': fbv,
        'checkerSeconds': round(an_step + an_cum + sel + fbv, 2),
        'waitSeconds': (R.get('quotaWaitSeconds') or 0) + (R.get('infraWaitSeconds') or 0)
        + (R.get('pressureWaitSeconds') or 0) + (R.get('heavyWaitSeconds') or 0)}


def add(a, b):
    for k, v in b.items():
        a[k] = round(a.get(k, 0) + v, 2) if isinstance(v, float) or isinstance(a.get(k), float) else a.get(k, 0) + v
    return a


def summarize(run):
    run = Path(run)
    plan = json.loads((run / 'PLAN.json').read_text())
    rows, problems, n = [], [], 0
    for cr in plan:
        group = cr['arm'] + ('-long' if cr.get('longSession') else '')
        crd = run / cr['id']
        if not crd.is_dir():
            continue
        for sd in sorted(crd.glob('step-*'), key=lambda p: int(p.name.split('-')[1])):
            k = int(sd.name.split('-')[1])
            if not (sd / 'STEP.json').exists():
                continue
            S = json.loads((sd / 'STEP.json').read_text())
            rounds = []
            for rd in sorted(sd.glob('round-*'), key=lambda p: int(p.name.split('-')[1])):
                n += 1
                if n > MAX_ROUNDS:
                    raise SystemExit('too many rounds')
                if not (rd / 'ROUND.json').exists():
                    continue
                R = json.loads((rd / 'ROUND.json').read_text())
                rounds.append(R)
                problems += ['%s step %d round %d: %s' % (cr['id'], k, R['round'], x) for x in validate_round(R)]
            problems += ['%s step %d: %s' % (cr['id'], k, x) for x in validate_step(S, rounds)]
            vals = {}
            for R in rounds:
                if isinstance(R.get('cost'), dict):
                    add(vals, round_values(R))
            vals['stepWallSeconds'] = (S.get('cost') or {}).get('stepWallSeconds') or 0
            rows.append({'chainRun': cr['id'], 'arm': cr['arm'], 'group': group, 'step': k, **vals})
    per_arm, per_step = {}, {}
    for r in rows:
        g = per_arm.setdefault(r['group'], {'chainRuns': set(), 'steps': 0})
        g['chainRuns'].add(r['chainRun'])
        g['steps'] += 1
        add(g, {k: v for k, v in r.items() if k not in ('chainRun', 'arm', 'group', 'step')})
        per_step.setdefault((r['group'], r['step']), []).append(r)
    for g in per_arm.values():
        g['chainRuns'] = len(g['chainRuns'])
    means = []
    for (grp, k), rs in sorted(per_step.items()):
        keys = [x for x in rs[0] if x not in ('chainRun', 'arm', 'group', 'step')]
        means.append({'group': grp, 'step': k, 'chainRuns': len(rs),
                      **{x: round(sum(r.get(x, 0) for r in rs) / len(rs), 3) for x in keys}})
    return {'schema': 'cost-summary/1', 'run': str(run), 'perArm': per_arm, 'perArmStep': means, 'rows': rows,
            'problems': problems,
            'notes': {'tokens': 'relay_* = ROUND.json usageAllAttempts (relay log, live runs); trace_* = cost.traceTokens '
                                '(CLI trace; the only source in dry runs). inputUncached excludes cached input.',
                      'repair': 'repairRounds = repair_tests + repair_checker + repair_both (trigger source of each repair round)',
                      'groups': '<arm>-long = long-session chain-runs (checklist 6.4), kept apart from the arm',
                      'startupRetries': 'ROUND.json startupRetries.count: hidden-test harness retries after the fixed '
                                        'startup index race signature; infrastructure, never a subject failure (v3-31)'}}


def tsv(rows, path):
    if not rows:
        Path(path).write_text('')
        return
    keys = list(rows[0])
    Path(path).write_text('\t'.join(keys) + '\n' + ''.join('\t'.join(str(r.get(k, '')) for k in keys) + '\n' for r in rows))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('run')
    ap.add_argument('--out')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args(argv)
    res = summarize(a.run)
    out = Path(a.out or a.run)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'COST_SUMMARY.json').write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n')
    tsv([{'group': g, **v} for g, v in sorted(res['perArm'].items())], out / 'cost_by_arm.tsv')
    tsv(res['perArmStep'], out / 'cost_by_arm_step.tsv')
    print(json.dumps({'groups': sorted(res['perArm']), 'rows': len(res['rows']), 'problems': res['problems'][:50]},
                     ensure_ascii=False))
    return 1 if (a.check and res['problems']) else 0


if __name__ == '__main__':
    sys.exit(main())
