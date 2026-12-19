"""E8 driver comparison: the same fake chain run once per subject driver (review
2026-10-25-subject-switch-review.md 3.4). Reads two finished dry-run directories, starts nothing.

Usage: python3 -I pipeline/compare_e8.py <run A> <run B> --out <COMPARE.json>

Per round (chain-run x step x round), both runs:
  snapshot   tree hash equal (same fake actions -> the same work tree, whatever the driver)
  checker    step.json and cum.json equal after removing the run's own paths (snapshot,
             stepStart) ; per top-level key listed when not
  floor      FLOOR.json status, build_ok, hidden passed/failed/total, failing test names
  stop       stopRuleMet, tests_ok, rule_ok
  formats    CALL.json and ROUND.json: keys only in one run; shared keys whose JSON type differs
             (None counts as compatible with anything; nested dicts compared recursively);
             trajectory: parsed-trace keys (the driver's parse_trace output stored in CALL.json)
             and the raw row 'type' values of each driver
Per step: START.json kind, STEP.json marks and endedBy. Per run: RUN.json subject block.

2026-10-26 (E8 v3): fake subject call errors in either run make the comparison fail. call_errors() is
the same rule as validation-v2/e8-openapi/summarize_e8.py v2 (ea5e22ff...): CALL.json exception, a round
with ROUND.json but no CALL.json, exit code not 0 or timed out, result is_error / result_is_api_error,
"(N failed)" with N > 0 in the result text, a trace row item.completed with status "failed".
verdict.fakeCallsClean = no errors in both runs; totals.fakeCallErrors = {a, b}; top-level "pass" =
every verdict entry true (so it needs fakeCallsClean); exit code 1 when "pass" is false.
"""
import argparse
import json
import re
import sys
from pathlib import Path

MAX_CALLS = 500
MAX_TRACE_ROWS = 5000

PARSED_TRACE_KEYS = ['session_id', 'session_ids', 'result', 'tool_uses', 'web_tool_uses', 'init_tools',
                     'init_mcp_servers', 'init_model', 'init_keys', 'result_is_api_error']
CHECKER_VOLATILE = ['snapshot', 'stepStart']


def load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def call_errors(rd):
    """Every fake call error under one run dir: (calls with CALL.json, [{where, kind, detail}]).
    Same rule as summarize_e8.py v2 call_errors()."""
    rd = Path(rd)
    errs = []
    call_dirs = sorted(rd.glob('monitor-*/step-*/round-*')) + sorted(rd.glob('monitor-*/step-*/round-*/retry-*'))
    calls = 0
    for d in call_dirs[:MAX_CALLS]:
        where = str(d.relative_to(rd))
        c = load(d / 'CALL.json')
        if c is None:
            if (d / 'ROUND.json').exists():
                errs.append({'where': where, 'kind': 'no_call', 'detail': 'ROUND.json without CALL.json'})
            continue
        calls += 1
        res = c.get('result') or {}
        text = res.get('result') if isinstance(res.get('result'), str) else ''
        if c.get('exception'):
            errs.append({'where': where, 'kind': 'exception', 'detail': str(c['exception'])[:300]})
        if not c.get('exception') and (c.get('exit_code') != 0 or c.get('timed_out')):
            errs.append({'where': where, 'kind': 'exit', 'detail': 'exit_code=%r timed_out=%r' % (c.get('exit_code'), c.get('timed_out'))})
        if res.get('is_error') or c.get('result_is_api_error'):
            errs.append({'where': where, 'kind': 'is_error', 'detail': text[:300]})
        m = re.search(r'\((\d+) failed\)', text or '')
        if m and int(m.group(1)) > 0:
            errs.append({'where': where, 'kind': 'action_failed', 'detail': text[:300]})
        tr = d / 'trace.jsonl'
        if tr.exists():
            for line in tr.read_text(errors='replace').splitlines()[:MAX_TRACE_ROWS]:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                it = row.get('item') if isinstance(row, dict) else None
                if row.get('type') == 'item.completed' and isinstance(it, dict) and it.get('status') == 'failed':
                    errs.append({'where': where, 'kind': 'action_failed',
                                 'detail': ('%s | %s' % (it.get('command', ''), it.get('aggregated_output') or ''))[:300]})
    return calls, errs


def jtype(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return 'bool'
    if isinstance(v, (int, float)):
        return 'number'
    return type(v).__name__


def type_diff(a, b, path=''):
    """Shared keys whose JSON types differ (None compatible with anything), recursively."""
    out, only_a, only_b = [], [], []
    for k in sorted(set(a) | set(b)):
        p = path + k
        if k not in b:
            only_a.append(p)
            continue
        if k not in a:
            only_b.append(p)
            continue
        ta, tb = jtype(a[k]), jtype(b[k])
        if ta and tb and ta != tb:
            out.append({'key': p, 'a': ta, 'b': tb})
        elif ta == tb == 'dict':
            o, x, y = type_diff(a[k], b[k], p + '.')
            out += o
            only_a += x
            only_b += y
    return out, only_a, only_b


def norm_checker(rep, run):
    if rep is None:
        return None
    s = json.dumps({k: v for k, v in rep.items() if k not in CHECKER_VOLATILE}, sort_keys=True)
    return json.loads(s.replace(str(run), '<RUN>'))


def floor_view(fl):
    if fl is None:
        return None
    h = fl.get('hidden') or {}
    return {'status': fl.get('status'), 'build_ok': fl.get('build_ok'), 'no_hidden_tests': fl.get('no_hidden_tests'),
            'passed': h.get('passed'), 'failed': h.get('failed'), 'total': h.get('total'),
            'failing': sorted(h.get('failing') or []), 'needs_mongo': fl.get('needs_mongo')}


def row_types(trace):
    out = {}
    p = Path(trace)
    if p.exists():
        for line in p.read_text(errors='replace').splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            t = r.get('type')
            if t == 'item.completed' or t == 'item.started':
                t = '%s:%s' % (t, (r.get('item') or {}).get('type'))
            out[t] = out.get(t, 0) + 1
    return out


def compare(ra, rb):
    ra, rb = Path(ra).resolve(), Path(rb).resolve()
    A, B = load(ra / 'RUN.json'), load(rb / 'RUN.json')
    res = {'runs': {'a': str(ra), 'b': str(rb)},
           'drivers': {'a': (A.get('subject') or {}).get('driver'), 'b': (B.get('subject') or {}).get('driver')},
           'subject': {'a': {k: (A.get('subject') or {}).get(k) for k in ['driver', 'model', 'effort', 'reasoningSummary', 'imageId', 'cliVersion']},
                       'b': {k: (B.get('subject') or {}).get(k) for k in ['driver', 'model', 'effort', 'reasoningSummary', 'imageId', 'cliVersion']}},
           'sameScenario': A['options'].get('scenarioSha256') == B['options'].get('scenarioSha256'),
           'sameProtocolFile': A.get('protocolSha256') == B.get('protocolSha256'),
           'sameSupportMode': A.get('supportMode') == B.get('supportMode'),
           'rounds': [], 'steps': [], 'formats': {}}
    call_td, round_td, trace_td = [], [], []
    only = {'call_a': set(), 'call_b': set(), 'round_a': set(), 'round_b': set()}
    rows_a, rows_b = {}, {}
    plan = load(ra / 'PLAN.json') or []
    for cr in plan:
        for sd in sorted((ra / cr['id']).glob('step-*'), key=lambda p: int(p.name.split('-')[1])):
            k = int(sd.name.split('-')[1])
            sb = rb / cr['id'] / sd.name
            sa_rec, sb_rec = load(sd / 'STEP.json') or {}, load(sb / 'STEP.json') or {}
            st_a, st_b = load(sd / 'START.json') or {}, load(sb / 'START.json') or {}
            res['steps'].append({'chainRun': cr['id'], 'step': k,
                                 'startKindEqual': st_a.get('kind') == st_b.get('kind'), 'startKind': [st_a.get('kind'), st_b.get('kind')],
                                 'roundsUsed': [sa_rec.get('roundsUsed'), sb_rec.get('roundsUsed')],
                                 'endedBy': [sa_rec.get('endedBy'), sb_rec.get('endedBy')],
                                 'marksEqual': sa_rec.get('marks') == sb_rec.get('marks'),
                                 'marksDiff': {m: [sa_rec.get('marks', {}).get(m), sb_rec.get('marks', {}).get(m)]
                                               for m in set(sa_rec.get('marks', {})) | set(sb_rec.get('marks', {}))
                                               if sa_rec.get('marks', {}).get(m) != sb_rec.get('marks', {}).get(m)}})
            rounds = sorted(set(p.name for p in sd.glob('round-*')) | set(p.name for p in sb.glob('round-*')),
                            key=lambda n: int(n.split('-')[1]))
            for rn in rounds:
                da, db = sd / rn, sb / rn
                xa, xb = load(da / 'ROUND.json'), load(db / 'ROUND.json')
                ca, cb = load(da / 'CALL.json'), load(db / 'CALL.json')
                row = {'chainRun': cr['id'], 'step': k, 'round': int(rn.split('-')[1]),
                       'presentInBoth': xa is not None and xb is not None}
                if xa and xb:
                    ck = {}
                    for which in ['step', 'cum']:
                        na, nb = norm_checker(load(da / 'checker' / (which + '.json')), ra), norm_checker(load(db / 'checker' / (which + '.json')), rb)
                        ck[which] = {'equal': na == nb, 'findings': [len((na or {}).get('findings') or []), len((nb or {}).get('findings') or [])],
                                     'differingKeys': sorted(x for x in set(na or {}) | set(nb or {}) if (na or {}).get(x) != (nb or {}).get(x))}
                    fa, fb = floor_view(load(da / 'floor' / 'FLOOR.json')), floor_view(load(db / 'floor' / 'FLOOR.json'))
                    row.update({
                        'snapshotTreeEqual': xa['tree'] == xb['tree'], 'tree': [xa['tree'][:12], xb['tree'][:12]],
                        'checker': ck, 'checkerEqual': all(v['equal'] for v in ck.values()),
                        'floorEqual': fa == fb, 'floor': {'a': fa, 'b': fb} if fa != fb else fa,
                        'stopEqual': [xa['stopRuleMet'], xa['tests_ok'], xa['rule_ok']] == [xb['stopRuleMet'], xb['tests_ok'], xb['rule_ok']],
                        'stop': [xa['stopRuleMet'], xb['stopRuleMet']],
                        'feedbackEqual': (da / 'feedback.txt').read_text() == (db / 'feedback.txt').read_text(),
                        'promptEqual': (da / 'prompt.txt').read_bytes() == (db / 'prompt.txt').read_bytes(),
                        'modelTurns': [(xa.get('reconciliation') or {}).get('modelTurns'), (xb.get('reconciliation') or {}).get('modelTurns')]})
                    t, oa, ob = type_diff(ca, cb)
                    call_td += [dict(x, at=(cr['id'], k, row['round'])) for x in t]
                    only['call_a'] |= set(oa)
                    only['call_b'] |= set(ob)
                    t, oa, ob = type_diff(xa, xb)
                    round_td += [dict(x, at=(cr['id'], k, row['round'])) for x in t]
                    only['round_a'] |= set(oa)
                    only['round_b'] |= set(ob)
                    pa = {x: ca.get(x) for x in PARSED_TRACE_KEYS}
                    pb = {x: cb.get(x) for x in PARSED_TRACE_KEYS}
                    t, _, _ = type_diff(pa, pb)
                    trace_td += [dict(x, at=(cr['id'], k, row['round'])) for x in t]
                    for kk, v in row_types(da / 'trace.jsonl').items():
                        rows_a[kk] = rows_a.get(kk, 0) + v
                    for kk, v in row_types(db / 'trace.jsonl').items():
                        rows_b[kk] = rows_b.get(kk, 0) + v
                res['rounds'].append(row)
    R = [r for r in res['rounds'] if r['presentInBoth']]
    res['formats'] = {
        'callJson': {'sharedKeyTypeDiffs': call_td, 'onlyInA': sorted(only['call_a']), 'onlyInB': sorted(only['call_b'])},
        'roundJson': {'sharedKeyTypeDiffs': round_td, 'onlyInA': sorted(only['round_a']), 'onlyInB': sorted(only['round_b'])},
        'trajectory': {'parsedTraceKeys': PARSED_TRACE_KEYS, 'parsedTraceTypeDiffs': trace_td,
                       'rawRowTypes': {'a': rows_a, 'b': rows_b},
                       'note': 'raw trace formats differ by design (claude_code stream-json vs codex exec --json); each driver parse_trace normalizes them into the parsed keys above'}}
    res['totals'] = {
        'rounds': len(res['rounds']), 'roundsInBoth': len(R),
        'roundsOnlyInOne': [(r['chainRun'], r['step'], r['round']) for r in res['rounds'] if not r['presentInBoth']],
        'snapshotTreesEqual': sum(r['snapshotTreeEqual'] for r in R),
        'checkerEqual': sum(r['checkerEqual'] for r in R), 'floorEqual': sum(r['floorEqual'] for r in R),
        'stopEqual': sum(r['stopEqual'] for r in R), 'feedbackEqual': sum(r['feedbackEqual'] for r in R),
        'promptEqual': sum(r['promptEqual'] for r in R),
        'stepsMarksEqual': sum(s['marksEqual'] for s in res['steps']), 'steps': len(res['steps']),
        'callSharedKeyTypeDiffs': len(call_td), 'roundSharedKeyTypeDiffs': len(round_td), 'traceParsedTypeDiffs': len(trace_td)}
    n_a, e_a = call_errors(ra)
    n_b, e_b = call_errors(rb)
    errs_a, errs_b = len(e_a), len(e_b)
    res['totals']['fakeCalls'] = {'a': n_a, 'b': n_b}
    res['totals']['fakeCallErrors'] = {'a': errs_a, 'b': errs_b}
    res['fakeCallErrorsFirst'] = {'a': e_a[:12], 'b': e_b[:12]}
    T = res['totals']
    fake = A.get('backend') == B.get('backend') == 'dry_run_fake_subject_no_model'
    res['fakeSubject'] = fake
    res['reasoningSummaryNote'] = ('runs made before the reasoningSummary fields (added after review 4b) leave the three Codex '
                                   'columns empty; E8 checks pipeline-path parity only (review 5 item 2)')
    res['fakeSubjectNote'] = ('fake subject (fake_agent.py, no model) in both runs: this shows the two pipeline paths behave '
                              'the same on the same scripted edits, not that the two models produce the same trajectories '
                              '(review 4b §1 ①)') if fake else 'at least one run used a real CLI'
    res['verdict'] = {
        'sameScenarioAndProtocol': res['sameScenario'] and res['sameProtocolFile'] and res['sameSupportMode'],
        'allRoundsInBoth': not T['roundsOnlyInOne'],
        'snapshots': T['snapshotTreesEqual'] == T['roundsInBoth'],
        'checker': T['checkerEqual'] == T['roundsInBoth'],
        'floor': T['floorEqual'] == T['roundsInBoth'],
        'prompts': T['promptEqual'] == T['roundsInBoth'],
        'formatsSharedKeysAgree': T['callSharedKeyTypeDiffs'] == 0 and T['roundSharedKeyTypeDiffs'] == 0 and T['traceParsedTypeDiffs'] == 0,
        'fakeCallsClean': errs_a == 0 and errs_b == 0}
    res['pass'] = all(res['verdict'].values())
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('a')
    ap.add_argument('b')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    r = compare(a.a, a.b)
    Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1) + '\n')
    print(json.dumps({'out': a.out, 'totals': r['totals'], 'fakeSubject': r['fakeSubject'], 'verdict': r['verdict'],
                      'pass': r['pass']}, indent=1))
    sys.exit(0 if r['pass'] else 1)
