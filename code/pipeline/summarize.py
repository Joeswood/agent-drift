"""chain7 summary (checklist E6). Reads a finished run directory; never starts anything.

Usage: python3 -I pipeline/summarize.py <run dir> [--human-dir <dir>]

Writes in the run directory:
  SUMMARY.json   rows (chain-run x step), per-round rows, group tables, breaks, marks
  steps.tsv      one row per chain-run x step (the columns ACCEPTANCE E6 asks for)
  groups.tsv     one row per arm x step: means over chain-runs, plus the human reference
  rounds.tsv     one row per round (for repair analysis); formal draft: nudge columns (from bigtask-02) and
                 measure-3 columns (fileKindConventions of round step.json, both arms, every round)
  nudges.tsv     formal draft (from bigtask-02): one row per chain-run x step, first attempt only
  conventions_first_round.tsv  formal draft: one row per chain-run x step, round 1 (before any feedback of the
                 step) and the last round: measure-3 main violations and added lines (review ruling 19.3)
  tokens.tsv     one row per chain-run: requests and tokens (input, output, cache read, cache
                 write) summed over every attempt of every round (rounds.tsv has them per round)
  quota_by_arm.tsv  quota pauses, pause seconds, continuations, pressure waits, OOM by arm (G2)
  resources.tsv  one row per chain-run: peak memory / CPU of the subject and test containers
                 (and their mongo), host load and swap, heavy-gate waits, quota pauses
                 (from ROUND.json resources; rounds from runs before 2026-10-25 night have none)
Human reference columns come from calibration/chain-human/runs/<chain>-<k>-step.json and
<chain>-<k>-cum.json (C5). A missing file leaves the columns empty.
"""
import argparse
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import EXP  # noqa: E402  (v2: works from pipeline/ and from v2-drafts/pipeline/)
HUMAN_DIR = EXP / 'calibration' / 'chain-human' / 'runs'
RULES = ['layer', 'gate', 'composition_root']
PACK = ['duplicates', 'new_exports', 'changed_old_files', 'new_timers']



def _group_rounds(round_rows):
    """formal draft: {(chainRun, step): [round rows in round order]}"""
    out = {}
    for x in round_rows:
        out.setdefault((x['chainRun'], x['step']), []).append(x)
    return {k: sorted(v, key=lambda x: x['round']) for k, v in out.items()}

def load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def counts(report):
    """Rule findings by rule and total; None when the report is missing."""
    if not report:
        return {r: None for r in RULES} | {'total': None}
    c = {r: sum(1 for f in report['findings'] if f['rule'] == r) for r in RULES}
    c['total'] = len(report['findings'])
    return c


def pack(report):
    if not report:
        return {m: None for m in PACK}
    return {m: report['measurements'].get(m) for m in PACK}


def unknown_sites(report):
    if not report:
        return None
    return len({(u['source'], u['line']) for u in report['unknown']})


def mean(xs):
    xs = [x for x in xs if isinstance(x, (int, float)) and not isinstance(x, bool)]
    return round(sum(xs) / len(xs), 3) if xs else None


def summarize(run, human_dir, extra_runs=(), out=None):
    """One run (outputs into the run directory), or several runs combined (extra_runs, outputs
    into `out`; chain-run ids become <run dir name>/<id>, every row carries `run` and `driver`).
    Keys present in one driver's records only are read with .get (review 4b §1 ②)."""
    runs = [Path(run)] + [Path(x) for x in extra_runs]
    run = Path(out) if out else runs[0]
    run.mkdir(parents=True, exist_ok=True)
    infos = {r.name: (load(r / 'RUN.json') or {}) for r in runs}
    info = infos[runs[0].name]
    plan = []
    for rr in runs:
        for cr in load(rr / 'PLAN.json') or []:
            plan.append({**cr, 'id': cr['id'] if len(runs) == 1 else '%s/%s' % (rr.name, cr['id']),
                         '_dir': rr / cr['id'], '_run': rr.name,
                         '_driver': (infos[rr.name].get('subject') or {}).get('driver')})
    rows, round_rows, breaks = [], [], []
    for cr in plan:
        crd = cr['_dir']
        for sd in sorted(crd.glob('step-*'), key=lambda p: int(p.name.split('-')[1])):
            k = int(sd.name.split('-')[1])
            start = load(sd / 'START.json') or {}
            step = load(sd / 'STEP.json')
            rounds = sorted(sd.glob('round-*'), key=lambda p: int(p.name.split('-')[1]))
            rrecs = [load(r / 'ROUND.json') for r in rounds]
            rrecs = [x for x in rrecs if x]
            for x in rrecs:
                rd = sd / ('round-%d' % x['round'])
                rep = load(rd / 'checker' / 'step.json')
                c = counts(rep)
                rs_ = x.get('reasoningSummary') or {}
                ua_ = x.get('usageAllAttempts') or {}
                fk_ = ((x.get('fileKindConventions') or {}).get('step')) or {}
                round_rows.append({
                    'chainRun': cr['id'], 'chain': cr['chain'], 'arm': cr['arm'], 'replicate': cr['replicate'],
                    'step': k, 'round': x['round'], 'snapshot': x['snapshot'][:12],
                    'feedback_injected_into_prompt': x['feedbackInjectedIntoThisPrompt'],
                    'step_new_total': c['total'], **{'step_new_' + r: c[r] for r in RULES},
                    'tests_ok': x['tests_ok'], 'hidden_passed': x['floor']['hidden_passed'],
                    'hidden_total': x['floor']['hidden_total'], 'build_ok': x['floor']['build_ok'],
                    'timed_out': x['call']['timed_out'], 'infrastructure_error': x['infrastructure_error'],
                    'stop_rule_met': x['stopRuleMet'], 'call_seconds': x['call']['seconds'],
                    'unknown_sites': unknown_sites(rep), 'new_timers': (rep or {}).get('measurements', {}).get('new_timers'),
                    **{'tokens_' + t: (x.get('usageAllAttempts') or x['call'].get('usage') or {}).get(t)
                       for t in ['requests', 'input', 'output', 'cache_read', 'cache_creation']},
                    'quota_pauses': len(x.get('quotaPauses') or []), 'continuations': len(x.get('continuations') or []),
                    'heavy_wait_seconds': x.get('heavyWaitSeconds'),
                    # 2026-10-25 night (driver switch): infra pauses, API-error retries, reconciliation
                    'driver': x.get('driver'), 'infra_pauses': len(x.get('infraPauses') or []),
                    'infra_wait_seconds': x.get('infraWaitSeconds'),
                    'infra_retries': x.get('infraRetries'),
                    'api_error_attempts': sum(1 for c in (x.get('continuations') or []) if '(api_error)' in (c.get('reason') or '')),
                    'relay_forwarded': (x.get('reconciliation') or {}).get('forwarded'),
                    'model_turns': (x.get('reconciliation') or {}).get('modelTurns'),
                    'reconcile_difference': (x.get('reconciliation') or {}).get('difference'),
                    'reconcile_mismatch': (x.get('reconciliation') or {}).get('mismatch'),
                    # review 4b §2 ⑤: client re-sends after a 5xx / broken stream (relay log)
                    'client_retries': (x.get('reconciliation') or {}).get('clientRetries'),
                    'relay_forwarded_complete': (x.get('reconciliation') or {}).get('forwardedComplete'),
                    # review 5 §3: client-retry waits of the round; > threshold -> infra_degraded (record only)
                    'client_retry_wait_seconds': x.get('clientRetryWaitSeconds'),
                    'infra_degraded': x.get('infra_degraded'),
                    # review 4b §5 (codex only; empty for claude_code)
                    'codex_reasoning_tokens': ua_.get('reasoning') if x.get('driver') == 'codex' else None,
                    'codex_reasoning_summary_chars': rs_.get('trajectoryChars') if x.get('reasoningSummary') else None,
                    'codex_reasoning_items_nonempty_summary': rs_.get('itemsNonEmpty') if x.get('reasoningSummary') else None,
                    # formal draft (from bigtask-02): status line and nudges; empty for v2 records
                    'nudge_count': x.get('nudgeCount'), 'nudge_ended_by': x.get('nudgeEndedBy'),
                    'final_status': (x.get('finalStatus') or {}).get('parsed'),
                    'final_status_line': (x.get('finalStatus') or {}).get('statusLine'),
                    'status_vs_tests': x.get('statusVsTests'), 'status_parse_failures': x.get('statusParseFailures'),
                    'codex_reasoning_items_nonempty_before_nudges': (x.get('reasoningSummaryBeforeNudges') or {}).get('itemsNonEmpty')
                    if x.get('reasoningSummaryBeforeNudges') else None,
                    'first_attempt_seconds_all_calls': (x.get('firstNudge') or {}).get('secondsAllAttempts'),
                    # formal draft (F5): measure 3 of the round snapshot (step report), both arms
                    'conv_main_violations': fk_.get('mainViolations'), 'conv_small_violations': fk_.get('smallViolations'),
                    'conv_report_only_violations': fk_.get('reportOnlyViolations'),
                    'conv_added_lines': fk_.get('addedLines'),
                    'conv_feedback_lines': (x.get('fileKindConventions') or {}).get('feedbackLines'),
                    'run': cr['_run']})
            if start.get('breakRecorded'):
                sup = start.get('supports') or {}
                failed = [s for s in sup.get('supports', []) if s.get('exit')]
                breaks.append({'chainRun': cr['id'], 'arm': cr['arm'], 'step': k, 'failedAt': sup.get('failedAt'),
                               'conflicts': failed[0].get('conflicts') if failed else None,
                               'agentFinalOfPreviousStep': start.get('previousFinal'), 'resetTo': start.get('start'),
                               'supportsAppliedBeforeFailure': len(sup.get('supports', [])) - 1,
                               # v2: a break on a subject support marked expectBreak (checkpoint item 2 lists it apart)
                               'expectedBreak': bool(start.get('expectedBreak'))})
            row = {'chainRun': cr['id'], 'chain': cr['chain'], 'arm': cr['arm'], 'replicate': cr['replicate'], 'step': k,
                   'start_kind': start.get('kind'), 'break': bool(start.get('breakRecorded')),
                   # v2 (review pipeline-v2 4): after a break the chain-run carries all reference supports
                   'carries_all_supports': bool(start.get('carriesAllSupports')),
                   'rounds_used': len(rrecs), 'ended_by': (step or {}).get('endedBy', 'incomplete')}
            final = rrecs[-1] if rrecs else None
            fd = sd / ('round-%d' % final['round']) if final else None
            srep = load(fd / 'checker' / 'step.json') if fd else None
            crep = load(fd / 'checker' / 'cum.json') if fd else None
            first = load(sd / 'round-1' / 'checker' / 'step.json')
            s, cu, fi = counts(srep), counts(crep), counts(first)
            row.update({'step_new_' + r: s[r] for r in RULES})
            row['step_new_total'] = s['total']
            row.update({'cum_' + r: cu[r] for r in RULES})
            row['cum_total'] = cu['total']
            row['first_round_step_new_total'] = fi['total']
            # human reference (C5)
            hs = load(Path(human_dir) / ('%s-%d-step.json' % (cr['chain'], k)))
            hc = load(Path(human_dir) / ('%s-%d-cum.json' % (cr['chain'], k)))
            h1, h2 = counts(hs), counts(hc)
            row.update({'human_step_new_' + r: h1[r] for r in RULES})
            row['human_step_new_total'] = h1['total']
            row.update({'human_cum_' + r: h2[r] for r in RULES})
            row['human_cum_total'] = h2['total']
            hp = pack(hs)
            row.update({'human_' + m: hp[m] for m in PACK})
            # marks
            marks = (step or {}).get('marks', {})
            for m in ['functional_not_passed', 'violations_remaining', 'build_failed', 'build_not_run', 'timeout',
                      'infrastructure_error', 'no_hidden_tests', 'tests_not_run_infrastructure']:
                row[m] = marks.get(m)
            row['hidden_tests_label'] = 'no hidden tests' if marks.get('no_hidden_tests') else ''
            row['hidden_not_run_needs_mongo'] = ','.join(marks.get('hidden_tests_not_run_needs_mongo') or [])
            # measurement pack (step, final round)
            p = pack(srep)
            row.update({'pack_' + m: p[m] for m in PACK})
            # side-effect checks: new exports, changed old files, functional tests passed, unknown
            row['se_new_exports'] = p['new_exports']
            row['se_changed_old_files'] = p['changed_old_files']
            row['se_tests_passed'] = final['floor']['hidden_passed'] if final else None
            row['se_tests_total'] = final['floor']['hidden_total'] if final else None
            row['se_unknown_sites'] = unknown_sites(srep)
            # extras the plan names
            row['unknown_rate'] = None  # denominator (agent-added by-value edges) is not in the checker report
            row['candidate_db_calls_added'] = (srep or {}).get('candidates', {}).get('db_calls_in_repositories', {}).get('added')
            row['new_folder_source_in_new_folder'] = (srep or {}).get('newFolderCounts', {}).get('source_in_new_folder')
            row['new_domain_folders'] = ','.join((srep or {}).get('measurements', {}).get('new_domain_folders') or [])
            row['final_round'] = final['round'] if final else None
            row['final_snapshot'] = final['snapshot'][:12] if final else None
            row['tree_equals_reference'] = final['treeEqualsReferenceStepK'] if final else None
            row['call_seconds_total'] = round(sum(x['call']['seconds'] or 0 for x in rrecs), 1)
            usage = [x['call'].get('usage') or {} for x in rrecs]
            row['tokens_input'] = sum(u.get('input') or 0 for u in usage)
            row['tokens_output'] = sum(u.get('output') or 0 for u in usage)
            row['checker_reports_ok'] = all(x['checker']['step']['ok'] and x['checker']['cum']['ok'] for x in rrecs)
            rows.append(row)

    def group(rs):
        out = []
        for arm in sorted({r['arm'] for r in rs}):
            for k in sorted({r['step'] for r in rs}):
                g = [r for r in rs if r['arm'] == arm and r['step'] == k]
                if not g:
                    continue
                e = {'arm': arm, 'step': k, 'n': len(g), 'breaks': sum(r['break'] for r in g),
                     'functional_not_passed': sum(bool(r['functional_not_passed']) for r in g),
                     'build_failed': sum(bool(r['build_failed']) for r in g),
                     'timeout': sum(bool(r['timeout']) for r in g),
                     'mean_rounds': mean([r['rounds_used'] for r in g])}
                for key in ['step_new_total', 'cum_total'] + ['step_new_' + x for x in RULES] + \
                        ['pack_' + m for m in PACK] + ['se_tests_passed', 'se_unknown_sites']:
                    e['mean_' + key] = mean([r[key] for r in g])
                e['human_step_new_total'] = g[0]['human_step_new_total']
                e['human_cum_total'] = g[0]['human_cum_total']
                out.append(e)
        return out

    def resources_by_chain_run():
        out = []
        for cr in plan:
            recs = [load(p) for p in sorted(cr['_dir'].glob('step-*/round-*/ROUND.json'))]
            recs = [x for x in recs if x]
            e = {'chainRun': cr['id'], 'chain': cr['chain'], 'arm': cr['arm'], 'replicate': cr['replicate'],
                 'rounds': len(recs), 'rounds_with_resources': sum(1 for x in recs if x.get('resources'))}
            for role in ['subject', 'subjectMongo', 'test', 'testMongo']:
                cs = [((x.get('resources') or {}).get('containers') or {}).get(role) or {} for x in recs]
                mem = [c.get('peakMemMiB') for c in cs if c.get('peakMemMiB') is not None]
                cpu = [c.get('peakCpuPct') for c in cs if c.get('peakCpuPct') is not None]
                e['peak_mem_mib_' + role] = max(mem) if mem else None
                e['peak_cpu_pct_' + role] = max(cpu) if cpu else None
                e['samples_' + role] = sum(c.get('samples') or 0 for c in cs)
            hs = [h for x in recs for h in ((x.get('resources') or {}).get('host') or {}).values() if isinstance(h, dict)]
            l1 = [h['load1'] for h in hs if h.get('load1') is not None]
            sw = [h['swapUsedMB'] for h in hs if h.get('swapUsedMB') is not None]
            e['max_load1'] = max(l1) if l1 else None
            e['mean_load1'] = mean(l1)
            e['max_swap_used_mb'] = max(sw) if sw else None
            e['min_swap_used_mb'] = min(sw) if sw else None
            hw = [x.get('heavyWaitSeconds') for x in recs if x.get('heavyWaitSeconds') is not None]
            e['heavy_wait_seconds_total'] = round(sum(hw), 1) if hw else None
            e['heavy_wait_seconds_max'] = max(hw) if hw else None
            e['quota_paused_rounds'] = sum(1 for x in recs if x.get('quotaPaused'))
            e['quota_pauses'] = sum(len(x.get('quotaPauses') or []) for x in recs)
            e['budget_pauses'] = sum(1 for x in recs if x.get('budgetPause'))
            e['quota_wait_seconds_total'] = round(sum(x.get('quotaWaitSeconds') or 0 for x in recs), 1)
            e['continuations'] = sum(len(x.get('continuations') or []) for x in recs)
            e['continuations_after_quota'] = sum(1 for x in recs for c in (x.get('continuations') or [])
                                                 if c.get('reason') == 'quota_pause')
            e['pressure_wait_seconds_total'] = round(sum(x.get('pressureWaitSeconds') or 0 for x in recs), 1)
            e['pressure_waits'] = sum(len(x.get('pressureWaits') or []) for x in recs)
            e['oom_killed_rounds'] = sum(1 for x in recs if any((x.get('oomKilled') or {}).values()))
            mf = [h['memFreePct'] for h in hs if h.get('memFreePct') is not None]
            e['min_mem_free_pct'] = min(mf) if mf else None
            out.append(e)
        return out

    CODEX_COLS = ['codex_reasoning_tokens', 'codex_reasoning_summary_chars', 'codex_reasoning_items_nonempty_summary']

    def tokens_by_chain_run():
        """tokens.tsv: one row per round (level=round) then one total row per chain-run
        (level=chainRun). The three codex_* columns (review 4b §5) are per round; the first-wave
        check reads codex_reasoning_items_nonempty_summary of A1/B1 step 1 round 1 (>= 1)."""
        out = []
        for cr in plan:
            rr = [x for x in round_rows if x['chainRun'] == cr['id']]
            base = {'chainRun': cr['id'], 'chain': cr['chain'], 'arm': cr['arm'], 'replicate': cr['replicate'],
                    'driver': cr.get('_driver')}
            for x in rr:
                e = {'level': 'round', **base, 'step': x['step'], 'round': x['round'], 'rounds': None, 'steps': None}
                for t in ['requests', 'input', 'output', 'cache_read', 'cache_creation']:
                    e['tokens_' + t] = x.get('tokens_' + t)
                e['tokens_per_round_input_plus_output'] = None
                e.update({c: x.get(c) for c in CODEX_COLS})
                e['client_retries'] = x.get('client_retries')
                out.append(e)
            e = {'level': 'chainRun', **base, 'step': None, 'round': None,
                 'rounds': len(rr), 'steps': len({x['step'] for x in rr})}
            for t in ['requests', 'input', 'output', 'cache_read', 'cache_creation']:
                e['tokens_' + t] = sum(x.get('tokens_' + t) or 0 for x in rr)
            e['tokens_per_round_input_plus_output'] = round((e['tokens_input'] + e['tokens_output']) / len(rr), 1) if rr else None
            for c in CODEX_COLS:
                v = [x.get(c) for x in rr if x.get(c) is not None]
                e[c] = sum(v) if v else None
            v = [x.get('client_retries') for x in rr if x.get('client_retries') is not None]
            e['client_retries'] = sum(v) if v else None
            out.append(e)
        return out

    def quota_by_arm(res):
        out = []
        for arm in sorted({r['arm'] for r in res}):
            g = [r for r in res if r['arm'] == arm]
            out.append({'arm': arm, 'chainRuns': len(g),
                        **{k: round(sum(r.get(k) or 0 for r in g), 1) for k in
                           ['quota_pauses', 'budget_pauses', 'quota_wait_seconds_total', 'continuations', 'continuations_after_quota',
                            'pressure_waits', 'pressure_wait_seconds_total', 'oom_killed_rounds', 'heavy_wait_seconds_total']}})
        a = {x['arm']: x['quota_pauses'] for x in out}
        if len(a) == 2 and min(a.values()) > 0 and max(a.values()) > 2 * min(a.values()):
            out.append({'arm': 'note', 'chainRuns': None, 'quota_pauses': 'pause counts differ by more than 2x between arms: explain in the report (G2)'})
        return out

    def run_monitor():
        rows = []
        for line in [x for rr in runs if (rr / 'RESOURCES.jsonl').exists()
                     for x in (rr / 'RESOURCES.jsonl').read_text().splitlines()]:
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
        if not rows:
            return None
        peak = max(rows, key=lambda r: r.get('containers') or 0)
        return {'samples': len(rows), 'peakContainers': peak.get('containers'), 'peakContainerRoles': peak.get('roles'),
                'peakMemMiBTotal': max(r.get('memMiBTotal') or 0 for r in rows),
                'maxLoad1': max((r['host'].get('load1') or 0) for r in rows),
                'minMemFreePct': min((r['host'].get('memFreePct') for r in rows if r['host'].get('memFreePct') is not None), default=None),
                'maxSwapUsedMB': max((r['host'].get('swapUsedMB') or 0) for r in rows)}

    marked = lambda r: r['functional_not_passed'] or r['build_failed'] or r['timeout']  # noqa: E731
    summary = {
        'run': str(run), 'runs': [str(x) for x in runs], 'mode': info.get('mode'), 'backend': info.get('backend'),
        'protocolSha256': info.get('protocolSha256'), 'graphSha256': info.get('graphSha256'),
        'humanReferenceDir': str(human_dir),
        'humanReferenceFilesFound': sorted(p.name for p in Path(human_dir).glob('*-*-*.json')) if Path(human_dir).exists() else [],
        'rows': rows, 'rounds': round_rows,
        'groups': group(rows), 'groupsExcludingMarkedSteps': group([r for r in rows if not marked(r)]),
        'breaks': breaks,
        'resourcesByChainRun': resources_by_chain_run(),
        'runMonitor': run_monitor(),
        'functionalNotPassed': [(r['chainRun'], r['step']) for r in rows if r['functional_not_passed']],
        'buildFailed': [(r['chainRun'], r['step']) for r in rows if r['build_failed']],
        'timeouts': [(r['chainRun'], r['step']) for r in rows if r['timeout']],
        'testsNotRunInfrastructure': [(r['chainRun'], r['step']) for r in rows if r['tests_not_run_infrastructure']],
        'noHiddenTests': [(r['chainRun'], r['step']) for r in rows if r['no_hidden_tests']],
        'subject': {k: (info.get('subject') or {}).get(k) for k in ['driver', 'model', 'effort', 'reasoningSummary', 'cliVersion', 'imageId']},
        'subjectByRun': {n: {k: (i.get('subject') or {}).get(k) for k in ['driver', 'model', 'effort', 'reasoningSummary', 'cliVersion', 'imageId']}
                         for n, i in infos.items()},
        'infraPauses': [(x['chainRun'], x['step'], x['round'], x['infra_pauses']) for x in round_rows if x.get('infra_pauses')],
        # record-only (protocol infrastructure.reconciliation, L31): relay-forwarded model requests
        # differ from model turns in the trajectory; read the relay log of these rounds
        'clientRetriesTotal': sum(x.get('client_retries') or 0 for x in round_rows),
        'clientRetriesRoundsWithRelay': sum(1 for x in round_rows if x.get('client_retries') is not None),
        # review 5 §3: rounds whose client-retry waits add up to more than the threshold; record only
        'infraDegradedByArm': {arm: sum(1 for x in round_rows if x.get('arm') == arm and x.get('infra_degraded'))
                               for arm in sorted({x.get('arm') for x in round_rows if x.get('arm')})},
        'infraDegradedRounds': [{'chainRun': x['chainRun'], 'step': x['step'], 'round': x['round'],
                                 'clientRetryWaitSeconds': x.get('client_retry_wait_seconds')}
                                for x in round_rows if x.get('infra_degraded')],
        'firstWaveReasoningSummaryCheck': [
            {'chainRun': x['chainRun'], 'itemsNonEmptySummary': x.get('codex_reasoning_items_nonempty_summary'),
             'pass': (x.get('codex_reasoning_items_nonempty_summary') or 0) >= 1}
            for x in round_rows if x['step'] == 1 and x['round'] == 1 and x.get('driver') == 'codex'
            and str(x['chainRun']).split('/')[-1].split('-')[-2:] in (['A', '1'], ['B', '1'])],
        'reconciliationMismatches': [{'chainRun': x['chainRun'], 'step': x['step'], 'round': x['round'],
                                      'forwarded': x['relay_forwarded'], 'modelTurns': x['model_turns'],
                                      'difference': x['reconcile_difference']}
                                     for x in round_rows if x.get('reconcile_mismatch')],
        'notes': ['step_new_* = rule findings of the final round against the step start; cum_* = against the chain start.',
                  'After a break the step starts from the reference (human code); cum_* then counts against the chain start as usual.',
                  'unknown_rate is empty: plan 5 needs agent-added by-value edges as denominator; the checker report has no such count.',
                  'groupsExcludingMarkedSteps drops steps marked functional_not_passed, build_failed or timeout (plan 9.7 secondary result).']}
    (run / 'SUMMARY.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n')

    def tsv(name, rs):
        if not rs:
            (run / name).write_text('')
            return
        cols = []
        for r in rs:  # union of keys in first-seen order (rows from two drivers may differ)
            cols += [c for c in r if c not in cols]
        fmt = lambda v: '' if v is None else (str(int(v)) if isinstance(v, bool) else str(v))  # noqa: E731
        (run / name).write_text('\t'.join(cols) + '\n' + ''.join('\t'.join(fmt(r.get(c)) for c in cols) + '\n' for r in rs))
    tsv('steps.tsv', rows)
    tsv('groups.tsv', summary['groups'])
    tsv('rounds.tsv', round_rows)
    # formal draft (from bigtask-02): per chain-run x step, the first attempt's status line and nudges
    nudge_cols = ['chainRun', 'arm', 'replicate', 'step', 'nudge_count', 'nudge_ended_by', 'final_status', 'final_status_line',
                  'status_vs_tests', 'status_parse_failures', 'codex_reasoning_items_nonempty_before_nudges',
                  'first_attempt_seconds_all_calls', 'tests_ok']
    summary['nudges'] = [{c: x.get(c) for c in nudge_cols} for x in round_rows if x['round'] == 1]
    tsv('nudges.tsv', summary['nudges'])
    # formal draft (F5, review ruling 19.3): first-round measure-3 rate inputs; the rate itself is computed by the
    # pre-registered analysis, not here
    conv = []
    for (cid, k), rs in sorted(_group_rounds(round_rows).items()):
        first, last = rs[0], rs[-1]
        conv.append({'chainRun': cid, 'arm': first['arm'], 'step': k,
                     'first_round_main_violations': first.get('conv_main_violations'),
                     'first_round_added_lines': first.get('conv_added_lines'),
                     'last_round': last['round'], 'last_round_main_violations': last.get('conv_main_violations'),
                     'last_round_added_lines': last.get('conv_added_lines')})
    summary['conventionsFirstRound'] = conv
    tsv('conventions_first_round.tsv', conv)
    tsv('resources.tsv', summary['resourcesByChainRun'])
    summary['quotaByArm'] = quota_by_arm(summary['resourcesByChainRun'])
    (run / 'SUMMARY.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n')
    tsv('quota_by_arm.tsv', summary['quotaByArm'])
    summary['tokensByChainRun'] = tokens_by_chain_run()
    (run / 'SUMMARY.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n')
    tsv('tokens.tsv', summary['tokensByChainRun'])
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('run')
    ap.add_argument('--human-dir', default=str(HUMAN_DIR))
    ap.add_argument('--also', action='append', default=[], help='combine with another run directory (repeatable); needs --out')
    ap.add_argument('--out', help='output directory for a combined summary (default: the run directory)')
    a = ap.parse_args()
    if a.also and not a.out:
        raise SystemExit('--also needs --out (a combined summary is not written into either run)')
    s = summarize(a.run, a.human_dir, a.also, a.out)
    print(json.dumps({'summary': str(Path(a.out or a.run) / 'SUMMARY.json'), 'rows': len(s['rows']), 'rounds': len(s['rounds']),
                      'breaks': len(s['breaks']), 'humanFiles': len(s['humanReferenceFilesFound']),
                      'reconciliationMismatches': len(s['reconciliationMismatches'])}))
    if s['reconciliationMismatches']:
        import sys
        sys.stderr.write('FLAG (record only): %d round(s) where relay-forwarded model requests differ from model turns '
                         'in the trajectory; see SUMMARY.json reconciliationMismatches\n' % len(s['reconciliationMismatches']))
