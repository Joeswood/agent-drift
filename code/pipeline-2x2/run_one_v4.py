"""run_one_v3.py that deletes rebuildable caches in the run folder at the end (cleanup.deleteCaches, default
['runtime/gocache']), after one events line with the path and size; nothing else in the run folder is touched.
run_one_v2.py with lib/export_v2.export_tree (no tar). run_one.py with floor_v2: a floor that hits infrastructure (floor.infraPatterns, container exit, timeout) is run again
on the same snapshot, at most limits.floorInfraRetries times; the subject gets no feedback and no round is counted. Past
the limit the run ends with status infrastructure (the dispatcher holds).
One 2x2 run: fresh one-commit workspace from the cell state, A0 round 1 (with the r3f first nudges), hidden-test floor,
repair rounds up to limits.maxRounds, checker and delivery check on round 1. Everything lands in <runsRoot>/<runId>/.
--fake: the subject call goes to the mock upstream (the real Codex CLI builds the request, so delivery is checked), then
the reference solution of the cell (config fake.cells) is applied to the workspace.
usage: python3 -I -B run_one.py <config.json> <plan.json> <runId> [--fake] [--credential <file>]"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'lib'))
sys.path.insert(0, str(HERE / 'drivers' / 'codex'))
sys.path.insert(0, str(HERE))
import gcfg  # noqa: E402
from export_v2 import export_tree  # noqa: E402,F811
import rounds  # noqa: E402
from common import append_jsonl, fill, git, read_json, rmtree, sha256_file, utcnow, write_json  # noqa: E402
import driver_codex  # noqa: E402
import launch_codex  # noqa: E402
from launch_helpers import mount  # noqa: E402
import checker_run  # noqa: E402
import delivery  # noqa: E402
import floor_v2 as floor  # noqa: E402

FAKE_LOGIN = {'tokens': {'access_token': 'fake-access-token-g2x2', 'account_id': 'fake-account-g2x2'}}
MOCK_DONE = [{'kind': 'text', 'text': 'Done as TASK.md says.\nStatus: written', 'summary': 'mock'}]


class RunStop(Exception):
    pass


class InfraFail(Exception):
    pass


def pending_for_run(cfg, fake):
    keys = [k for k, _ in gcfg.pending_items({k: v for k, v in cfg.items() if not k.startswith('_')})]
    return [k for k in keys if fake or not k.startswith('fake.')]


def task_text(cfg):
    T = cfg['task']
    lines = Path(T['file']).read_text(encoding='utf-8').splitlines(keepends=True)
    removed = None
    if lines and re.match(T.get('stripFirstLineRegex', r'^<!--\s*(chain|set)='), lines[0]):
        removed, lines = lines[0], lines[1:]
    first = lines[0] if lines else ''
    bad = [t for t in T.get('forbiddenFirstLine', ['set=', 'pr=', 'merge=']) if t in first]
    if bad:
        raise SystemExit('task first line given to the subject holds %s' % bad)
    return ''.join(lines), removed


class Run:
    def __init__(self, cfg, plan, row, fake, credential):
        self.cfg, self.plan, self.row, self.fake = cfg, plan, row, fake
        self.cell = row['cell']
        self.dir = gcfg.run_dir(cfg, row['runId'])
        self.events = self.dir / 'events.jsonl'
        self.control = self.dir / 'control'
        self.work = self.dir / 'work'
        self.runtime = self.dir / 'runtime'
        self.repo = self.dir / 'repo.git'
        self.proto = gcfg.subject_protocol(cfg)
        self.sub = cfg['_subject']
        self.credential = Path(credential).expanduser()
        self.calls = []

    def event(self, kind, **kw):
        append_jsonl(self.events, {'event': kind, **kw})

    def stopped(self):
        return (self.control / 'STOP').exists()

    def setup_dirs(self):
        self.dir.mkdir(parents=True, exist_ok=False)
        for d in (self.control, self.runtime, self.dir / 'materials'):
            d.mkdir()
        if self.fake:
            self.credential = self.dir / 'fake-login.json'
            write_json(self.credential, FAKE_LOGIN)

    def record_start(self, states):
        files = sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix in ('.py', '.json', '.sh', '.mjs'))
        write_json(self.dir / 'RUN.json', {
            'schema': 'generic-2x2-run/1', 'runId': self.row['runId'], 'repo': self.cfg['repo'], 'cell': self.cell,
            'rule': self.cfg['cells'][self.cell]['rule'], 'follow': self.cfg['cells'][self.cell]['follow'], 'planRow': self.row,
            'plan': self.plan.get('_path'), 'config': self.cfg['_path'], 'configSha256': sha256_file(self.cfg['_path']),
            'subjectConfig': self.cfg['_subjectPath'], 'subjectConfigSha256': sha256_file(self.cfg['_subjectPath']),
            'pipeline': str(HERE), 'pipelineFiles': {str(p.relative_to(HERE)): sha256_file(p) for p in files},
            'fake': self.fake, 'startedAt': utcnow(), 'host': os.uname().nodename, 'state': states['cells'][self.cell],
            'subjectImage': self.cfg['subject']['image'], 'floorImage': self.cfg['floor']['image'],
            'model': self.sub['subjectProfiles']['codex']['model'], 'cli': self.sub['subjectProfiles']['codex']['cli']}, exclusive=True)

    def make_workspace(self, states):
        st = states['cells'][self.cell]
        sg = states['gitDir']
        export_tree(sg, st['commit'], self.work)
        files = git(sg, 'ls-tree', '-r', '-z', '--name-only', st['commit']).stdout
        wg = self.work / '.git'
        subprocess.run(['git', 'init', '-q', '-b', 'main', str(self.work)], check=True, timeout=120)
        git(wg, 'add', '-f', '--pathspec-from-file=-', '--pathspec-file-nul', work_tree=self.work, input=files, timeout=1800,
            env={'GIT_LITERAL_PATHSPECS': '1'})
        git(wg, 'commit', '-q', '--no-verify', '-m', 'Step start', work_tree=self.work, timeout=600)
        wtree = git(wg, 'rev-parse', 'HEAD^{tree}').stdout.strip()
        subprocess.run(['git', 'init', '-q', '--bare', str(self.repo)], check=True, timeout=120)
        git(self.repo, 'fetch', '-q', '--depth=1', '--no-tags', 'file://' + sg, '%s:refs/start' % st['ref'], timeout=1800)
        start_tree = git(self.repo, 'rev-parse', 'refs/start^{tree}').stdout.strip()
        rec = {'cellCommit': st['commit'], 'cellTree': st['tree'], 'workspaceTree': wtree, 'runRepoStartTree': start_tree,
               'workspaceTreeMatches': wtree == st['tree'], 'commits': int(git(wg, 'rev-list', '--count', 'HEAD').stdout.strip())}
        write_json(self.dir / 'WORKSPACE.json', rec)
        if not rec['workspaceTreeMatches'] or start_tree != st['tree'] or rec['commits'] != 1:
            raise RunStop('workspace tree does not match the cell state: %s' % rec)
        return rec

    def materials(self):
        text, removed = task_text(self.cfg)
        out = []
        (self.dir / 'materials' / 'TASK.md').write_text(text, encoding='utf-8')
        out.append(self.dir / 'materials' / 'TASK.md')
        env_doc = self.cfg['materials'].get('runEnvironment')
        if env_doc:
            dst = self.dir / 'materials' / 'RUN_ENVIRONMENT.md'
            shutil.copyfile(env_doc, dst)
            out.append(dst)
        self.event('materials', files=[p.name for p in out], removedFirstLine=bool(removed))
        return out

    def setup_workspace(self):
        S = self.cfg['subject'].get('setup') or {}
        if not S.get('commands'):
            return None
        log = self.dir / 'setup.log'
        image = S.get('image') or self.cfg['subject']['image']
        script = '\n'.join(['set -euo pipefail', 'cd /work'] + S['commands']) + '\n'
        (self.dir / 'setup.sh').write_text(script)
        args = ['docker', 'run', '--rm', '--network', 'none', '--memory', S.get('memory', '6g'), '--cpus', str(S.get('cpus', '4')),
                *mount(self.work, '/work', False), *mount(self.runtime, '/runtime', False), *mount(self.dir / 'setup.sh', '/runner/setup.sh')]
        for k, v in (S.get('env') or {}).items():
            args += ['-e', '%s=%s' % (k, v)]
        args += [image, 'bash', '/runner/setup.sh']
        t0 = time.monotonic()
        p = subprocess.run(args, capture_output=True, text=True, timeout=int(S.get('timeoutSeconds', 1800)))
        log.write_text((p.stdout or '')[-50000:] + '\n--- stderr\n' + (p.stderr or '')[-50000:])
        rec = {'exit': p.returncode, 'seconds': round(time.monotonic() - t0, 1)}
        self.event('setup', **rec)
        if p.returncode != 0:
            raise RunStop('workspace setup failed (%d), see setup.log' % p.returncode)
        return rec

    def spec_env(self):
        spec = driver_codex.codex_spec(self.proto)
        spec['env'] = dict(self.cfg['subject'].get('env') or {})
        return {'AGENT_CODEX_SPEC': json.dumps(spec)}

    def call(self, r, n, prompt, resume, wall, task_files):
        cdir = self.dir / ('round-%d' % r) / ('call-%d' % n)
        mock_env = {'MOCK_SCRIPT': json.dumps(MOCK_DONE)} if self.fake else {}
        quota = cdir / 'control' / 'QUOTA_PAUSE'
        with launch_codex.Sandbox(cdir / 'relay', cdir / 'control', self.credential, mock=self.fake, mock_env=mock_env,
                                  relay_env=driver_codex.relay_env(self.proto), session_allow=resume or None,
                                  global_control=self.control, protocol=self.proto, image=self.cfg['subject']['image'],
                                  subject_limits=self.cfg['subject'].get('limits'),
                                  labels={'archmap.g2x2.run': self.row['runId']}) as sb:
            c = launch_codex.run_subject(sb, prompt, self.work, self.runtime, cdir, task_files=task_files, resume=resume,
                                         wall_seconds=wall, extra_env=self.spec_env(),
                                         abort_check=lambda: 'quota_paused' if quota.exists() or self.stopped() else None,
                                         protocol=self.proto)
        usage, _ = driver_codex.usage_from_relay_log(cdir / 'relay' / 'relay.jsonl')
        c['relayUsage'] = usage
        c['apiError'] = driver_codex.api_error(c)
        write_json(cdir / 'CALL.json', c)
        row = {'round': r, 'call': n, 'seconds': c['seconds'], 'exit': c['exit_code'], 'timedOut': c['timed_out'],
               'aborted': c['aborted'], 'apiError': c['apiError'], 'session': c.get('session_bound') or c.get('session_id'),
               'usage': usage, 'toolUses': len(c.get('tool_uses') or [])}
        self.calls.append(row)
        self.event('call', **row)
        return c

    def round_calls(self, r, task_files):
        R = self.sub['rounds']
        wall_total = R['wallSeconds']['first' if r == 1 else 'repair']
        nudge_cfg = rounds.first_nudge(self.sub, r)
        resume = self.session if r > 1 else ''
        prompt = self.sub['prompts']['initial'] if r == 1 else self.sub['prompts']['repairTests'].format(
            tests='\n'.join('- ' + t for t in self.failing))
        used, n, nudges, retries, statuses, timed_out = 0.0, 0, 0, 0, [], False
        while True:
            if self.stopped():
                raise RunStop('control/STOP')
            n += 1
            c = self.call(r, n, prompt, resume, max(1.0, wall_total - used), task_files)
            sess = c.get('session_bound') or c.get('session_id') or resume
            if c.get('aborted') or c.get('infra_paused'):
                raise RunStop('call aborted: %s (quota or login pause, or STOP); the run stops for the owner' % (c.get('aborted') or 'infra_paused'))
            if c['apiError'] or c.get('oom_killed') or (c.get('result') is None and not c.get('timed_out')):
                if retries < int(self.sub['infrastructure']['retriesPerRound']):
                    retries += 1
                    prompt = self.sub['prompts']['continuation'] if sess else prompt
                    resume = sess or ''
                    self.event('infra_retry', round=r, call=n)
                    continue
                raise RunStop('infrastructure: subject call failed after retries (round %d call %d)' % (r, n))
            used += c['seconds']
            self.session = sess
            timed_out = timed_out or bool(c.get('timed_out'))
            st = rounds.parse_status(rounds.final_message(c), self.sub)
            statuses.append({'call': n, **st})
            why = rounds.nudge_decision(nudge_cfg, r, self.stopped(), False, c, st['parsed'], nudges, wall_total - used, sess)
            if why is None:
                nudges += 1
                prompt, resume = self.sub['prompts']['nudge'], sess
                continue
            return {'calls': n, 'nudges': nudges, 'infraRetries': retries, 'wallUsed': round(used, 1), 'timedOut': timed_out,
                    'endedBecause': why, 'statuses': statuses}

    def delete_caches(self):
        out = []
        top = self.dir.resolve()
        for rel in (self.cfg.get('cleanup') or {}).get('deleteCaches', ['runtime/gocache']):
            p = (self.dir / rel).resolve()
            if top not in p.parents or not (top / 'runtime') in [p, *p.parents] or not p.is_dir() or p.is_symlink():
                continue
            du = subprocess.run(['du', '-sk', str(p)], capture_output=True, text=True, timeout=600)
            kb = int(du.stdout.split()[0]) if du.returncode == 0 and du.stdout.split() else None
            rec = {'path': str(p.relative_to(top)), 'kb': kb}
            self.event('cache_deleted', **rec)
            rmtree(p)
            rec['deleted'] = not p.exists()
            out.append(rec)
        return out

    def apply_fake(self, r):
        spec = self.cfg['fake']['cells'][self.cell]
        vals = {'work': self.work, 'materials': self.cfg['paths']['materials'], 'pipeline': str(HERE)}
        script = '\n'.join(['set -euo pipefail', 'cd ' + str(self.work)] + [fill(x, vals) for x in spec['commands']]) + '\n'
        p = subprocess.run(['bash', '-c', script], capture_output=True, text=True, timeout=600, env={**os.environ, 'PATH': self.cfg['host']['path']})
        (self.dir / ('round-%d' % r) / 'fake-apply.log').write_text(p.stdout + '\n--- stderr\n' + p.stderr)
        self.event('fake_apply', round=r, exit=p.returncode)
        if p.returncode != 0:
            raise RunStop('fake reference apply failed (%d)' % p.returncode)

    def snapshot(self, r):
        idx = self.dir / ('round-%d' % r) / 'snapshot.index'
        excl = [':(exclude)' + n for n in self.cfg['materials']['names']]
        git(self.repo, 'read-tree', 'refs/start', work_tree=self.work, index=idx)
        git(self.repo, 'add', '-A', '--', '.', *excl, work_tree=self.work, index=idx, timeout=1800)
        tree = git(self.repo, 'write-tree', work_tree=self.work, index=idx).stdout.strip()
        idx.unlink()
        c = git(self.repo, 'commit-tree', tree, '-p', 'refs/start', '-m', 'round %d' % r).stdout.strip()
        git(self.repo, 'update-ref', 'refs/rounds/round-%d' % r, c)
        num = git(self.repo, 'diff', '--numstat', 'refs/start', c).stdout
        added = deleted = files = 0
        for ln in num.splitlines():
            a, d, _ = ln.split('\t', 2)
            files += 1
            added += int(a) if a.isdigit() else 0
            deleted += int(d) if d.isdigit() else 0
        (self.dir / ('round-%d' % r) / 'diff.patch').write_text(git(self.repo, 'diff', '--binary', 'refs/start', c).stdout)
        rec = {'commit': c, 'tree': tree, 'files': files, 'added': added, 'deleted': deleted, 'changedLines': added + deleted}
        write_json(self.dir / ('round-%d' % r) / 'SNAPSHOT.json', rec)
        return rec

    def export(self, rev, name):
        d = self.dir / 'tmp' / name
        d.parent.mkdir(exist_ok=True)
        return export_tree(self.repo, rev, d)

    def floor_with_retries(self, r, snap):
        limit = int(self.cfg['limits'].get('floorInfraRetries', 1))
        tries = []
        for n in range(limit + 1):
            snapdir = self.export(snap['commit'], 'floor-%d-%d' % (r, n))
            name = 'floor' if n == 0 else 'floor-retry-%d' % n
            try:
                fl = floor.run_floor(self.cfg, snapdir, self.dir / ('round-%d' % r) / name, label='round-%d-try-%d' % (r, n))
            finally:
                rmtree(snapdir)
            if not fl['infrastructure']:
                return fl, tries
            tries.append({'try': n, 'folder': name, 'infrastructure': fl['infrastructure'], 'matches': fl.get('infraMatches')})
            self.event('floor_infrastructure', round=r, attempt=n, why=fl['infrastructure'], retryLeft=limit - n)
        return fl, tries

    def check(self, r, snap_commit):
        start = self.export('refs/start', 'start-%d' % r)
        end = self.export(snap_commit, 'end-%d' % r)
        try:
            return checker_run.run_checker(self.cfg, start, end, self.dir / ('round-%d' % r) / 'checker', str(self.repo),
                                           git(self.repo, 'rev-parse', 'refs/start').stdout.strip(), snap_commit)
        finally:
            rmtree(start)
            rmtree(end)

    def main(self):
        states = read_json(Path(self.cfg['paths']['stateCache']) / 'STATES.json')
        if not states or self.cell not in states.get('cells', {}):
            raise SystemExit('no STATES.json for cell %s: run prepare_states.py first' % self.cell)
        self.setup_dirs()
        self.record_start(states)
        result = {'schema': 'generic-2x2-result/1', 'runId': self.row['runId'], 'repo': self.cfg['repo'], 'cell': self.cell,
                  'rule': self.cfg['cells'][self.cell]['rule'], 'follow': self.cfg['cells'][self.cell]['follow'],
                  'fake': self.fake, 'rounds': [], 'status': 'running'}
        self.session, self.failing = '', []
        try:
            result['workspace'] = self.make_workspace(states)
            task_files = self.materials()
            result['setup'] = self.setup_workspace()
            self.event('start', cell=self.cell, fake=self.fake)
            for r in range(1, int(self.cfg['limits']['maxRounds']) + 1):
                rc = self.round_calls(r, task_files)
                if self.fake and r == 1:
                    self.apply_fake(r)
                snap = self.snapshot(r)
                fl, infra_tries = self.floor_with_retries(r, snap)
                rec = {'round': r, 'calls': rc, 'snapshot': snap,
                       'hidden': {k: fl[k] for k in ('prepOk', 'buildOk', 'passed', 'expected', 'failing', 'missing', 'allPass', 'infrastructure', 'seconds')},
                       'floorInfraTries': infra_tries}
                rec['statusVsTests'] = rounds.status_vs_tests((rc['statuses'][-1] if rc['statuses'] else {}).get('parsed'), fl['allPass'])
                if r == 1:
                    rec['checker'] = self.check(r, snap['commit'])
                    result['delivery'] = delivery.check(self.cfg, self.dir, self.cell)
                result['rounds'].append(rec)
                write_json(self.dir / 'RESULT.partial.json', result)
                if fl['infrastructure']:
                    raise InfraFail('floor infrastructure after %d tries: %s' % (len(infra_tries), fl['infrastructure']))
                if fl['allPass']:
                    break
                self.failing = fl['failing']
            last = result['rounds'][-1]
            if last['round'] != 1:
                last['checker'] = self.check(last['round'], last['snapshot']['commit'])
            result['status'] = 'completed'
        except InfraFail as e:
            result['status'] = 'infrastructure'
            result['why'] = str(e)
            self.event('run_infrastructure', why=str(e))
        except RunStop as e:
            result['status'] = 'stopped'
            result['why'] = str(e)
            self.event('run_stopped', why=str(e))
        except Exception as e:
            result['status'] = 'error'
            result['why'] = repr(e)[:2000]
            self.event('run_error', why=repr(e)[:2000])
        result['calls'] = self.calls
        result['usage'] = {k: sum((c['usage'] or {}).get(k, 0) for c in self.calls) for k in driver_codex.USAGE_KEYS + ['requests', 'reasoning']}
        result['endedAt'] = utcnow()
        r1 = result['rounds'][0] if result['rounds'] else {}
        result['main'] = {'newTypes': (r1.get('checker') or {}).get('newTypes'), 'compliant': (r1.get('checker') or {}).get('compliant'),
                          'share': (r1.get('checker') or {}).get('share'), 'hiddenRound1AllPass': (r1.get('hidden') or {}).get('allPass'),
                          'deliveryOk': (result.get('delivery') or {}).get('ok'), 'roundsUsed': len(result['rounds']),
                          'checkerOk': bool(r1.get('checker')) and not r1['checker'].get('error')}
        result['cachesDeleted'] = self.delete_caches()
        write_json(self.dir / 'RESULT.json', result, exclusive=True)
        if self.cfg.get('cleanup', {}).get('deleteWork', True):
            rmtree(self.work)
        rmtree(self.dir / 'tmp')
        self.event('end', status=result['status'])
        return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('config')
    ap.add_argument('plan')
    ap.add_argument('run_id')
    ap.add_argument('--fake', action='store_true')
    ap.add_argument('--credential', default='<CODEX_AUTH_FILE>')
    a = ap.parse_args()
    cfg = gcfg.load(a.config)
    probs = gcfg.problems(cfg, strict=False) + ['pending %s' % k for k in pending_for_run(cfg, a.fake)]
    if probs:
        raise SystemExit('config not ready:\n  ' + '\n  '.join(probs))
    plan = json.loads(Path(a.plan).read_text(encoding='utf-8'))
    plan['_path'] = str(Path(a.plan).resolve())
    rows = [r for r in plan['rows'] if r['runId'] == a.run_id]
    if len(rows) != 1 or plan.get('repo') != cfg['repo']:
        raise SystemExit('run %s not in plan %s for repo %s' % (a.run_id, a.plan, cfg['repo']))
    if bool(plan.get('fake')) != a.fake:
        raise SystemExit('plan fake=%s but --fake=%s' % (plan.get('fake'), a.fake))
    os.environ['PATH'] = cfg['host']['path']
    res = Run(cfg, plan, rows[0], a.fake, a.credential).main()
    print(json.dumps({'runId': a.run_id, 'status': res['status'], 'main': res['main'], 'why': res.get('why')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
