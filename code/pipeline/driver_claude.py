"""Subject driver: Claude Code (2.1.304, headless) behind the chain7 relay.

Everything in the pipeline that only holds for Claude Code lives here, so a later
`subject.driver` switch (e.g. Codex CLI; round 2's Codex driver is in
round2-preparation-2026-10-08/freeze-repo/pipeline/) can swap one module:

  SESSION_HEADER          request header that carries the session id (relay session gate)
  subject_profile()       model / effort / cli: protocol subjectProfiles.claude_code (else subject)
  new_session_id()        session id fixed before a call (--session-id / --resume)
  subject_env()           env for agent_entry.py (model, effort, disallowed tools, session id)
  relay_env()             env for relay.py that names the session header
  parse_trace()           stream-json trace -> CALL fields (session, result row, tool uses, init)
  is_api_error_result()   result row that is really an API give-up ('API Error: ...')
  usage_from_relay_log()  token usage + latest rate-limit headers from relay.jsonl
  budget_signal()         rate-limit headers -> utilization (0..1) and window reset (epoch)
  disallowed_tool_uses()  tool uses in a trace that the protocol disallows
  api_error(call)         the call ended in an API/upstream error (infrastructure, protocol L29)
  model_turns(trace)      model responses seen in the trace (record-only reconciliation, L31)
  MODEL_PATHS             relay paths that are model requests
"""
import datetime
import json
import uuid
from pathlib import Path

NAME = 'claude_code'
SESSION_HEADER = 'x-claude-code-session-id'
WEB_TOOLS = ('WebSearch', 'WebFetch')
USAGE_KEYS = ['input', 'output', 'cache_creation', 'cache_read']
MODEL_PATHS = ('/v1/messages',)


def new_session_id(resume=None):
    return resume or str(uuid.uuid4())


def subject_profile(protocol):
    """model / effort / cli of the Claude Code subject: protocol subjectProfiles.claude_code,
    else the subject section (protocol files before the driver switch)."""
    prof = (protocol.get('subjectProfiles') or {}).get(NAME)
    return prof if prof else protocol['subject']


def subject_env(subject_protocol, session_id, protocol=None):
    """subject_protocol: the shared subject section (disallowedTools). Model and effort come
    from the claude_code profile when the whole protocol is given, else from subject_protocol."""
    P = subject_protocol
    prof = subject_profile(protocol) if protocol else P
    return {'AGENT_MODEL': prof['model'], 'AGENT_EFFORT': prof['effort'],
            'AGENT_DISALLOWED_TOOLS': ','.join(P['disallowedTools']), 'AGENT_SESSION_ID': session_id}


def config(protocol):
    return protocol['drivers'][NAME]


def relay_env(protocol):
    """Relay env from protocol.json drivers.claude_code: session header, ordered guard checks
    (values filled from the subject section) and the quota matcher / header names."""
    cfg, subj = config(protocol), subject_profile(protocol)
    checks = []
    for c in cfg['relayChecks']:
        c = dict(c)
        if isinstance(c.get('value'), str):
            c['value'] = c['value'].replace('{subject.model}', subj['model']).replace('{subject.effort}', subj['effort'])
        checks.append(c)
    return {'RELAY_SESSION_HEADER': cfg['sessionHeader'], 'RELAY_CHECKS': json.dumps(checks),
            'RELAY_QUOTA_CONFIG': json.dumps(cfg['quota'])}


def parse_trace(path):
    rows = []
    p = Path(path)
    if p.exists():
        for line in p.read_text(errors='replace').splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict):
                rows.append(r)
    sids = [r.get('session_id') for r in rows if r.get('session_id')]
    result = [r for r in rows if r.get('type') == 'result']
    tool_uses = []
    for r in rows:
        if r.get('type') == 'assistant':
            for c in (r.get('message') or {}).get('content') or []:
                if isinstance(c, dict) and c.get('type') == 'tool_use':
                    tool_uses.append(c.get('name'))
    init = next((r for r in rows if r.get('type') == 'system' and r.get('subtype') == 'init'), {})
    res = result[-1] if result else None
    return {'session_id': sids[0] if sids else None, 'session_ids': sorted(set(sids)),
            'result': res, 'tool_uses': tool_uses,
            'web_tool_uses': [t for t in tool_uses if t in WEB_TOOLS],
            'init_tools': init.get('tools'), 'init_mcp_servers': init.get('mcp_servers'),
            'init_model': init.get('model'), 'init_keys': sorted(init.keys()),
            'result_is_api_error': is_api_error_result(res)}


def is_api_error_result(result):
    """Measured 2026-10-25: after giving up on an API error Claude Code prints a result row
    (subtype success) whose text starts with 'API Error:'; the isolation smoke's 404 case also
    carries api_error_status and is_error=true."""
    if not result:
        return False
    return bool(result.get('api_error_status')) or str(result.get('result') or '').startswith('API Error:')


def api_error(call):
    """Protocol L29: the call ended in an API/upstream error. Claude Code prints a result row
    after giving up (subtype success): api_error_status or terminal_reason api_error, or the text
    'API Error:' together with is_error or a non-zero exit code. A timeout is not counted here."""
    if call.get('timed_out'):
        return False
    res = call.get('result')
    if not isinstance(res, dict):
        return False
    if res.get('api_error_status') or res.get('terminal_reason') == 'api_error':
        return True
    return str(res.get('result') or '').startswith('API Error:') and (
        bool(res.get('is_error')) or call.get('exit_code') not in (0, None))


def model_turns(path):
    """Model responses in a stream-json trace: distinct assistant message ids (one per API
    response; Claude Code splits a response into one row per content block with the same id).
    Synthetic messages (model '<synthetic>', e.g. the API-error message) are not responses."""
    ids, anon = set(), 0
    p = Path(path)
    if not p.exists():
        return 0
    for line in p.read_text(errors='replace').splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict) or r.get('type') != 'assistant':
            continue
        m = r.get('message') or {}
        if m.get('model') == '<synthetic>':
            continue
        if m.get('id'):
            ids.add(m['id'])
        else:
            anon += 1
    return len(ids) + anon


def response_complete(row):
    """Relay 'response' row (relay.py): the upstream returned a complete message (200, a
    stop_reason from message_delta/whole body, no error event). Review 4b §2 ⑤."""
    return row.get('event') == 'response' and row.get('status') == 200 and bool(row.get('stop_reason')) \
        and not row.get('upstream_errors')


def request_session(row):
    """Session id of a relay 'request' row."""
    return row.get('session_header')


def disallowed_tool_uses(tool_uses, disallowed):
    return [t for t in tool_uses if t in disallowed or (t or '').startswith('mcp__')]


def usage_from_relay_log(path):
    """Token usage summed over the relay's response rows, and the rate-limit headers of the
    latest response that carried any (the relay logs them on every response)."""
    usage = {'requests': 0, **{k: 0 for k in USAGE_KEYS}}
    latest = None
    p = Path(path)
    if p.exists():
        for line in p.read_text().splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('event') == 'response':
                usage['requests'] += 1
                for k in USAGE_KEYS:
                    usage[k] += (row.get('usage') or {}).get(k) or 0
                if row.get('ratelimit_headers'):
                    latest = {'at': row.get('ts'), 'headers': row['ratelimit_headers']}
    return usage, latest


def _epoch(v):
    v = (v or '').strip()
    if not v:
        return None
    try:
        x = float(v)
        return x if x > 1e9 else None
    except ValueError:
        pass
    try:
        return datetime.datetime.fromisoformat(v.replace('Z', '+00:00')).timestamp()
    except ValueError:
        return None


def budget_signal(headers, cfg=None, at=None):
    """Highest utilization over the limit families found in anthropic-ratelimit-* headers.
    Two shapes are read: <family>-utilization (0..1, or 0..100) and <family>-limit with
    <family>-remaining (utilization = 1 - remaining/limit). The reset is <family>-reset.
    Returns None when no family can be read (then only the 429 pause applies).
    at: response time, accepted for interface parity with driver_codex (unused here)."""
    B = cfg or {'headerPrefix': 'anthropic-ratelimit-', 'utilizationSuffix': '-utilization',
                 'limitSuffix': '-limit', 'remainingSuffix': '-remaining', 'resetSuffix': '-reset'}
    h = {k.lower(): v for k, v in (headers or {}).items()}
    sufs = {B['utilizationSuffix']: 'utilization', B['limitSuffix']: 'limit',
            B['remainingSuffix']: 'remaining', B['resetSuffix']: 'reset'}
    fams = {}
    for k, v in h.items():
        if not k.startswith(B['headerPrefix']):
            continue
        for suf, role in sufs.items():
            if k.endswith(suf):
                fams.setdefault(k[:-len(suf)], {})[role] = v
    best = None
    for fam, d in fams.items():
        u = None
        try:
            if 'utilization' in d:
                u = float(d['utilization'])
                u = u / 100.0 if u > 1.0 else u
            elif 'limit' in d and 'remaining' in d and float(d['limit']) > 0:
                u = 1.0 - float(d['remaining']) / float(d['limit'])
        except ValueError:
            u = None
        if u is None:
            continue
        cand = {'family': fam, 'utilization': round(u, 4), 'resetEpoch': _epoch(d.get('reset')),
                'reset': d.get('reset')}
        if best is None or cand['utilization'] > best['utilization']:
            best = cand
    return best
