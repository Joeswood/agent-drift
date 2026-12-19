"""Session-gate smoke (review 3.5, 2026-10-25 night). Real Claude Code 2.1.304, real relay
with RELAY_REQUIRE_SESSION=1, mock upstream in tool-first mode (one call = several requests).
Fake credential, offline, no model call.

Claims:
  - with --session-id <uuid> every request (all paths, including count_tokens and any
    background request) carries x-claude-code-session-id == <uuid>; nothing rejected
  - --resume <uuid> in a second call keeps the id; nothing rejected
  - the protocol's disallowed tools are absent from init tools and from the requests' tool
    lists; their tool_use count in the traces is 0
Writes pipeline/smoke/session-<UTC>/RESULT.json.
"""
# v3-13 startup guard: under next-round/pipeline-v3 only workflow.py runs (5.5); this formal script
# would write to old locations (EXP/runs, formal/, freeze, image tags) or is not part of 5.5.
import pathlib as _v3g_pl  # noqa: E402
if any(_p.name in ('pipeline-v3', 'pipeline-v4', 'pipeline-v6', 'pipeline-v8') and _p.parent.name == 'next-round' for _p in _v3g_pl.Path(__file__).resolve().parents):
    raise SystemExit('refused: %s is disabled under next-round/pipeline-v3, pipeline-v4, pipeline-v6 and pipeline-v8 (use workflow.py only)' % _v3g_pl.Path(__file__).name)
import datetime
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from launch import PIPE, Sandbox, image_id, run_subject  # noqa: E402

import driver_claude  # noqa: E402

P = json.loads((PIPE / 'protocol.json').read_text())
PROF = driver_claude.subject_profile(P)  # Claude Code smoke: always the claude_code profile
MODEL = PROF['model']
DIS = P['subject']['disallowedTools']
stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
OUT = PIPE / 'smoke' / ('session-' + stamp)
OUT.mkdir(parents=True)
cred = OUT / 'fake-credential.json'
cred.write_text(json.dumps({'kind': 'api_key', 'value': 'FAKE-NOT-A-KEY-session'}))
work, runtime = OUT / 'work', OUT / 'runtime'
(work / 'server').mkdir(parents=True)
runtime.mkdir()
sid = str(uuid.uuid4())
env = {'AGENT_MODEL': MODEL, 'AGENT_EFFORT': PROF['effort'], 'AGENT_DISALLOWED_TOOLS': ','.join(DIS)}
claims, calls = {}, {}
for i, resume in [(1, ''), (2, sid)]:
    d = OUT / ('call%d' % i)
    with Sandbox(d / 'relay', d / 'control', cred, MODEL, mock=True, mock_env={'MOCK_TOOL_FIRST': '1'},
                 session_allow=sid) as sb:
        c = run_subject(sb, 'SESSION-SMOKE %d: run the tool.' % i, work, runtime, d, resume=resume,
                        wall_seconds=200, extra_env={**env, 'AGENT_SESSION_ID': sid})
    calls[i] = c
    relay = [json.loads(x) for x in (d / 'relay' / 'relay.jsonl').read_text().splitlines()]
    mock = [json.loads(x) for x in (d / 'relay' / 'mock.jsonl').read_text().splitlines()] \
        if (d / 'relay' / 'mock.jsonl').exists() else []
    reqs = [r for r in relay if r.get('event') == 'request']
    tools = sorted({t for r in reqs for t in r.get('tool_names', [])})
    trace_tools = c['tool_uses']
    claims['call%d_exit_0' % i] = c['exit_code'] == 0 and c['result'] is not None
    claims['call%d_session_is_fixed' % i] = c['session_id'] == sid
    # call 2 resumes a conversation that already has a tool_result, so the mock answers text
    claims['call%d_requests' % i] = len(reqs) >= (2 if i == 1 else 1)
    claims['call%d_every_request_has_fixed_header' % i] = bool(reqs) and all(r.get('session_header') == sid for r in reqs)
    claims['call%d_none_rejected' % i] = not any(r.get('event') == 'session_rejected' for r in relay)
    claims['call%d_all_forwarded' % i] = len(mock) == len(reqs)
    if i == 1:
        claims['call1_tool_ran'] = 'Bash' in trace_tools
    claims['call%d_disallowed_absent_from_init' % i] = c['init_tools'] is not None and not any(
        t in DIS or t.startswith('mcp__') for t in c['init_tools'])
    claims['call%d_disallowed_absent_from_requests' % i] = bool(tools) and not any(
        t in DIS or t.startswith('mcp__') for t in tools)
    claims['call%d_disallowed_tool_uses_0' % i] = not any(t in DIS or (t or '').startswith('mcp__') for t in trace_tools)
    calls[i]['request_paths'] = sorted({r['path'] for r in reqs})
    calls[i]['requests'] = len(reqs)
    calls[i]['request_tools'] = tools
res = {'image': image_id(), 'session_id': sid, 'disallowed': DIS, 'claims': claims,
       'pass': all(claims.values()), 'calls': calls, 'real_model_calls': 0}
(OUT / 'RESULT.json').write_text(json.dumps(res, indent=1) + '\n')
print(json.dumps({'pass': res['pass'], 'out': str(OUT), 'claims': claims,
                  'requests': {i: calls[i]['requests'] for i in calls},
                  'paths': {i: calls[i]['request_paths'] for i in calls},
                  'init_tools': calls[1]['init_tools']}, indent=1))
sys.exit(0 if res['pass'] else 1)
