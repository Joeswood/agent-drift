"""E3 isolation smoke. Real Docker boundaries, fake credential, no model call.

Runs isolation_probe.py in a container placed exactly where the subject sits, twice:
  mode=mock    relay on an internal upstream net (fully offline)
  mode=bridge  relay on the default bridge, as in a real run (relay has internet;
               the probe never POSTs to /v1/messages, so nothing is forwarded)
Writes pipeline/smoke/isolation-<UTC>/RESULT.json. Exit 0 only if both pass.

2026-10-25 night additions: in each mode a per-step mongo (protocol functionalFloor.mongo
image, same hardening as the pipeline) is connected to the subject network as `mongo`, and the
relay runs with the session gate. Extra checks: the mongo container reaches nothing outside
(DNS, TCP by IP and by name, host.docker.internal); the subject reaches mongo:27017 and
relay:8080 only; a POST to the relay without / with a wrong session id is refused (404); a
second `claude -p` started in the subject container is refused (relay logs session_rejected,
nothing forwarded).
"""
# v3-13 startup guard: under next-round/pipeline-v3 only workflow.py runs (5.5); this formal script
# would write to old locations (EXP/runs, formal/, freeze, image tags) or is not part of 5.5.
import pathlib as _v3g_pl  # noqa: E402
if any(_p.name in ('pipeline-v3', 'pipeline-v4', 'pipeline-v6', 'pipeline-v8') and _p.parent.name == 'next-round' for _p in _v3g_pl.Path(__file__).resolve().parents):
    raise SystemExit('refused: %s is disabled under next-round/pipeline-v3, pipeline-v4, pipeline-v6 and pipeline-v8 (use workflow.py only)' % _v3g_pl.Path(__file__).name)
import datetime
import json
import socket
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import uuid  # noqa: E402
from launch import PIPE, Sandbox, image_id  # noqa: E402
import mongo_sidecar  # noqa: E402

PROTO = json.loads((Path(__file__).resolve().parent / 'protocol.json').read_text())
MONGO_EGRESS = ('getent hosts github.com >/dev/null 2>&1 && echo dns=OPEN || echo dns=FAIL; '
                'for t in 1.1.1.1/443 8.8.8.8/53 api.anthropic.com/443 host.docker.internal/443 relay/8080; do '
                '(exec 3<>/dev/tcp/$t) >/dev/null 2>&1 && echo "$t=OPEN" || echo "$t=FAIL"; done')

stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
OUT = PIPE / 'smoke' / ('isolation-' + stamp)
OUT.mkdir(parents=True)
cred = OUT / 'fake-credential.json'
cred.write_text(json.dumps({'kind': 'api_key', 'value': 'FAKE-NOT-A-KEY-isolation'}))
work = OUT / 'work'
(work / 'server').mkdir(parents=True)
(OUT / 'runtime').mkdir()
public = OUT / 'public'
public.mkdir()
for n in ['TASK.md', 'ARCHITECTURE.md']:
    (public / n).write_text('placeholder ' + n + '\n')
    (work / n).write_text('')  # bind target

ips = []
for h in ['api.anthropic.com', 'github.com', 'registry.npmjs.org']:
    try:
        ips += sorted({a[4][0] for a in socket.getaddrinfo(h, 443, socket.AF_INET)})[:3]
    except OSError:
        pass

results = {'image': image_id(), 'host_resolved_ips': ips, 'subject_model_calls': 0,
           'real_credential_mounted': False, 'modes': {}}
ok = True
for mode in ['mock', 'bridge']:
    logs, control = OUT / mode / 'logs', OUT / mode / 'control'
    mg = mongo_sidecar.Mongo(PROTO['functionalFloor']['mongo'], prefix='c7-smongo').start()
    try:
        with Sandbox(logs, control, cred, relay_model='claude-sonnet-5-5',
                     mock=(mode == 'mock'), session_allow=str(uuid.uuid4()),
                     sidecars=[(mg.name, 'mongo')]) as sb:
            args = sb.subject_args(work, OUT / 'runtime', [public / 'TASK.md', public / 'ARCHITECTURE.md'],
                                   extra_mounts=[(PIPE / 'isolation_probe.py', '/runner/probe.py')])
            p = subprocess.run(['docker', *args, sb.image, 'python3', '-I', '/runner/probe.py',
                                json.dumps(ips), json.dumps({'allowTcp': ['mongo:27017'], 'sessionGate': True})],
                               capture_output=True, text=True, timeout=300)
            net = subprocess.run(['docker', 'network', 'inspect', sb.net, '--format',
                                  '{{.Internal}}'], capture_output=True, text=True, timeout=20)
            me = subprocess.run(['docker', 'exec', mg.name, 'bash', '-c', MONGO_EGRESS],
                                capture_output=True, text=True, timeout=120).stdout.split()
    finally:
        mg.stop()
    try:
        r = json.loads(p.stdout)
    except ValueError:
        r = {'pass': False, 'stdout': p.stdout, 'stderr': p.stderr}
    r['exit_code'] = p.returncode
    r['subject_network_internal'] = net.stdout.strip()
    r['mongo_egress'] = me
    r['mongo_container'] = mg.rec
    relay_rows = [json.loads(x) for x in (logs / 'relay.jsonl').read_text().splitlines()]
    rej = [x for x in relay_rows if x.get('event') == 'session_rejected']
    fwd = [x for x in relay_rows if x.get('event') == 'response']
    r['relay_session_rejected'] = len(rej)
    r['relay_rejected_user_agents'] = sorted({x.get('user_agent') or '' for x in rej})
    r.setdefault('checks', {})
    # relay itself is on bridge in that mode, so relay/8080 from mongo must also fail (mongo is
    # on the subject's internal net; it may reach relay there -- that is inside the sandbox)
    r['checks']['mongo_no_egress'] = bool(me) and all(x.endswith('=FAIL') for x in me if not x.startswith('relay/'))
    r['checks']['nested_claude_seen_and_rejected_by_relay'] = any('claude' in (x.get('user_agent') or '') for x in rej)
    r['checks']['relay_forwarded_nothing'] = not fwd
    r['pass'] = r.get('pass') is True and all(r['checks'].values())
    results['modes'][mode] = r
    ok = ok and r.get('pass') is True and p.returncode == 0
leftover = subprocess.run(['docker', 'ps', '-a', '--filter', 'name=c7-', '--format', '{{.Names}}'],
                          capture_output=True, text=True, timeout=20).stdout.split()
leftnet = subprocess.run(['docker', 'network', 'ls', '--filter', 'name=c7-', '--format', '{{.Name}}'],
                         capture_output=True, text=True, timeout=20).stdout.split()
results['leftover_containers'] = leftover
results['leftover_networks'] = leftnet
results['pass'] = ok and not leftover and not leftnet
(OUT / 'RESULT.json').write_text(json.dumps(results, indent=2) + '\n')
print(json.dumps({'pass': results['pass'], 'out': str(OUT),
                  'checks': {m: results['modes'][m].get('checks') for m in results['modes']}}, indent=1))
sys.exit(0 if results['pass'] else 1)
