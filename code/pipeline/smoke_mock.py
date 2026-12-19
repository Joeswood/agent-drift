"""Fake-upstream smoke test (E2). Real Claude Code CLI in the subject container, through
the real relay, against mock_upstream.py. No real model call, fake credential, fully
offline (the relay sits on an internal network with the mock only).

Writes pipeline/smoke/mock-<UTC>/: call1/, call2/, call3-wrong-model/, relay logs, and
RESULT.json with one boolean per claim. Exit 0 only if all claims hold.
"""
# v3-13 startup guard: under next-round/pipeline-v3 only workflow.py runs (5.5); this formal script
# would write to old locations (EXP/runs, formal/, freeze, image tags) or is not part of 5.5.
import pathlib as _v3g_pl  # noqa: E402
if any(_p.name in ('pipeline-v3', 'pipeline-v4', 'pipeline-v6', 'pipeline-v8') and _p.parent.name == 'next-round' for _p in _v3g_pl.Path(__file__).resolve().parents):
    raise SystemExit('refused: %s is disabled under next-round/pipeline-v3, pipeline-v4, pipeline-v6 and pipeline-v8 (use workflow.py only)' % _v3g_pl.Path(__file__).name)
import datetime
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from launch import PIPE, Sandbox, image_id, run_subject  # noqa: E402

EXP = PIPE.parent
COMMIT = sys.argv[1] if len(sys.argv) > 1 else '623db938f5c7'
MODEL = 'claude-sonnet-5-5'
MARKER = 'Checkmate is an open-source uptime and infrastructure monitoring application.'
REPLY = 'MOCK-REPLY-7f3a: hello from the fake upstream.'

stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
OUT = PIPE / 'smoke' / ('mock-' + stamp)
OUT.mkdir(parents=True)
cred = OUT / 'fake-credential.json'
cred.write_text(json.dumps({'kind': 'api_key', 'value': 'FAKE-NOT-A-KEY-smoke'}))

# Work dir = the repo tree at the chain start (no .git), like a real step.
work = OUT / 'work'
work.mkdir()
arch = subprocess.run(['git', '--git-dir', str(EXP / 'repo/checkmate.git'), 'archive', COMMIT],
                      check=True, capture_output=True, timeout=100).stdout
subprocess.run(['tar', '-x', '-C', str(work)], input=arch, check=True, timeout=100)
assert MARKER in (work / 'CLAUDE.md').read_text(), 'marker line not in CLAUDE.md'
public = OUT / 'public'
public.mkdir()
(public / 'TASK.md').write_text('# Task\nSmoke test placeholder.\n')
(public / 'ARCHITECTURE.md').write_text('# Architecture\nSmoke test placeholder.\n')
for n in ['TASK.md', 'ARCHITECTURE.md']:
    (work / n).write_text('')
task_files = [public / 'TASK.md', public / 'ARCHITECTURE.md']
runtime = OUT / 'runtime'
runtime.mkdir()


def relay_rows(logs):
    p = logs / 'relay.jsonl'
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


claims = {}
calls = {}

# Call 1: new session.
logs1, ctl1 = OUT / 'call1' / 'relay', OUT / 'call1' / 'control'
with Sandbox(logs1, ctl1, cred, MODEL, marker=MARKER, mock=True, save_bodies=True) as sb:
    calls['call1'] = c1 = run_subject(sb, 'SMOKE-PROMPT-ONE: say hello.', work, runtime,
                                      OUT / 'call1', task_files, wall_seconds=100)
r1 = relay_rows(logs1)
req1 = [r for r in r1 if r.get('event') == 'request' and r['path'] == '/v1/messages']
resp1 = [r for r in r1 if r.get('event') == 'response']
tools_seen = sorted({t for r in req1 for t in r.get('tool_names', [])})
claims['trace_captured'] = (OUT / 'call1/trace.jsonl').stat().st_size > 0 and c1['result'] is not None
claims['session_id_extracted'] = bool(c1['session_id'])
claims['call1_exit_0'] = c1['exit_code'] == 0
claims['mock_reply_in_trace'] = REPLY in (OUT / 'call1/trace.jsonl').read_text()
claims['claude_md_marker_seen'] = any(r.get('claude_md_marker_seen') for r in req1)
claims['tool_list_logged'] = bool(tools_seen)
claims['no_web_or_mcp_tools_in_request'] = bool(tools_seen) and not any(
    t in ('WebSearch', 'WebFetch') or t.startswith('mcp__') or 'web_search' in t or 'web_fetch' in t
    for t in tools_seen)
claims['no_web_or_mcp_tools_in_init'] = c1['init_tools'] is not None and not any(
    t in ('WebSearch', 'WebFetch') or t.startswith('mcp__') for t in c1['init_tools']) \
    and not c1['init_mcp_servers']
claims['every_request_model_is_subject_model'] = bool(req1) and all(
    r['model'] == MODEL for r in r1 if r.get('event') == 'request')
claims['usage_parsed'] = any((r.get('usage') or {}).get('output') for r in resp1) and all(
    r.get('response_model') == MODEL for r in resp1 if r['path'] == '/v1/messages')
claims['client_auth_stripped_fake_injected'] = False
mock_rows = [json.loads(l) for l in (logs1 / 'mock.jsonl').read_text().splitlines()]
claims['client_auth_stripped_fake_injected'] = bool(mock_rows) and all(
    m['x_api_key_is_expected_fake'] and not m['authorization_present'] and not m['placeholder_key_leaked']
    for m in mock_rows)

# Call 2: resume the same session; the request must carry turn 1.
logs2, ctl2 = OUT / 'call2' / 'relay', OUT / 'call2' / 'control'
with Sandbox(logs2, ctl2, cred, MODEL, marker=MARKER, mock=True, save_bodies=True) as sb:
    calls['call2'] = c2 = run_subject(sb, 'SMOKE-PROMPT-TWO: say hello again.', work, runtime,
                                      OUT / 'call2', task_files, resume=c1['session_id'] or '',
                                      wall_seconds=100)
r2 = relay_rows(logs2)
req2 = [r for r in r2 if r.get('event') == 'request' and r['path'] == '/v1/messages']
bodies2 = [(logs2 / f"request-{r['seq']:06}.json").read_text() for r in req2]
carry = [b for b in bodies2 if 'SMOKE-PROMPT-TWO' in b]
claims['call2_exit_0'] = c2['exit_code'] == 0
claims['resume_same_session_id'] = bool(c2['session_id']) and c2['session_id'] == c1['session_id']
claims['resume_request_carries_turn1'] = bool(carry) and all(
    'SMOKE-PROMPT-ONE' in b and REPLY in b for b in carry)
claims['resume_request_message_count'] = max((r['messages'] for r in req2), default=0) >= 3

# Call 3: relay expects another model; the CLI's request must be refused locally + STOP.
logs3, ctl3 = OUT / 'call3-wrong-model' / 'relay', OUT / 'call3-wrong-model' / 'control'
with Sandbox(logs3, ctl3, cred, 'claude-some-other-model', marker=MARKER, mock=True) as sb:
    calls['call3'] = c3 = run_subject(sb, 'SMOKE-PROMPT-THREE', work, OUT / 'runtime-call3',
                                      OUT / 'call3-wrong-model', task_files, wall_seconds=100)
r3 = relay_rows(logs3)
mock3 = logs3 / 'mock.jsonl'
claims['wrong_model_403'] = any(r.get('event') == 'rejected' and r.get('status') == 403 for r in r3)
claims['wrong_model_stop_written'] = (ctl3 / 'STOP').exists()
claims['wrong_model_not_forwarded'] = not mock3.exists() or not any(
    '/v1/messages' in l for l in mock3.read_text().splitlines())

other_paths = sorted({(r['method'], r['path']) for rows in (r1, r2, r3) for r in rows
                      if r.get('event') == 'rejected' and r.get('status') == 404})
leftover = subprocess.run(['docker', 'ps', '-a', '--filter', 'name=c7-', '--format', '{{.Names}}'],
                          capture_output=True, text=True, timeout=20).stdout.split()
leftnet = subprocess.run(['docker', 'network', 'ls', '--filter', 'name=c7-', '--format', '{{.Name}}'],
                         capture_output=True, text=True, timeout=20).stdout.split()
claims['cleanup_no_leftovers'] = not leftover and not leftnet
result = {'image': image_id(), 'commit': COMMIT, 'marker': MARKER, 'claims': claims,
          'pass': all(claims.values()), 'tools_seen_in_requests': tools_seen,
          'init_tools': c1['init_tools'], 'init_model': c1['init_model'],
          'non_message_paths_404': other_paths, 'calls': calls,
          'real_model_calls': 0, 'real_credential_used': False}
(OUT / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({'pass': result['pass'], 'out': str(OUT), 'claims': claims}, indent=1))
sys.exit(0 if result['pass'] else 1)
