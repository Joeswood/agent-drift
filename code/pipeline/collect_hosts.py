"""v3-32 (review item 142 (2)(b)): merge the per-host run directories of one round into one analysis view, and report
by host. Read only on the host run directories: the sha256 of every file it reads is taken before and after, and it
stops if any changed. The view is a new directory:

  <view>/PLAN.json           every host's PLAN.json rows, each with host (the order: hosts as given, then run order)
  <view>/<chain-run id>      symlink to <host run dir>/<chain-run id> (so cost_summary.py and other readers work)
  <view>/COLLECT.json        hosts, run dirs, RUN.json sha256, assignment check, fingerprint comparison (hostenv.compare),
                             inputs read (sha256), byHost summary
  <view>/by_host.tsv         one row per host

byHost (per host, from ROUND.json / STEP.json / events.jsonl):
  chainSteps, rounds; wallLimitHits (rounds whose subject call hit the wall limit, call.timed_out) and steps with
  marks.timeout, hit rate per chain-step; quotaPauses (ROUND.json quotaPauses entries), quotaWaitSeconds, rounds with a
  quota pause; infraPauses, infraWaitSeconds; secondsPerChainStep (STEP.json cost.stepWallSeconds: mean, median, max);
  startupRetries (ROUND.json startupRetries.count, infrastructure).

Usage: python3 -I -B collect_hosts.py --view <new dir> <host run dir> [<host run dir> ...]
"""
import argparse
import datetime
import hashlib
import json
import statistics
import sys
from pathlib import Path

PIPE = Path(__file__).resolve().parent
sys.path.insert(0, str(PIPE))
import hostenv  # noqa: E402

MAX_STEPS = 2000
MAX_ROUNDS = 100000


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Reader:
    """Reads JSON files and remembers their sha256 (checked again at the end)."""
    def __init__(self):
        self.seen = {}

    def json(self, p):
        b = Path(p).read_bytes()
        self.seen[str(p)] = hashlib.sha256(b).hexdigest()
        return json.loads(b)

    def changed(self):
        return [p for p, h in self.seen.items() if not Path(p).exists() or sha(p) != h]


def host_summary(rd, plan, rd_reader):
    steps, rounds = [], []
    n = 0
    for cr in plan:
        crd = rd / cr['id']
        if not crd.is_dir():
            continue
        for sd in sorted(crd.glob('step-*'), key=lambda p: int(p.name.split('-')[1])):
            if not (sd / 'STEP.json').exists():
                continue
            S = rd_reader.json(sd / 'STEP.json')
            steps.append(S)
            for f in sorted(sd.glob('round-*/ROUND.json')):
                n += 1
                if n > MAX_ROUNDS:
                    raise SystemExit('too many rounds in %s' % rd)
                rounds.append(rd_reader.json(f))
            if len(steps) > MAX_STEPS:
                raise SystemExit('too many steps in %s' % rd)
    secs = [((S.get('cost') or {}).get('stepWallSeconds')) for S in steps]
    secs = [x for x in secs if isinstance(x, (int, float))]
    hits = sum(1 for R in rounds if (R.get('call') or {}).get('timed_out'))
    step_hits = sum(1 for S in steps if (S.get('marks') or {}).get('timeout'))
    return {'chainRuns': len({S.get('chainRun') for S in steps}), 'chainSteps': len(steps), 'rounds': len(rounds),
            'wallLimitHitRounds': hits, 'wallLimitHitSteps': step_hits,
            'wallLimitHitRatePerChainStep': round(step_hits / len(steps), 4) if steps else None,
            'quotaPauses': sum(len(R.get('quotaPauses') or []) for R in rounds),
            'roundsWithQuotaPause': sum(1 for R in rounds if R.get('quotaPaused')),
            'quotaWaitSeconds': round(sum(R.get('quotaWaitSeconds') or 0 for R in rounds), 1),
            'infraPauses': sum(len(R.get('infraPauses') or []) for R in rounds),
            'infraWaitSeconds': round(sum(R.get('infraWaitSeconds') or 0 for R in rounds), 1),
            'startupRetries': sum((R.get('startupRetries') or {}).get('count') or 0 for R in rounds),
            'secondsPerChainStep': {'n': len(secs), 'mean': round(statistics.mean(secs), 1) if secs else None,
                                    'median': round(statistics.median(secs), 1) if secs else None,
                                    'max': round(max(secs), 1) if secs else None}}


def collect(view, run_dirs):
    view = Path(view)
    if view.exists():
        raise SystemExit('%s exists; a view is never overwritten' % view)
    rdr = Reader()
    hosts, plan_all, problems = [], [], []
    for rd in [Path(x).resolve() for x in run_dirs]:
        R = rdr.json(rd / 'RUN.json')
        plan = rdr.json(rd / 'PLAN.json')
        hid = R.get('hostId')
        if not hid:
            problems.append('%s: RUN.json has no hostId' % rd)
        hosts.append({'hostId': hid, 'runDir': str(rd), 'runJsonSha256': rdr.seen[str(rd / 'RUN.json')],
                      'planSha256': rdr.seen[str(rd / 'PLAN.json')], 'assignment': R.get('assignment'),
                      'host': R.get('host'), 'plan': plan, 'R': R})
        plan_all += [{**c, 'host': c.get('host', hid), 'hostRunDir': str(rd)} for c in plan]
    ids = [c['id'] for c in plan_all]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    if dup:
        raise SystemExit('chain-run ids on more than one host: %s' % dup)
    hids = [h['hostId'] for h in hosts]
    if len(set(hids)) != len(hids):
        problems.append('host ids not distinct: %s' % hids)
    asg_shas = {(h['assignment'] or {}).get('sha256') for h in hosts}
    asg_check = {'sameFile': len(asg_shas) == 1 and None not in asg_shas, 'sha256': sorted(x for x in asg_shas if x)}
    for h in hosts:
        a = h['assignment'] or {}
        if a.get('chainRunsThisHost') != [c['id'] for c in h['plan']]:
            problems.append('%s: PLAN.json is not its assignment part' % h['hostId'])
    if hosts and hosts[0]['assignment']:
        every = [x for h in hosts for x in (h['assignment'] or {}).get('chainRunsThisHost') or []]
        total = sum(sum(v.values()) for v in (hosts[0]['assignment'].get('byHostArm') or {}).values())
        asg_check['everyChainRunOnce'] = len(every) == len(set(every)) == total
        if not asg_check['everyChainRunOnce']:
            problems.append('collected chain-runs (%d) are not the assignment total (%d) once each' % (len(every), total))
        asg_check['hostsInAssignment'] = sorted(hosts[0]['assignment'].get('hosts') or [])
        asg_check['allHostsCollected'] = sorted(hids) == asg_check['hostsInAssignment']
        if not asg_check['allHostsCollected']:
            problems.append('collected hosts %s != assignment hosts %s' % (sorted(hids), asg_check['hostsInAssignment']))
    if not asg_check['sameFile']:
        problems.append('hosts did not run the same assignment file')
    fp = []
    for h in hosts[1:]:
        if hosts[0]['host'] and h['host']:
            c = hostenv.compare(hosts[0]['host'], h['host'])
            fp.append({'a': hosts[0]['hostId'], 'b': h['hostId'], **c})
            if not c['match']:
                problems.append('environment fingerprints differ: %s vs %s (%d fields)' % (hosts[0]['hostId'], h['hostId'],
                                                                                         len(c['differences'])))
    by_host = {h['hostId']: host_summary(Path(h['runDir']), h['plan'], rdr) for h in hosts}
    changed = rdr.changed()
    if changed:
        raise SystemExit('host run files changed while collecting: %s' % changed[:5])
    view.mkdir(parents=True)
    for c in plan_all:
        src = Path(c['hostRunDir']) / c['id']
        if src.is_dir():
            (view / c['id']).symlink_to(src, target_is_directory=True)
    (view / 'PLAN.json').write_text(json.dumps([{k: v for k, v in c.items() if k != 'hostRunDir'} for c in plan_all],
                                               indent=1) + '\n')
    out = {'schema': 'host-collect/1', 'createdAt': datetime.datetime.now(datetime.timezone.utc).isoformat(),
           'hosts': [{k: h[k] for k in ('hostId', 'runDir', 'runJsonSha256', 'planSha256')} for h in hosts],
           'assignmentCheck': asg_check, 'fingerprintComparison': fp, 'byHost': by_host,
           'inputsRead': len(rdr.seen), 'inputsSha256': hashlib.sha256(json.dumps(sorted(rdr.seen.items())).encode()).hexdigest(),
           'inputsUnchanged': True, 'problems': problems,
           'notes': {'hostIsCovariate': 'review item 142 (b): host is recorded as a covariate, not part of the tests',
                     'view': 'symlinks + merged PLAN.json; host run directories are not written'}}
    (view / 'COLLECT.json').write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n')
    keys = ['chainRuns', 'chainSteps', 'rounds', 'wallLimitHitRounds', 'wallLimitHitSteps', 'wallLimitHitRatePerChainStep',
            'quotaPauses', 'roundsWithQuotaPause', 'quotaWaitSeconds', 'infraPauses', 'infraWaitSeconds', 'startupRetries']
    rows = ['\t'.join(['host'] + keys + ['secondsPerChainStepMean', 'secondsPerChainStepMedian', 'secondsPerChainStepMax'])]
    for hid, s in by_host.items():
        rows.append('\t'.join([str(hid)] + [str(s[k]) for k in keys] + [str(s['secondsPerChainStep'][x]) for x in ('mean', 'median', 'max')]))
    (view / 'by_host.tsv').write_text('\n'.join(rows) + '\n')
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--view', required=True)
    ap.add_argument('runs', nargs='+')
    a = ap.parse_args(argv)
    out = collect(a.view, a.runs)
    print(json.dumps({'view': a.view, 'byHost': out['byHost'], 'problems': out['problems']}, ensure_ascii=False))
    return 1 if out['problems'] else 0


if __name__ == '__main__':
    sys.exit(main())
