"""Unattended Pool-managed dispatcher for Plan 4 (Checkmate ShareLink Anchor3, 40 runs).
Runs directly on Mac mini (via nohup) so SSH drops never interrupt it.
Features to prevent past stop-and-wait failures:
  1. Uses ~/mini-pool/bin/pool acquire/release (maxConcurrent=null, memGiB=2.0, diskGiB=1.5, heavy=0, codex=1)
     to automatically fill Mac mini (~6 concurrent runs) while honoring memory & disk safety lines.
  2. Automatically prepares each run's isolated sourceDir copy on demand before launching.
  3. Automatically retries transient infra/OOM failures up to 2 times in-place (archiving failed dir to _retry).
  4. Automatically backs off (exponentially, 60s -> 600s) on Codex 429 rate-limit signals without aborting.
  5. Cleans up per-run sourceDir copy after completion to keep Mac mini disk free > 20 GiB.

Usage (on Mac mini):
  nohup /opt/homebrew/bin/python3 -I -B dispatch_anchor3_pool.v1.py [--max-workers 6] [--dry-check] &
"""
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

EXP = Path('<EXPERIMENT_ROOT>')
NR = EXP / 'next-round'
AN = NR / 'anchor-checkmate-2026-11-29'
PLAN_FILE = AN / 'PLAN_ANCHOR3.v1.json'
STATE_FILE = AN / 'dispatch_state_anchor3.v1.json'
EVENTS_FILE = AN / 'dispatch_events_anchor3.v1.jsonl'
STOP_FILE = AN / 'STOP'
POOL_BIN = Path.home() / 'mini-pool' / 'bin' / 'pool'
PY = '/opt/homebrew/bin/python3'
RUNS_DIR = EXP / 'chain7-2026-10' / 'runs'
R4_PILOT = NR / 'custom-tasks-2026-11-14' / 'units-v1' / 'v5' / 'run4' / 'pilot_nofreeze_c5.v1.py'
CRED = Path.home() / '.codex' / 'auth.json'
LOCKD = RUNS_DIR / '_heavy-locks'

MAX_RETRIES = 2


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def log_event(kind, **kw):
    row = {'at': now(), 'event': kind, **kw}
    with open(EVENTS_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')


def is_completed(run_id):
    res_p = RUNS_DIR / run_id / 'RESULTS.json'
    if not res_p.is_file():
        return False
    try:
        c = (json.loads(res_p.read_text()).get('chainRuns') or [{}])[0]
        return c.get('status') == 'completed' and c.get('stoppedAfterStep') == 13
    except Exception:
        return False


def has_rate_limit(run_id):
    ev = RUNS_DIR / run_id / 'events.jsonl'
    if not ev.is_file():
        return False
    txt = ev.read_text(errors='replace')
    return ('429' in txt and 'rate' in txt.lower()) or 'quota_pause' in txt


def acquire_pool(run_id, work_dir):
    tdir = AN / 'tickets'
    tdir.mkdir(parents=True, exist_ok=True)
    tpath = tdir / f'{run_id}.json'
    ticket = {
        'exp': 'anchor3-checkmate',
        'unit': run_id,
        'kind': 'run',
        'phase': 'whole',
        'need': {'memGiB': 2.0, 'diskGiB': 1.5, 'heavy': 0, 'codex': 1},
        'pid': os.getpid(),
        'ttlSec': 3600,
        'workDir': str(work_dir),
    }
    tpath.write_text(json.dumps(ticket, indent=1) + '\n')
    p = subprocess.run(
        [str(POOL_BIN), 'acquire', str(tpath), '--wait', '7200'],
        capture_output=True, text=True, timeout=7300
    )
    if p.returncode != 0:
        raise RuntimeError(f'pool acquire failed ({p.returncode}): {p.stderr.strip()}')
    return json.loads(p.stdout)['lease']


def release_pool(lease_id, result='ok'):
    subprocess.run(
        [str(POOL_BIN), 'release', lease_id, '--result', result],
        capture_output=True, text=True, timeout=60
    )


def prepare_source_copy(row):
    src_origin = EXP / row['originDir']
    src_copy = EXP / row['sourceDir']
    if src_copy.exists():
        shutil.rmtree(src_copy)
    src_copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src_origin, src_copy)
    return src_copy


def write_runspec(row, slot_idx):
    spec_dir = AN / 'spec'
    spec_dir.mkdir(parents=True, exist_ok=True)
    spec = spec_dir / f"RUNSPEC-{row['runId']}.json"
    lock = str(LOCKD / f'slot-anchor-{slot_idx}.lock')
    LOCKD.mkdir(parents=True, exist_ok=True)
    obj = {
        'schema': 'anchor3-runspec/1',
        'noFreeze': True,
        'purpose': 'small_pilot_dev',
        'chain': 'c9',
        'chainRuns': [row['chainRun']],
        'concurrency': 1,
        'stopPoint': {
            'kind': 'after_step',
            'step': row['stopStep'],
            'note': f"Plan 4 Anchor3 cell {row['cell']}: step 13 forked from {row['originDir']}"
        },
        'driver': 'codex',
        'granularity': '7step',
        'outDir': 'runs/' + row['runId'],
        'heavyLock': lock,
        'model': 'luna',
        'slot': f'mini-pool-{slot_idx}',
        'host': 'mini',
        'tree': row['tree'],
        'arm': row['cell'],
        'group': '② one written sentence R (start S3 = T1 commit b0629e1c)',
        'groupNumber': 2,
        'index': row['pos'],
        'planPos': row['pos'],
        'block': row['round'],
        'sourceRun': row['originDir'],
        'sourceDir': row['sourceDir'],
        'cp2AfterChainRuns': None,
        'assignmentSha256': None,
        'ownerName': '',
        'ownerQuotes': ['owner approved Plan 4 Anchor3 (WX0 vs WXA3, 40 runs, Pool-managed)'],
        'data': 'Plan 4 Anchor3 (WX0 vs WXA3)',
        'launchGateHost': {'swapUsedMBMax': None},
    }
    spec.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + '\n')
    return spec


def run_one(row, worker_idx):
    rid = row['runId']
    if is_completed(rid):
        log_event('skip_done', runId=rid, cell=row['cell'])
        return {'runId': rid, 'status': 'already_done'}

    for attempt in range(1, MAX_RETRIES + 2):
        if STOP_FILE.exists():
            log_event('stop_file_seen', runId=rid)
            return {'runId': rid, 'status': 'stopped'}

        out_dir = RUNS_DIR / rid
        if out_dir.exists() and not is_completed(rid):
            retry_dir = AN / 'retries' / f'{rid}-attempt{attempt - 1}-{int(time.time())}'
            retry_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(out_dir), str(retry_dir))
            log_event('archived_failed_attempt', runId=rid, attempt=attempt - 1, movedTo=str(retry_dir))

        lease = acquire_pool(rid, out_dir)
        log_event('lease_acquired', runId=rid, cell=row['cell'], lease=lease, attempt=attempt)
        src_copy = None
        status = 'fail'
        try:
            src_copy = prepare_source_copy(row)
            spec = write_runspec(row, worker_idx)
            tree = EXP / row['tree']
            log_dir = AN / 'logs-run'
            log_dir.mkdir(parents=True, exist_ok=True)
            log_f = log_dir / f'run-{rid}-a{attempt}.log'
            hp = subprocess.run([str(NR / 'hosts-v4' / 'host_path.sh'), 'mini'], capture_output=True, text=True, check=True).stdout.strip()
            env = dict(os.environ, PATH=hp)
            cmd = [
                PY, '-I', '-B', str(R4_PILOT), str(tree), 'pilot',
                '--chain', 'c9', '--authorization', str(spec),
                '--out', str(out_dir), '--credential', str(CRED),
                '--recover-from', str(src_copy),
                '--recover-chain-run', row['chainRun'],
                '--recover-step', '13',
                '--recovery-class', 'infrastructure',
                '--recovery-fix', f"Plan 4 Anchor3 cell {row['cell']}: step 13 forked from {row['originDir']}",
            ]
            with open(log_f, 'w', encoding='utf-8') as lf:
                proc = subprocess.run(cmd, cwd=str(tree), env=env, stdout=lf, stderr=subprocess.STDOUT, timeout=3600)
            if is_completed(rid):
                status = 'ok'
                log_event('run_completed', runId=rid, cell=row['cell'], attempt=attempt, rc=proc.returncode)
                return {'runId': rid, 'status': 'completed', 'attempt': attempt}
            if has_rate_limit(rid):
                backoff = min(600, 60 * (2 ** (attempt - 1)))
                log_event('rate_limit_backoff', runId=rid, attempt=attempt, sleepSec=backoff)
                time.sleep(backoff)
            else:
                log_event('run_incomplete_retry', runId=rid, attempt=attempt, rc=proc.returncode)
        except Exception as e:
            log_event('run_exception', runId=rid, attempt=attempt, error=str(e)[:200])
        finally:
            if src_copy and src_copy.exists():
                shutil.rmtree(src_copy, ignore_errors=True)
            release_pool(lease, result=status)

    log_event('run_exhausted', runId=rid, cell=row['cell'])
    return {'runId': rid, 'status': 'failed_exhausted'}


def main():
    max_workers = 6
    if '--max-workers' in sys.argv:
        max_workers = int(sys.argv[sys.argv.index('--max-workers') + 1])
    plan = json.loads(PLAN_FILE.read_text())
    if '--dry-check' in sys.argv:
        print(json.dumps({
            'plan': str(PLAN_FILE),
            'runs': len(plan['rows']),
            'poolBinExists': POOL_BIN.exists(),
            'credExists': CRED.exists(),
            'r4PilotExists': R4_PILOT.exists(),
            'maxWorkers': max_workers,
        }, indent=2))
        return

    log_event('dispatch_start', total=len(plan['rows']), maxWorkers=max_workers)
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(run_one, row, (i % max_workers) + 1): row['runId'] for i, row in enumerate(plan['rows'])}
        for fut in concurrent.futures.as_completed(futs):
            results.append(fut.result())
            STATE_FILE.write_text(json.dumps({'updated': now(), 'done': len(results), 'total': len(plan['rows']), 'results': results}, indent=1))
    log_event('dispatch_end', total=len(plan['rows']), completed=sum(1 for r in results if r['status'] in ('completed', 'already_done')))


if __name__ == '__main__':
    main()
