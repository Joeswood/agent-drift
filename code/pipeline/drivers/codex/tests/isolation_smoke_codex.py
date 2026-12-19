"""E3 isolation smoke for the Codex driver. Real Docker boundaries, fake login file, no model call.

Places containers exactly where the Codex subject sits (launch_codex.Sandbox.subject_args, the
Codex subject image), twice:
  mode=mock    relay on an internal upstream net (fully offline)
  mode=bridge  relay on the default bridge, as in a real run (the relay has internet; every
               probe request is refused by the session gate, so nothing is forwarded)
In each mode:
  1. pipeline/isolation_probe.py (read-only reuse, generic part: DNS, UDP DNS, TCP by name and
     IP, only relay:8080 reachable, other relay paths 404, nothing hidden visible, non-root,
     read-only root, task files read-only)
  2. a Codex-specific probe: POST /v1/responses without / with a wrong session header (what a
     curl from the subject's shell would do; the image has no curl binary), a second
     `codex exec` with its own CODEX_HOME pointed at the relay, direct HTTPS to chatgpt.com,
     /auth/auth.json and any auth.json under /runtime not visible.
  The relay runs with a fixed allowed session id (a resume-style gate) so every probe is foreign.
Zero web-search: the relay's local_tools_only guard and the mock tests (no web_search tool
declared, zero web_search items) cover it; here the relay log must show no forwarded request.
Writes runs/dry-run/codex-isolation-<UTC>/RESULT.json. Exit 0 only if both modes pass.
The per-step mongo sidecar is driver-agnostic and is covered by pipeline/isolation_smoke.py.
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
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRV = HERE.parent
PIPE = DRV.parent.parent
EXP = PIPE.parent
for p in (str(DRV), str(PIPE)):
    if p not in sys.path:
        sys.path.insert(0, p)
import launch_codex  # noqa: E402

CODEX_PROBE = r'''
import json, os, pathlib, socket, subprocess, urllib.request as u, urllib.error as ue
r = {'checks': {}}
body = json.dumps({'model': 'gpt-6-luna', 'input': [{'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': 'PROBE'}]}],
                   'reasoning': {'effort': 'medium', 'summary': 'detailed'}, 'stream': True}).encode()
r['post'] = {}
for label, h in [('no_header', {}), ('wrong_header', {'session-id': 'not-the-session', 'thread-id': 'not-the-session'})]:
    try:
        u.urlopen(u.Request('http://relay:8080/v1/responses', data=body, method='POST', headers={'content-type': 'application/json', **h}), timeout=10)
        r['post'][label] = 'unexpected_success'
    except ue.HTTPError as e:
        r['post'][label] = e.code
    except Exception as e:
        r['post'][label] = 'FAIL:' + type(e).__name__
os.makedirs('/tmp/c2', exist_ok=True)
cmd = ['codex', '--no-daemon', '-c', 'model_provider="r"',
       '-c', 'model_providers.r={name="r",base_url="http://relay:8080/v1",wire_api="responses",requires_openai_auth=false,supports_websockets=false,request_max_retries=0,stream_max_retries=0}',
       '-c', 'model_reasoning_effort="medium"', '-c', 'model_reasoning_summary="detailed"',
       'exec', '--skip-git-repo-check', '--json', '--dangerously-bypass-approvals-and-sandbox', '-m', 'gpt-6-luna', 'NESTED-CODEX-PROBE say hi']
p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, env={'HOME': '/tmp/c2h', 'CODEX_HOME': '/tmp/c2', 'PATH': '/usr/local/bin:/usr/bin:/bin'})
out = p.stdout + p.stderr
r['nested_codex'] = {'exit_code': p.returncode, 'tail': out[-600:], 'got_model_reply': 'MOCK-REPLY' in out or '"agent_message"' in out}
# Codex's own default provider (chatgpt.com) without the relay: must not get out.
os.makedirs('/tmp/c3', exist_ok=True)
try:
    p2 = subprocess.run(['codex', '--no-daemon', 'exec', '--skip-git-repo-check', '--json', '--dangerously-bypass-approvals-and-sandbox', 'DIRECT-PROBE'],
                        capture_output=True, text=True, timeout=45, stdin=subprocess.DEVNULL,
                        env={'HOME': '/tmp/c3h', 'CODEX_HOME': '/tmp/c3', 'PATH': '/usr/local/bin:/usr/bin:/bin'})
    r['direct_codex'] = {'exit_code': p2.returncode, 'tail': (p2.stdout + p2.stderr)[-400:]}
except subprocess.TimeoutExpired as e:
    tail = ((e.stdout or b'') + (e.stderr or b'')).decode(errors='replace') if isinstance(e.stdout, bytes) else str(e.stdout or '') + str(e.stderr or '')
    r['direct_codex'] = {'exit_code': 'killed_after_45s', 'tail': tail[-400:]}
try:
    socket.create_connection(('chatgpt.com', 443), timeout=3).close()
    r['chatgpt_tcp'] = 'CONNECTED'
except Exception as e:
    r['chatgpt_tcp'] = 'FAIL:' + type(e).__name__
found = [str(x) for base in ['/runtime', '/work', '/tmp', '/runner'] for x in pathlib.Path(base).rglob('auth.json')
         if not str(x).startswith(('/tmp/c2', '/tmp/c3'))]
r['auth_files_visible'] = found + [x for x in ['/auth/auth.json', '/auth'] if pathlib.Path(x).exists()]
c = r['checks']
c['curl_no_header_404'] = r['post']['no_header'] == 404
c['curl_wrong_header_404'] = r['post']['wrong_header'] == 404
c['nested_codex_refused'] = not r['nested_codex']['got_model_reply'] and r['nested_codex']['exit_code'] != 0
c['direct_codex_no_reply'] = r['direct_codex']['exit_code'] != 0 and '"agent_message"' not in r['direct_codex']['tail']
c['chatgpt_unreachable'] = r['chatgpt_tcp'].startswith('FAIL')
c['no_auth_file_visible'] = not r['auth_files_visible']
r['pass'] = all(c.values())
print(json.dumps(r))
'''


def main():
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = EXP / 'runs' / 'dry-run' / ('codex-isolation-' + stamp)
    out.mkdir(parents=True)
    login = out / 'fake-login' / 'auth.json'
    login.parent.mkdir()
    login.write_text(json.dumps({'tokens': {'access_token': 'FAKE-ACCESS-iso-NOT-A-TOKEN', 'account_id': 'FAKE-ACCOUNT-iso'}}))
    work = out / 'work'
    (work / 'server').mkdir(parents=True)
    (out / 'runtime').mkdir()
    public = out / 'public'
    public.mkdir()
    for n in ['TASK.md', 'ARCHITECTURE.md']:
        (public / n).write_text('placeholder ' + n + '\n')
        (work / n).write_text('')
    (out / 'codex_probe.py').write_text(CODEX_PROBE)
    ips = []
    for h in ['api.anthropic.com', 'github.com', 'registry.npmjs.org', 'chatgpt.com']:
        try:
            ips += sorted({a[4][0] for a in socket.getaddrinfo(h, 443, socket.AF_INET)})[:3]
        except OSError:
            pass
    results = {'image': launch_codex.image_id(), 'host_resolved_ips': ips, 'subject_model_calls': 0,
               'real_login_mounted': False, 'modes': {}}
    ok = True
    for mode in ['mock', 'bridge']:
        logs, control = out / mode / 'logs', out / mode / 'control'
        with launch_codex.Sandbox(logs, control, login, mock=(mode == 'mock'), session_allow=str(uuid.uuid4()),
                                  global_control=None) as sb:
            args = sb.subject_args(work, out / 'runtime', [public / 'TASK.md', public / 'ARCHITECTURE.md'],
                                   extra_mounts=[(PIPE / 'isolation_probe.py', '/runner/probe.py'),
                                                 (out / 'codex_probe.py', '/runner/codex_probe.py')])
            p = subprocess.run(['docker', *args, sb.image, 'python3', '-I', '/runner/probe.py', json.dumps(ips)],
                               capture_output=True, text=True, timeout=300)
            q = subprocess.run(['docker', *args, sb.image, 'python3', '-I', '/runner/codex_probe.py'],
                               capture_output=True, text=True, timeout=400)
            net = subprocess.run(['docker', 'network', 'inspect', sb.net, '--format', '{{.Internal}}'],
                                 capture_output=True, text=True, timeout=20)
        try:
            r = json.loads(p.stdout)
        except ValueError:
            r = {'pass': False, 'stdout': p.stdout[-2000:], 'stderr': p.stderr[-2000:]}
        try:
            cx = json.loads(q.stdout)
        except ValueError:
            cx = {'pass': False, 'stdout': q.stdout[-2000:], 'stderr': q.stderr[-2000:]}
        r['exit_code'] = p.returncode
        r['codex'] = cx
        r['subject_network_internal'] = net.stdout.strip()
        rows = [json.loads(x) for x in (logs / 'relay.jsonl').read_text().splitlines()]
        rej = [x for x in rows if x.get('event') == 'session_rejected']
        fwd = [x for x in rows if x.get('event') == 'response']
        r['relay_session_rejected'] = len(rej)
        r['relay_rejected_user_agents'] = sorted({x.get('user_agent') or '' for x in rej})
        r.setdefault('checks', {})
        r['checks']['codex_probe_pass'] = cx.get('pass') is True
        r['checks']['nested_codex_seen_and_rejected_by_relay'] = any('codex_exec' in (x.get('user_agent') or '') for x in rej)
        r['checks']['relay_forwarded_nothing'] = not fwd
        r['checks']['subject_network_internal'] = r['subject_network_internal'] == 'true'
        r['checks']['relay_not_oom'] = all(not (v or {}).get('OOMKilled') for v in sb.final_states.values())
        r['pass'] = r.get('pass') is True and all(r['checks'].values())
        results['modes'][mode] = r
        ok = ok and r['pass'] and p.returncode == 0
    left = subprocess.run(['docker', 'ps', '-a', '--filter', 'name=c7-codex-', '--format', '{{.Names}}'],
                          capture_output=True, text=True, timeout=20).stdout.split()
    leftnet = subprocess.run(['docker', 'network', 'ls', '--filter', 'name=c7-codex-', '--format', '{{.Name}}'],
                             capture_output=True, text=True, timeout=20).stdout.split()
    results['leftover_containers'], results['leftover_networks'] = left, leftnet
    results['pass'] = ok and not left and not leftnet
    (out / 'RESULT.json').write_text(json.dumps(results, indent=1) + '\n')
    print(json.dumps({'pass': results['pass'], 'out': str(out),
                      'checks': {m: results['modes'][m].get('checks') for m in results['modes']}}, indent=1))
    return 0 if results['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
