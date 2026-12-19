"""Host-side launcher for ONE Codex subject call. Same shape and outputs as pipeline/launch.py
(Sandbox context manager + run_subject), so the workflow can pick the launcher by driver.

Topology (as round 2 and the Claude driver):
  subject --(internal net c7-codex-net-*)--> relay --(bridge, or mock net)--> upstream
The subject container is only on the internal network; the relay is the only member with a
second network. The Codex login file is mounted read-only into the relay only.

Nothing here reads the login file. Mock mode refuses a credential under ~/.codex (the mock needs
the fake token values to check what the relay sent, and the real file must never be read).

Differences from launch.py, all Codex-specific:
- relay_codex.py, /auth/auth.json, RELAY_CONFIG from driver_codex.relay_env();
- control/SESSION_ALLOW is always written: {"sessionId": id} on resume, {"mode": "bind_first"}
  for a new session (Codex picks its thread id itself);
- the subject image is drivers/codex/image/IMAGE.json (env C7_CODEX_IMAGE overrides, tests only);
- model catalog mounted at /runner/model-catalog.json;
- run_subject also stops the call within 2 s when the relay writes control/INFRA_PAUSE
  (aborted = 'infra_paused'), next to the caller's abort_check (quota pause).
"""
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
from launch import container_state, quiet, mount, READY  # noqa: E402  (read-only reuse)

COMMON = ['--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges']
REAL_LOGIN = Path.home() / '.codex' / 'auth.json'


def image_id():
    if os.environ.get('C7_CODEX_IMAGE'):
        return os.environ['C7_CODEX_IMAGE']
    return json.loads((HERE / 'image' / 'IMAGE.json').read_text())['image_id']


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
                 protocol=None, image=None, session_scope=None):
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
        self.image = image or image_id()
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
                       self.image, 'python3', '-I', '-u', '/mock.py', capture_output=True)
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
                   *gc, self.image, 'python3', '-I', '-u', '/relay.py', capture_output=True)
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
                '--pids-limit', '512', '--memory', '4g', '--memory-swap', '4g', '--cpus', '2',
                '--tmpfs', '/tmp:rw,exec,nosuid,size=2g']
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
                protocol=None):
    """One Codex call. Writes out/{prompt.txt,trace.jsonl,stderr.log,CALL.json}; same CALL keys
    as launch.run_subject (+ driver, session_gate, session_bound, infra_pause)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    Path(runtime).mkdir(parents=True, exist_ok=True)
    (out / 'prompt.txt').write_text(prompt)
    name = name or 'c7-codex-agent-' + uuid.uuid4().hex[:10]
    args = sb.subject_args(work, runtime, task_files, deps, name=name,
                           extra_mounts=[(HERE / 'agent_entry_codex.py', '/runner/agent_entry.py'),
                                         (model_catalog_file(protocol), '/runner/model-catalog.json')],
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
    link = Path(work) / 'server' / 'node_modules'
    if link.is_symlink():
        link.unlink()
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
