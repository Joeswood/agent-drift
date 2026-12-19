"""Host-side launcher for ONE subject call (E2/E3). Used by the smoke tests now and by
the E4 workflow later.

Topology (same shape as round 2):
  subject  --(internal net c7-net-*)-->  relay  --(bridge, or mock net)-->  upstream
The subject container is only on the internal network. The relay is the only member
of that network with a second network. The credential file is mounted only into the
relay.

Nothing here reads a real credential. The caller passes the credential file path; the
smoke tests pass a fake one.
"""
import datetime
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

PIPE = Path(__file__).resolve().parent
if str(PIPE) not in sys.path:
    sys.path.insert(0, str(PIPE))
COMMON = ['--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges']
READY = ("import socket,time\nfor i in range(100):\n try:\n  s=socket.create_connection(('127.0.0.1',%d),timeout=.2);s.close();break\n"
         " except OSError:time.sleep(.1)\nelse:raise SystemExit('not ready')")


def image_id():
    return json.loads((PIPE / 'image' / 'IMAGE.json').read_text())['image_id']


def mount(src, dst, ro=True):
    return ['--mount', f'type=bind,src={src},dst={dst}' + (',readonly' if ro else '')]


def docker(*args, timeout=60, check=True, **kw):
    return subprocess.run(['docker', *args], timeout=timeout, check=check, **kw)


def quiet(*args):
    subprocess.run(['docker', *args], capture_output=True, timeout=30)


class Sandbox:
    """Networks + relay (+ optional mock upstream). Use as a context manager."""

    def __init__(self, logs, control, credential, relay_model, marker='', upstream=None,
                 mock=False, save_bodies=False, global_control=None, dns_block=True,
                 mock_env=None, sidecars=(), relay_env=None, session_allow=None, labels=None):
        self.sfx = uuid.uuid4().hex[:10]
        self.net = 'c7-net-' + self.sfx
        self.upnet = 'c7-up-' + self.sfx
        self.relay = 'c7-relay-' + self.sfx
        self.mock = 'c7-mock-' + self.sfx
        self.logs, self.control = Path(logs), Path(control)
        self.credential, self.relay_model, self.marker = Path(credential), relay_model, marker
        self.upstream, self.use_mock, self.save_bodies = upstream, mock, save_bodies
        self.global_control = Path(global_control) if global_control else None
        self.dns_block = dns_block
        # mock_env: extra env for mock_upstream.py (e.g. the 429 switch).
        # sidecars: [(container, alias)] already running elsewhere (e.g. the per-step mongo);
        # connected to the subject network on enter and disconnected on exit.
        self.mock_env = dict(mock_env or {})
        self.relay_env = dict(relay_env or {})
        # session_allow: the only x-claude-code-session-id the relay forwards (None = gate off,
        # as in the E2/E3 smokes). labels: docker labels put on every container (run monitor).
        self.session_allow = session_allow
        self.labels = dict(labels or {})
        self.label_args = [x for k, v in self.labels.items() for x in ('--label', '%s=%s' % (k, v))]
        self.sidecars = list(sidecars)
        self.image = image_id()
        self.created = []

    def __enter__(self):
        self.logs.mkdir(parents=True, exist_ok=True)
        self.control.mkdir(parents=True, exist_ok=True)
        try:
            docker('network', 'create', '--internal', self.net, capture_output=True)
            self.created.append(('network', self.net))
            env = ['-e', 'RELAY_MODEL=' + self.relay_model, '-e', 'RELAY_MARKER=' + self.marker]
            if self.save_bodies:
                env += ['-e', 'RELAY_SAVE_BODIES=1']
            for k, v in self.relay_env.items():
                env += ['-e', '%s=%s' % (k, v)]
            if self.session_allow:
                (self.control / 'SESSION_ALLOW').write_text(json.dumps({'sessionId': self.session_allow}) + '\n')
                env += ['-e', 'RELAY_REQUIRE_SESSION=1']
            if self.use_mock:
                docker('network', 'create', '--internal', self.upnet, capture_output=True)
                self.created.append(('network', self.upnet))
                docker('run', '-d', '--name', self.mock, '--network', self.upnet, *self.label_args,
                       '--network-alias', 'mock', *COMMON, '--pids-limit', '64',
                       '--memory', '128m', '--cpus', '0.5',
                       *mount(PIPE / 'mock_upstream.py', '/mock.py'),
                       *mount(self.logs, '/logs', False),
                       '-e', 'MOCK_EXPECT_KEY=' + json.loads(self.credential.read_text())['value'],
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
                   '--pids-limit', '64', '--memory', '256m', '--cpus', '0.5', *env,
                   *mount(PIPE / 'relay.py', '/relay.py'),
                   *mount(self.credential, '/auth/credential'),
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
        """docker run args for a container that sits where the subject sits."""
        args = ['run', *(['--rm'] if rm else []), '-i', '--network', self.net, *COMMON, *self.label_args,
                '--pids-limit', '512', '--memory', '4g', '--memory-swap', '4g', '--cpus', '2',
                '--tmpfs', '/tmp:rw,exec,nosuid,size=2g']
        if self.dns_block:
            # Docker's embedded DNS still answers container names (relay); external
            # names go to this upstream, where nothing listens.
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


def container_state(name):
    """OOMKilled / ExitCode / Error of a stopped container (before it is removed)."""
    r = subprocess.run(['docker', 'inspect', '--format', '{{json .State}}', name],
                       capture_output=True, text=True, timeout=30)
    try:
        st = json.loads(r.stdout)
    except ValueError:
        return {'inspect_failed': (r.stderr or '')[-300:]}
    return {k: st.get(k) for k in ['OOMKilled', 'ExitCode', 'Error', 'Status']}


def run_subject(sb, prompt, work, runtime, out, task_files=(), deps=None, resume='',
                wall_seconds=2700, extra_env=None, name=None, abort_check=None, on_start=None,
                protocol=None):
    """One Claude Code call. Writes out/{prompt.txt,trace.jsonl,stderr.log,CALL.json}.
    protocol: accepted for interface parity with drivers/codex/launch_codex.py (unused here).

    name: container name (default random). on_start(name) is called right after the
    container process starts (the workflow starts its docker-stats sampler there).
    abort_check() is polled every 2 s; a non-empty return stops the container and is
    recorded as CALL.json `aborted` (the workflow uses it for the quota pause)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    Path(runtime).mkdir(parents=True, exist_ok=True)
    (out / 'prompt.txt').write_text(prompt)
    name = name or 'c7-agent-' + uuid.uuid4().hex[:10]
    # No --rm: the container is inspected (OOMKilled, exit code) before it is removed.
    args = sb.subject_args(work, runtime, task_files, deps, name=name,
                           extra_mounts=[(PIPE / 'agent_entry.py', '/runner/agent_entry.py')], rm=False)
    args += ['-e', 'AGENT_RESUME=' + (resume or '')]
    for k, v in (extra_env or {}).items():
        args += ['-e', f'{k}={v}']
    args += [sb.image, 'python3', '-I', '/runner/agent_entry.py']
    started = time.monotonic()
    t0 = datetime.datetime.now(datetime.timezone.utc).isoformat()
    timed_out = False
    aborted = None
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
                elif abort_check:
                    aborted = abort_check() or None
                if timed_out or aborted:
                    quiet('stop', '-t', '5', name)
                    rc = proc.wait(timeout=30)
    state = container_state(name)
    quiet('rm', '-f', name)
    link = Path(work) / 'server' / 'node_modules'
    if link.is_symlink():
        link.unlink()
    import driver_claude  # subject driver: trace format
    call = {'started_at': t0, 'seconds': round(time.monotonic() - started, 2), 'exit_code': rc,
            'timed_out': timed_out, 'aborted': aborted, 'resume': resume or None,
            'oom_killed': state.get('OOMKilled'), 'container_state': state,
            **driver_claude.parse_trace(out / 'trace.jsonl'),
            'image': sb.image, 'container': name, 'network': sb.net, 'driver': driver_claude.NAME}
    (out / 'CALL.json').write_text(json.dumps(call, indent=2) + '\n')
    return call
