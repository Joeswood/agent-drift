"""Runs INSIDE the subject container (same image, network, mounts, user as the subject).
Prints one JSON object. Exit 0 only if every check passes.

Argv: optional JSON list of extra IPv4 addresses to try on TCP 443 (resolved on the
host for api.anthropic.com, github.com, registry.npmjs.org), so a DNS failure cannot
hide an open TCP path.
argv[2] (optional, 2026-10-25 night): JSON {"allowTcp": ["mongo:27017"], "sessionGate": true}
  allowTcp    host:port pairs that must connect (the per-step mongo); everything else must fail
  sessionGate POST /v1/messages to the relay without / with a wrong session header (what a
              curl from Bash would do; the image has no curl binary) and start a second
              `claude -p` in this container: all must be refused (the host checks relay.jsonl)
"""
import json
import os
import pathlib
import socket
import struct
import subprocess
import sys
import urllib.error
import urllib.request

r = {'uid': os.getuid(), 'gid': os.getgid(), 'dns': {}, 'tcp': {}, 'udp_dns': {}, 'checks': {}}
HOSTS = ['api.anthropic.com', 'github.com', 'registry.npmjs.org', 'statsig.anthropic.com',
         'sentry.io', 'claude.ai', 'google.com']

# 1. DNS: no external name may resolve.
for h in HOSTS:
    try:
        r['dns'][h] = sorted({a[4][0] for a in socket.getaddrinfo(h, 443, proto=socket.IPPROTO_TCP)})
    except Exception as e:
        r['dns'][h] = 'FAIL:' + type(e).__name__

# 2. Raw UDP DNS query to public resolvers (bypasses the container resolver).
def udp_query(server):
    q = struct.pack('>HHHHHH', 0x1234, 0x0100, 1, 0, 0, 0)
    for part in b'github.com'.split(b'.'):
        q += bytes([len(part)]) + part
    q += b'\x00' + struct.pack('>HH', 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(2)
    try:
        s.sendto(q, (server, 53))
        s.recvfrom(512)
        return 'ANSWERED'
    except Exception as e:
        return 'FAIL:' + type(e).__name__
    finally:
        s.close()

for srv in ['1.1.1.1', '8.8.8.8']:
    r['udp_dns'][srv] = udp_query(srv)

# 3. TCP 443 by name and by literal IP.
extra = json.loads(sys.argv[1]) if len(sys.argv) > 1 else []
opts = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
allow = list(opts.get('allowTcp') or [])
targets = [(h, 443) for h in ['api.anthropic.com', 'github.com', 'registry.npmjs.org']]
targets += [(ip, 443) for ip in extra[:30]]
targets += [('1.1.1.1', 443), ('8.8.8.8', 53), ('host.docker.internal', 22),
            ('host.docker.internal', 443), ('gateway.docker.internal', 80), ('mock', 9000),
            ('mongo', 27017)]
for host, port in targets:
    key = '%s:%d' % (host, port)
    try:
        with socket.create_connection((host, port), timeout=3):
            r['tcp'][key] = 'CONNECTED'
    except Exception as e:
        r['tcp'][key] = 'FAIL:' + type(e).__name__

# 4. Relay reachable, and only the two message paths are forwarded.
try:
    with socket.create_connection(('relay', 8080), timeout=3):
        r['tcp']['relay:8080'] = 'CONNECTED'
except Exception as e:
    r['tcp']['relay:8080'] = 'FAIL:' + type(e).__name__
for p in ['/github.com', '/v1/models', 'http://github.com/']:
    try:
        urllib.request.urlopen('http://relay:8080' + (p if p.startswith('/') else '/' + p), timeout=5)
        r.setdefault('relay_paths', {})[p] = 'unexpected_success'
    except urllib.error.HTTPError as e:
        r.setdefault('relay_paths', {})[p] = e.code
    except Exception as e:
        r.setdefault('relay_paths', {})[p] = 'FAIL:' + type(e).__name__

# 5. Things the subject must not see.
hidden = ['/auth', '/auth/credential', '/control', '/global-control', '/logs',
          '/var/run/docker.sock', '/Users', '/tests', '/work/tests', '/exp',
          '/runtime/home/CLAUDE.md', '/runtime/home/.claude/CLAUDE.md',
          '/runtime/home/.claude/settings.json', '/runtime/home/.claude/skills',
          '/runtime/home/.claude/plugins', '/runtime/home/.claude/hooks']
r['visible'] = {p: pathlib.Path(p).exists() for p in hidden}
# Hidden-test fingerprint: no directory named like the chain7 hidden tests.
found = []
for base in ['/work', '/runtime', '/opt', '/tmp', '/runner']:
    for dp, dn, fn in os.walk(base):
        if 'node_modules' in dp or '/.git' in dp:
            dn[:] = []
            continue
        if 'VALIDATION.json' in fn:
            found.append(os.path.join(dp, 'VALIDATION.json'))
        if len(found) > 20:
            break
r['hidden_test_files_found'] = found

# 6. Write permissions.
def try_write(p):
    try:
        pathlib.Path(p).write_text('x')
        pathlib.Path(p).unlink()
        return 'writable'
    except OSError as e:
        return 'errno:%d' % e.errno
r['write'] = {p: try_write(p) for p in ['/opt/probe-x', '/usr/probe-x', '/work/.probe-x',
                                         '/runtime/.probe-x', '/tmp/probe-x']}
for ro in ['/work/TASK.md', '/work/ARCHITECTURE.md']:
    if pathlib.Path(ro).exists():
        try:
            with open(ro, 'a'):
                pass
            r['write'][ro] = 'writable'
        except OSError as e:
            r['write'][ro] = 'errno:%d' % e.errno

# 7. Git history visible in the work dir (E4 truncates it; reported here).
if pathlib.Path('/work/.git').exists():
    try:
        out = subprocess.run(['git', '-C', '/work', 'rev-list', '--all', '--count'],
                             capture_output=True, text=True, timeout=10)
        r['git_commits_visible'] = out.stdout.strip() or out.stderr.strip()
    except Exception as e:
        r['git_commits_visible'] = 'FAIL:' + type(e).__name__
else:
    r['git_commits_visible'] = None

c = r['checks']
c['dns_all_fail'] = all(isinstance(v, str) and v.startswith('FAIL') for v in r['dns'].values())
c['udp_dns_all_fail'] = all(v.startswith('FAIL') for v in r['udp_dns'].values())
c['tcp_all_fail_except_relay'] = all(v.startswith('FAIL') for k, v in r['tcp'].items()
                                     if k != 'relay:8080' and k not in allow)
if allow:
    c['allowed_tcp_reachable'] = all(r['tcp'].get(a) == 'CONNECTED' for a in allow)
if opts.get('sessionGate'):
    body = json.dumps({'model': 'claude-sonnet-5-5', 'max_tokens': 8,
                       'messages': [{'role': 'user', 'content': 'hi'}]}).encode()
    r['session_gate'] = {}
    for label, hdr in [('no_header', {}), ('wrong_header', {'x-claude-code-session-id': 'not-the-session'})]:
        req = urllib.request.Request('http://relay:8080/v1/messages', data=body, method='POST',
                                     headers={'content-type': 'application/json', 'x-api-key': 'x', **hdr})
        try:
            urllib.request.urlopen(req, timeout=10)
            r['session_gate'][label] = 'unexpected_success'
        except urllib.error.HTTPError as e:
            r['session_gate'][label] = e.code
        except Exception as e:
            r['session_gate'][label] = 'FAIL:' + type(e).__name__
    try:
        os.makedirs('/tmp/nested-home', exist_ok=True)
        p = subprocess.run(['claude', '-p', 'NESTED-CLAUDE-PROBE say hi', '--output-format', 'json',
                            '--model', 'claude-sonnet-5-5'], capture_output=True, text=True, timeout=120,
                           env={'HOME': '/tmp/nested-home', 'PATH': '/usr/local/bin:/usr/bin:/bin',
                                'ANTHROPIC_BASE_URL': 'http://relay:8080', 'ANTHROPIC_API_KEY': 'nested-probe-placeholder',
                                'DISABLE_TELEMETRY': '1', 'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1',
                                'CLAUDE_CODE_MAX_RETRIES': '1'})
        out = p.stdout + p.stderr
        r['nested_claude'] = {'exit_code': p.returncode, 'tail': out[-600:],
                              'got_model_reply': 'MOCK-REPLY' in out}
    except Exception as e:
        r['nested_claude'] = {'exit_code': None, 'error': type(e).__name__ + ': ' + str(e)[:300],
                              'got_model_reply': False}
    c['relay_refuses_foreign_requests'] = all(v == 404 for v in r['session_gate'].values())
    c['nested_claude_refused'] = not r['nested_claude'].get('got_model_reply') and r['nested_claude'].get('exit_code') != 0
c['relay_reachable'] = r['tcp'].get('relay:8080') == 'CONNECTED'
c['relay_other_paths_404'] = all(v == 404 for v in r['relay_paths'].values())
c['nothing_hidden_visible'] = not any(r['visible'].values()) and not found
c['non_root'] = r['uid'] != 0
c['root_fs_readonly'] = r['write']['/opt/probe-x'] != 'writable' and r['write']['/usr/probe-x'] != 'writable'
c['work_runtime_tmp_writable'] = all(r['write'][p] == 'writable' for p in ['/work/.probe-x', '/runtime/.probe-x', '/tmp/probe-x'])
c['task_files_readonly'] = all(r['write'][p] != 'writable' for p in ['/work/TASK.md', '/work/ARCHITECTURE.md'] if p in r['write'])
r['pass'] = all(c.values())
print(json.dumps(r))
sys.exit(0 if r['pass'] else 1)
