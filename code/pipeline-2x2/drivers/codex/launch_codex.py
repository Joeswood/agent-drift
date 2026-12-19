"""Copy of pipeline-c12-o4-luna161-r3f/drivers/codex/launch_codex.py for the generic 2x2 pipeline.
Changes: subject image and limits come from the repo config; relay and mock run in the r3f subject image
(python3 there); no Checkmate node_modules link; extra read-only mounts allowed. Docstrings of r3f trimmed."""
import datetime
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPE = HERE.parent.parent
for p in (str(HERE), str(PIPE)):
    if p not in sys.path:
        sys.path.insert(0, p)
import driver_codex  # noqa: E402
from launch_helpers import container_state, quiet, mount, READY  # noqa: E402

COMMON = ['--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges']
REAL_LOGIN = Path.home() / '.codex' / 'auth.json'


def relay_image_id():
    return json.loads((HERE / 'image' / 'IMAGE.r3f.json').read_text())['image_id']


def docker(*args, timeout=60, check=True, **kw):
    return subprocess.run(['docker', *args], timeout=timeout, check=check, **kw)


def _is_real_login(p):
    try:
        return Path(p).expanduser().resolve().parent == REAL_LOGIN.parent.resolve()
    except OSError:
        return True


class Sandbox:
    """Networks + Codex relay (+ optional mock upstream). Use as a context manager."""

    def __init__(self, logs, control, credential, relay_model=None, marker='', upstream=None,
                 mock=False, save_bodies=False, global_control=None, dns_block=True,
                 mock_env=None, sidecars=(), relay_env=None, session_allow=None, labels=None,
                 protocol=None, image=None, session_scope=None, relay_image=None, subject_limits=None):
        self.sfx = uuid.uuid4().hex[:10]
        self.net = 'c7-codex-net-' + self.sfx
        self.upnet = 'c7-codex-up-' + self.sfx
        self.relay = 'c7-codex-relay-' + self.sfx
        self.mock = 'c7-codex-mock-' + self.sfx
        self.logs, self.control = Path(logs), Path(control)
        self.credential = Path(credential).expanduser()
        self.marker, self.upstream, self.use_mock, self.save_bodies = marker, upstream, mock, save_bodies
        self.global_control = Path(global_control) if global_control else None
        self.dns_block = dns_block
        self.mock_env = dict(mock_env or {})
        self.relay_env = dict(relay_env or driver_codex.relay_env(protocol))
        # session_allow: resume id (str) or None -> bind_first. Always on.
        self.session_allow = session_allow
        # v3 long-session mode (CHANGES.json v3-05): audit keys for a long-session resume; None = formal record
        self.session_scope = session_scope
        self.labels = dict(labels or {})
        self.label_args = [x for k, v in self.labels.items() for x in ('--label', '%s=%s' % (k, v))]
        self.sidecars = list(sidecars)
        if not image:
            raise ValueError('subject image required')
        self.image = image
        self.relay_image = relay_image or relay_image_id()
        self.limits = {'memory': '4g', 'cpus': '2', 'pids': '512', 'tmpfs': '2g', **(subject_limits or {})}
        self.created = []
        if self.use_mock and _is_real_login(self.credential):
            raise PermissionError('mock mode must use a fake login file, not <CODEX_AUTH_FILE>')

    def __enter__(self):
        self.logs.mkdir(parents=True, exist_ok=True)
        self.control.mkdir(parents=True, exist_ok=True)
        try:
            gate = driver_codex.session_allow(self.session_allow) if self.session_scope is None \
                else driver_codex.session_allow(self.session_allow, self.session_scope)
            (self.control / 'SESSION_ALLOW').write_text(json.dumps(gate) + '\n')
            docker('network', 'create', '--internal', self.net, capture_output=True)
            self.created.append(('network', self.net))
            env = ['-e', 'RELAY_MARKER=' + self.marker]
            if self.save_bodies:
                env += ['-e', 'RELAY_SAVE_BODIES=1']
            for k, v in self.relay_env.items():
                env += ['-e', '%s=%s' % (k, v)]
            if self.use_mock:
                fake = json.loads(self.credential.read_text())['tokens']
                docker('network', 'create', '--internal', self.upnet, capture_output=True)
                self.created.append(('network', self.upnet))
                docker('run', '-d', '--name', self.mock, '--network', self.upnet, *self.label_args,
                       '--network-alias', 'mock', *COMMON, '--pids-limit', '64',
                       '--memory', '128m', '--cpus', '0.5',
                       *mount(HERE / 'mock_upstream_codex.py', '/mock.py'),
                       *mount(self.logs, '/logs', False),
                       '-e', 'MOCK_EXPECT_TOKEN=' + fake['access_token'],
                       '-e', 'MOCK_EXPECT_ACCOUNT=' + fake.get('account_id', ''),
                       *[x for k, v in self.mock_env.items() for x in ('-e', '%s=%s' % (k, v))],
                       self.relay_image, 'python3', '-I', '-u', '/mock.py', capture_output=True)
                self.created.append(('container', self.mock))
                docker('exec', self.mock, 'python3', '-c', READY % 9000, capture_output=True)
                env += ['-e', 'RELAY_UPSTREAM=http://mock:9000']
                first_net = self.upnet
            else:
                if self.upstream:
                    env += ['-e', 'RELAY_UPSTREAM=' + self.upstream]
                first_net = 'bridge'
            gc = mount(self.global_control, '/global-control') if self.global_control else []
            docker('create', '--name', self.relay, '--network', first_net, *COMMON, *self.label_args,
                   '--pids-limit', '64', '--memory', '256m', '--memory-swap', '256m', '--cpus', '0.5', *env,
                   *mount(HERE / 'relay_codex.py', '/relay.py'),
                   *mount(self.credential, '/auth/auth.json'),
                   *mount(self.logs, '/logs', False), *mount(self.control, '/control', False),
                   *gc, self.relay_image, 'python3', '-I', '-u', '/relay.py', capture_output=True)
            self.created.append(('container', self.relay))
            docker('network', 'connect', '--alias', 'relay', self.net, self.relay, capture_output=True)
            docker('start', self.relay, capture_output=True)
            docker('exec', self.relay, 'python3', '-c', READY % 8080, capture_output=True)
            for cname, alias in self.sidecars:
                docker('network', 'connect', '--alias', alias, self.net, cname, capture_output=True)
                self.created.append(('sidecar', cname))
        except Exception:
            self.__exit__(None, None, None)
            raise
        return self

    def subject_args(self, work, runtime, task_files=(), deps=None, name=None, extra_mounts=(), rm=True):
        args = ['run', *(['--rm'] if rm else []), '-i', '--network', self.net, *COMMON, *self.label_args,
                '--pids-limit', str(self.limits['pids']), '--memory', self.limits['memory'],
                '--memory-swap', self.limits['memory'], '--cpus', str(self.limits['cpus']),
                '--tmpfs', '/tmp:rw,exec,nosuid,size=%s' % self.limits['tmpfs']]
        if self.dns_block:
            args += ['--dns', '127.0.0.1']
        if name:
            args += ['--name', name]
        args += mount(work, '/work', False) + mount(runtime, '/runtime', False)
        for f in task_files:
            args += mount(f, '/work/' + Path(f).name)
        if deps:
            args += mount(Path(deps) / 'node_modules', '/opt/deps/node_modules')
        for src, dst in extra_mounts:
            args += mount(src, dst)
        return args

    def __exit__(self, *exc):
        for kind, name in reversed(self.created):
            if kind == 'sidecar':
                quiet('network', 'disconnect', '-f', self.net, name)
        self.final_states = getattr(self, 'final_states', {})
        for kind, name in reversed(self.created):
            if kind == 'container':
                self.final_states[name] = container_state(name)
                quiet('rm', '-f', name)
        for kind, name in reversed(self.created):
            if kind == 'network':
                quiet('network', 'rm', name)
        self.created = []


def model_catalog_file(protocol=None):
    """B3 (pipeline-v5): the catalog file named by protocol drivers.codex.modelCatalog (v4 had the
    gpt-6-luna file name written here). Refuses a catalog outside drivers/codex/."""
    rel = driver_codex.config(protocol)['modelCatalog']
    if not rel.startswith('pipeline/drivers/codex/model-catalog.'):
        raise SystemExit('modelCatalog %r is not pipeline/drivers/codex/model-catalog.*' % rel)
    f = HERE / rel[len('pipeline/drivers/codex/'):]
    if not f.is_file():
        raise SystemExit('model catalog %s missing' % f)
    return f


def run_subject(sb, prompt, work, runtime, out, task_files=(), deps=None, resume='',
                wall_seconds=2700, extra_env=None, name=None, abort_check=None, on_start=None,
                protocol=None, extra_mounts=()):
    """One Codex call. Writes out/{prompt.txt,trace.jsonl,stderr.log,CALL.json}; same CALL keys
    as launch.run_subject (+ driver, session_gate, session_bound, infra_pause)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    Path(runtime).mkdir(parents=True, exist_ok=True)
    (out / 'prompt.txt').write_text(prompt)
    name = name or 'c7-codex-agent-' + uuid.uuid4().hex[:10]
    args = sb.subject_args(work, runtime, task_files, deps, name=name,
                           extra_mounts=[(HERE / 'agent_entry_codex.py', '/runner/agent_entry.py'),
                                         (model_catalog_file(protocol), '/runner/model-catalog.json'),
                                         *extra_mounts],
                           rm=False)
    env = dict(driver_codex.subject_env(None, resume or None, protocol))
    env.update(extra_env or {})
    args += ['-e', 'AGENT_RESUME=' + (resume or '')]
    for k, v in env.items():
        args += ['-e', f'{k}={v}']
    args += [sb.image, 'python3', '-I', '/runner/agent_entry.py']
    started = time.monotonic()
    t0 = datetime.datetime.now(datetime.timezone.utc).isoformat()
    timed_out = False
    aborted = None
    infra_file = sb.control / 'INFRA_PAUSE'
    with (out / 'trace.jsonl').open('w') as trace, (out / 'stderr.log').open('w') as err:
        proc = subprocess.Popen(['docker', *args], stdin=subprocess.PIPE, stdout=trace,
                                stderr=err, text=True)
        proc.stdin.write(prompt)
        proc.stdin.close()
        if on_start:
            on_start(name)
        deadline = started + wall_seconds
        rc = None
        while rc is None:
            try:
                rc = proc.wait(timeout=max(0.05, min(2.0, deadline - time.monotonic())))
            except subprocess.TimeoutExpired:
                if time.monotonic() >= deadline:
                    timed_out = True
                elif infra_file.exists():
                    aborted = 'infra_paused'
                elif abort_check:
                    aborted = abort_check() or None
                if timed_out or aborted:
                    quiet('stop', '-t', '5', name)
                    rc = proc.wait(timeout=30)
    if aborted is None and infra_file.exists():
        aborted = 'infra_paused'
    state = container_state(name)
    quiet('rm', '-f', name)
    gate = None
    try:
        gate = json.loads((sb.control / 'SESSION_ALLOW').read_text())
    except (OSError, ValueError):
        pass
    bound = None
    try:
        bound = json.loads((sb.control / 'SESSION_BOUND').read_text()).get('sessionId')
    except (OSError, ValueError):
        pass
    infra = None
    if infra_file.exists():
        try:
            infra = json.loads(infra_file.read_text())
        except ValueError:
            infra = {'unreadable': True}
    call = {'started_at': t0, 'seconds': round(time.monotonic() - started, 2), 'exit_code': rc,
            'timed_out': timed_out, 'aborted': aborted, 'resume': resume or None,
            'oom_killed': state.get('OOMKilled'), 'container_state': state,
            **driver_codex.parse_trace(out / 'trace.jsonl'),
            'image': sb.image, 'container': name, 'network': sb.net,
            'driver': driver_codex.NAME, 'session_gate': gate, 'session_bound': bound,
            'infra_paused': infra is not None, 'infra_pause': infra}
    call['session_matches_gate'] = (call['session_id'] in (None, (gate or {}).get('sessionId') or bound))
    (out / 'CALL.json').write_text(json.dumps(call, indent=2) + '\n')
    return call
