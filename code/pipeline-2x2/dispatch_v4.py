"""dispatch_v3.py launching run_one_v4.py (caches deleted at run end); dispatch_v2.py launching run_one_v3.py (export without tar); dispatch.py launching run_one_v2.py (floor infrastructure recognition); a run that ends with status infrastructure
holds the queue like any run that does not end completed.
Dispatcher on the mini: launches run_one.py in plan order, at most limits.concurrency at a time, pauses new launches
while free disk is under limits.diskStopGiB, holds (no new launches) after any run that does not end completed with the
delivery check passed. Writes the marker file (config marker) when it starts and removes it when nothing is running at the
end. control file <paths.work>/dispatch-<plan name>/STOP stops new launches.
usage: nohup python3 -I -B dispatch.py <config.json> <plan.json> [--fake] [--loops N] [--sleep S] &"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'lib'))
sys.path.insert(0, str(HERE / 'drivers' / 'codex'))
sys.path.insert(0, str(HERE))
import gcfg  # noqa: E402
from common import append_jsonl, disk_free_kb, read_json, utcnow, write_json  # noqa: E402


PROCS = {}


def alive(pid, rid):
    if rid in PROCS:
        return PROCS[rid].poll() is None
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    p = subprocess.run(['ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True, timeout=30)
    return rid in p.stdout and 'run_one_v4.py' in p.stdout


class Dispatcher:
    def __init__(self, cfg, plan_path, fake):
        self.cfg, self.fake = cfg, fake
        self.plan_path = Path(plan_path).resolve()
        self.plan = json.loads(self.plan_path.read_text(encoding='utf-8'))
        if self.plan['repo'] != cfg['repo'] or bool(self.plan.get('fake')) != fake:
            raise SystemExit('plan repo %s fake %s does not match config %s --fake %s' % (self.plan['repo'], self.plan.get('fake'), cfg['repo'], fake))
        self.home = Path(cfg['paths']['work']) / ('dispatch-' + self.plan_path.stem)
        self.home.mkdir(parents=True, exist_ok=True)
        self.state_p = self.home / 'STATE.json'
        self.events = self.home / 'events.jsonl'
        self.logs = self.home / 'logs'
        self.logs.mkdir(exist_ok=True)
        self.marker = Path(cfg['marker'])
        self.rows = {r['runId']: r for r in self.plan['rows']}
        self.st = read_json(self.state_p) or {'queue': [r['runId'] for r in self.plan['rows']], 'running': [], 'done': [],
                                               'failed': [], 'held': None, 'paused': False, 'results': {}}

    def event(self, kind, **kw):
        append_jsonl(self.events, {'event': kind, **kw})

    def save(self):
        write_json(self.state_p, self.st)

    def take_marker(self):
        rec = {'by': 'pipeline-generic-2x2-v1/dispatch.py', 'repo': self.cfg['repo'], 'plan': str(self.plan_path),
               'pid': os.getpid(), 'host': os.uname().nodename, 'startedAt': utcnow()}
        old = read_json(self.marker)
        if self.marker.exists():
            if not (isinstance(old, dict) and old.get('plan') == str(self.plan_path) and not self._pid_alive(old.get('pid'))):
                raise SystemExit('marker %s exists and is not a stale marker of this plan: %s' % (self.marker, (old or 'unreadable')))
            self.event('marker_stale_taken', old=old)
        write_json(self.marker, rec)
        self.marker_rec = rec

    def _pid_alive(self, pid):
        try:
            os.kill(int(pid), 0)
            return True
        except (OSError, TypeError, ValueError):
            return False

    def drop_marker(self):
        cur = read_json(self.marker)
        if isinstance(cur, dict) and cur.get('pid') == os.getpid() and cur.get('plan') == str(self.plan_path):
            self.marker.unlink()
            self.event('marker_removed')
        else:
            self.event('marker_not_ours_left', marker=cur)

    def prelaunch_ok(self):
        if self.fake:
            return True, None
        for c in (self.cfg.get('dispatch') or {}).get('preLaunchCommands') or []:
            p = subprocess.run(['bash', '-c', c], capture_output=True, text=True, timeout=110, env={**os.environ, 'PATH': self.cfg['host']['path']})
            if p.returncode != 0:
                return False, '%s -> %d %s' % (c, p.returncode, (p.stdout + p.stderr)[-300:])
        return True, None

    def launch(self, rid):
        cmd = [sys.executable, '-I', '-B', str(HERE / 'run_one_v4.py'), self.cfg['_path'], str(self.plan_path), rid]
        if self.fake:
            cmd.append('--fake')
        cred = (self.cfg.get('dispatch') or {}).get('credential')
        if cred and not self.fake:
            cmd += ['--credential', cred]
        log = open(self.logs / ('%s.log' % rid), 'x')
        p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
                             env={**os.environ, 'PATH': self.cfg['host']['path']})
        log.close()
        PROCS[rid] = p
        return p.pid

    def finish(self, rid):
        res = read_json(gcfg.run_dir(self.cfg, rid) / 'RESULT.json')
        if not res:
            self.st['failed'].append({'rid': rid, 'why': 'no RESULT.json'})
            self.st['held'] = self.st['held'] or 'run %s ended without RESULT.json' % rid
            self.event('run_failed', run=rid, why='no RESULT.json')
            return
        m = res.get('main') or {}
        self.st['results'][rid] = {'status': res['status'], 'main': m, 'why': res.get('why')}
        self.st['done'].append(rid)
        if res['status'] != 'completed' or m.get('deliveryOk') is not True or m.get('checkerOk') is not True:
            self.st['held'] = self.st['held'] or 'run %s: status %s, delivery %s, checker %s' % (rid, res['status'], m.get('deliveryOk'), m.get('checkerOk'))
            self.event('held', why=self.st['held'], result=self.st['results'][rid])
        else:
            self.event('run_done', run=rid, cell=self.rows[rid]['cell'], main=m, done=len(self.st['done']))

    def loop(self, loops, nap):
        L = self.cfg['limits']
        stop_kb = float(L['diskStopGiB']) * 1048576
        hard_kb = float(L['diskHardGiB']) * 1048576 if L.get('diskHardGiB') else None
        disk_path = (self.cfg.get('dispatch') or {}).get('diskPath') or self.cfg['paths']['runsRoot']
        Path(self.cfg['paths']['runsRoot']).mkdir(parents=True, exist_ok=True)
        self.take_marker()
        self.event('start', queue=len(self.st['queue']), running=[c['rid'] for c in self.st['running']], fake=self.fake,
                   concurrency=L['concurrency'], diskStopGiB=L['diskStopGiB'])
        try:
            for i in range(loops):
                keep = []
                for c in self.st['running']:
                    if alive(c['pid'], c['rid']):
                        keep.append(c)
                    else:
                        self.finish(c['rid'])
                self.st['running'] = keep
                kb = disk_free_kb(disk_path)
                if hard_kb and kb < hard_kb and not (self.st['held'] or '').startswith('disk'):
                    for c in keep:
                        cd = gcfg.run_dir(self.cfg, c['rid']) / 'control'
                        cd.mkdir(parents=True, exist_ok=True)
                        (cd / 'STOP').write_text(utcnow() + ' disk under diskHardGiB\n')
                    self.st['held'] = 'disk %d KB under diskHardGiB' % kb
                    self.event('held', why=self.st['held'], stopped=[c['rid'] for c in keep])
                paused = kb < stop_kb
                if paused != self.st['paused']:
                    self.st['paused'] = paused
                    self.event('disk_pause' if paused else 'disk_resume', diskKB=kb)
                if (self.home / 'STOP').exists() and not self.st['held']:
                    self.st['held'] = 'dispatcher STOP file'
                    self.event('held', why=self.st['held'])
                while not self.st['held'] and not paused and self.st['queue'] and len(self.st['running']) < int(L['concurrency']):
                    ok, why = self.prelaunch_ok()
                    if not ok:
                        self.st['held'] = 'pre-launch check: %s' % why
                        self.event('held', why=self.st['held'])
                        break
                    rid = self.st['queue'][0]
                    if gcfg.run_dir(self.cfg, rid).exists():
                        self.st['held'] = 'run dir %s exists' % rid
                        self.event('held', why=self.st['held'])
                        break
                    pid = self.launch(rid)
                    self.st['queue'].pop(0)
                    self.st['running'].append({'rid': rid, 'pid': pid, 'at': utcnow(), 'cell': self.rows[rid]['cell']})
                    self.event('launched', run=rid, pid=pid, cell=self.rows[rid]['cell'], running=len(self.st['running']), diskKB=kb)
                    self.save()
                    time.sleep(int((self.cfg.get('dispatch') or {}).get('staggerSeconds', 20)))
                self.save()
                if not self.st['running'] and (self.st['held'] or not self.st['queue']):
                    self.event('all_finished_or_held', held=self.st['held'], done=len(self.st['done']), queue=len(self.st['queue']))
                    break
                time.sleep(nap)
        finally:
            self.save()
            if not self.st['running']:
                self.drop_marker()
            self.event('end', done=len(self.st['done']), queue=len(self.st['queue']), running=[c['rid'] for c in self.st['running']],
                       held=self.st['held'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('config')
    ap.add_argument('plan')
    ap.add_argument('--fake', action='store_true')
    ap.add_argument('--loops', type=int, default=100000)
    ap.add_argument('--sleep', type=int, default=30)
    a = ap.parse_args()
    cfg = gcfg.load(a.config)
    import run_one_v4 as run_one
    probs = gcfg.problems(cfg, strict=False) + ['pending %s' % k for k in run_one.pending_for_run(cfg, a.fake)]
    if probs:
        raise SystemExit('config not ready:\n  ' + '\n  '.join(probs))
    if not (Path(cfg['paths']['stateCache']) / 'STATES.json').exists():
        raise SystemExit('no STATES.json: run prepare_states.py first')
    Dispatcher(cfg, a.plan, a.fake).loop(a.loops, a.sleep)


if __name__ == '__main__':
    main()
