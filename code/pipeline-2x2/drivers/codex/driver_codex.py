"""Subject driver: Codex CLI 0.156.1 + gpt-6-luna behind the chain7 Codex relay.

Same interface as pipeline/driver_claude.py, so `subject.driver = codex | claude_code` swaps one
module (see INTEGRATION.md):

  NAME, SESSION_HEADER, WEB_TOOLS, USAGE_KEYS
  new_session_id(resume)  Codex picks its own thread id, so a new session has no id before the
                          call: returns resume (or None). session_allow(resume) gives the relay
                          gate record (fixed id, or bind_first).
  subject_env()           env for agent_entry_codex.py: AGENT_CODEX_SPEC (model, flags, -c config,
                          CODEX_HOME keep list), all from protocol config, nothing hard-coded there
  config(protocol)        protocol['drivers']['codex'], else protocol.codex.json (placeholder)
  subject_profile()       model / effort / reasoning summary for the Codex subject
  relay_env()             RELAY_CONFIG for relay_codex.py (guards, session headers, quota, infra pause)
  parse_trace()           codex exec --json trace -> the CALL fields the Claude driver gives
  is_api_error_result()   kept for the interface (Codex API failures give no result row)
  usage_from_relay_log()  token usage + latest quota-type headers from relay.jsonl
  budget_signal()         x-codex-* headers -> utilization (0..1) and window reset (epoch)
  disallowed_tool_uses()  tool uses in a trace that the protocol disallows
  api_error(call)         the call ended in an API/upstream error (infrastructure, protocol L29)
  model_turns(trace)      model responses inferred from the trace (record-only reconciliation, L31)
  MODEL_PATHS             relay paths that are model requests

Config source (2026-10-25 night, integration): protocol['drivers']['codex'] and
protocol['subjectProfiles']['codex'] of the protocol passed in; with no protocol passed, those
sections of pipeline/protocol.json; protocol.codex.json only if protocol.json has neither.
"""
import datetime
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRAGMENT = HERE / 'protocol.codex.json'
PROTOCOL = HERE.parent.parent / 'protocol.json'
MODEL_PATHS = ('/v1/responses',)
TOOL_ITEMS = ('command_execution', 'file_change', 'mcp_tool_call', 'web_search', 'collab_tool_call', 'todo_list')
NAME = 'codex'
SESSION_HEADER = 'session-id'
WEB_TOOLS = ('web_search',)
USAGE_KEYS = ['input', 'output', 'cache_creation', 'cache_read']
EXTRA_USAGE_KEYS = ['reasoning', 'reasoning_summary_chars']


def _fragment():
    return json.loads(FRAGMENT.read_text())


def _default_protocol():
    try:
        return json.loads(PROTOCOL.read_text())
    except (OSError, ValueError):
        return {}


def config(protocol=None):
    p = protocol or _default_protocol()
    return (p.get('drivers') or {}).get(NAME) or _fragment()['driver']


def subject_profile(protocol=None):
    p = protocol or _default_protocol()
    prof = (p.get('subjectProfiles') or {}).get(NAME)
    if prof:
        return prof
    subj = p.get('subject') or {}
    if subj.get('driver') == NAME and subj.get('reasoningSummary'):
        return subj
    return _fragment()['subjectProfile']


def _fill(v, cfg, prof):
    if isinstance(v, str):
        return (v.replace('{subject.model}', prof['model']).replace('{subject.effort}', prof['effort'])
                .replace('{subject.reasoningSummary}', prof['reasoningSummary'])
                .replace('{relayBaseUrl}', cfg['relayBaseUrl']))
    if isinstance(v, list):
        return [_fill(x, cfg, prof) for x in v]
    if isinstance(v, dict):
        return {k: _fill(x, cfg, prof) for k, x in v.items()}
    return v


def new_session_id(resume=None):
    return resume or None


def session_allow(resume=None, scope=None):
    """Gate record for the relay (control/SESSION_ALLOW).
    Formal shapes (scope None): {"sessionId": id} (resume) or {"mode": "bind_first"} (new session).
    v3 long-session mode (CHANGES.json v3-05, from v2 c05): a resume of a long-session chain-run
    passes scope = {"scope": "chain_long_session", "chainRun": ..., "step": k, ...}; the record is
    then {"sessionId": id, **scope}. relay_codex.py reads only sessionId / mode, so the relay still
    forwards exactly one thread id per call; the extra keys are an audit trail. A scope without a
    resume id is refused (a long-session gate is never bind_first)."""
    if scope is None:
        return {'sessionId': resume} if resume else {'mode': 'bind_first'}
    if not resume:
        raise ValueError('long-session gate needs the registered thread id')
    return {'sessionId': resume, **{k: v for k, v in scope.items() if k not in ('sessionId', 'mode')}}


def codex_spec(protocol=None):
    cfg, prof = config(protocol), subject_profile(protocol)
    return {'model': prof['model'], 'globalFlags': cfg['globalFlags'], 'execFlags': cfg['execFlags'],
            'cliConfig': _fill(cfg['cliConfig'], cfg, prof), 'codexHomeKeep': cfg['codexHomeKeep']}


def subject_env(subject_protocol=None, session_id=None, protocol=None):
    """subject_protocol is accepted for interface parity; the Codex settings come from the
    driver config and the Codex subject profile (protocol or protocol.codex.json)."""
    return {'AGENT_CODEX_SPEC': json.dumps(codex_spec(protocol)), 'AGENT_SESSION_ID': session_id or ''}


def relay_env(protocol=None):
    cfg, prof = config(protocol), subject_profile(protocol)
    up = cfg['upstream']
    rc = {'checks': _fill(cfg['relayChecks'], cfg, prof), 'responseModels': _fill(cfg['responseModels'], cfg, prof),
          'sessionHeaders': cfg['sessionHeaders'], 'allowedPaths': up['allowedPaths'],
          'upstreamBase': up['base'], 'upstreamPathMap': up['pathMap'], 'forwardHeaders': up['forwardHeaders'],
          'quota': {k: v for k, v in cfg['quota'].items() if k != 'status'},
          'infraPause': {'statusCodes': cfg['infraPause']['statusCodes']}}
    return {'RELAY_CONFIG': json.dumps(rc)}


def _rows(path):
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
    return rows


def _tool_name(item):
    t = item.get('type')
    if t == 'command_execution':
        return 'command_execution'
    if t == 'file_change':
        return 'file_change'
    if t == 'mcp_tool_call':
        return 'mcp__%s__%s' % (item.get('server'), item.get('tool'))
    if t == 'web_search':
        return 'web_search'
    if t == 'collab_tool_call':
        return 'collab:%s' % (item.get('tool') or '?')
    if t == 'todo_list':
        return 'todo_list'
    return None


def parse_trace(path):
    """codex exec --json -> the same top-level keys as driver_claude.parse_trace.
    result: a result-like row when the last turn completed ({'type': 'result', 'subtype':
    'success', 'result': last agent message, 'usage': turn usage}); None when the last turn
    failed or never ended (the workflow then counts the call as infrastructure, like a Claude
    call without a result row)."""
    rows = _rows(path)
    sids = [r.get('thread_id') for r in rows if r.get('type') == 'thread.started' and r.get('thread_id')]
    seen, tool_uses, messages, reasoning = set(), [], [], []
    for r in rows:
        if r.get('type') not in ('item.started', 'item.completed', 'item.updated'):
            continue
        item = r.get('item') or {}
        iid = item.get('id')
        if item.get('type') == 'agent_message' and r.get('type') == 'item.completed':
            messages.append(item.get('text') or '')
        if item.get('type') == 'reasoning' and r.get('type') == 'item.completed':
            reasoning.append(item.get('text') or '')
        name = _tool_name(item)
        if name and (iid, name) not in seen:
            seen.add((iid, name))
            tool_uses.append(name)
    turns = [r for r in rows if r.get('type') in ('turn.completed', 'turn.failed')]
    last = turns[-1] if turns else None
    res = None
    if last and last.get('type') == 'turn.completed':
        res = {'type': 'result', 'subtype': 'success', 'is_error': False,
               'result': messages[-1] if messages else '', 'usage': last.get('usage'),
               'num_turns': sum(1 for r in rows if r.get('type') == 'turn.completed')}
    failed = [r.get('error') for r in rows if r.get('type') == 'turn.failed']
    errors = [r.get('message') for r in rows if r.get('type') == 'error']
    return {'session_id': sids[0] if sids else None, 'session_ids': sorted(set(sids)),
            'result': res, 'tool_uses': tool_uses,
            'web_tool_uses': [t for t in tool_uses if t in WEB_TOOLS],
            'init_tools': None, 'init_mcp_servers': None, 'init_model': None, 'init_keys': [],
            'result_is_api_error': bool(failed) and res is None,
            'driver_detail': {'driver': NAME, 'turn_failed': failed[-5:], 'error_rows': len(errors),
                              'error_messages': errors[-5:], 'reasoning_items': len(reasoning),
                              'reasoning_chars': sum(len(x) for x in reasoning),
                              'reasoning_items_nonempty': sum(1 for x in reasoning if x.strip()),
                              'agent_messages': len(messages)}}


def is_api_error_result(result):
    """Interface parity. Codex reports an API give-up as turn.failed (no result row), which
    parse_trace already turns into result=None."""
    return False if result is None else bool(result.get('is_error'))


def api_error(call):
    """Protocol L29: the call ended in an API/upstream error. Codex gives up with turn.failed
    (or ends without a completed last turn: parse_trace result None) and exits non-zero. Counted
    as infrastructure, never as a normal round. A timeout or a quota/infra pause is not counted
    here (the workflow handles those first)."""
    if call.get('timed_out') or call.get('aborted'):
        return False
    d = call.get('driver_detail') or {}
    if call.get('result') is None:
        return bool(d.get('turn_failed')) or bool(d.get('error_rows')) or call.get('exit_code') not in (0, None)
    return call.get('exit_code') not in (0, None) and bool(d.get('turn_failed') or d.get('error_rows'))


def model_turns(path):
    """Model responses inferred from codex exec --json: within each turn, one response per
    group of consecutive tool items (the response that asked for them) plus one for the items
    after the last group (the closing answer). Record-only (reconciliation with the relay log);
    compaction requests and client retries are not visible in the trace."""
    n = 0
    order, kinds = [], {}

    def close_turn():
        nonlocal n
        groups, tail, prev_tool = 0, False, False
        for iid in order:
            t = kinds[iid]
            if t in TOOL_ITEMS:
                if not prev_tool:
                    groups += 1
                prev_tool, tail = True, False
            elif t in ('agent_message', 'reasoning'):
                prev_tool, tail = False, True
        n += groups + (1 if tail else 0)
        order.clear()
        kinds.clear()
    in_turn = False
    for r in _rows(path):
        t = r.get('type')
        if t == 'turn.started':
            if in_turn:
                close_turn()
            in_turn = True
        elif t in ('item.started', 'item.completed', 'item.updated'):
            item = r.get('item') or {}
            iid = item.get('id') or ('anon-%d' % len(order))
            if iid not in kinds:
                order.append(iid)
            kinds[iid] = item.get('type')
        elif t in ('turn.completed', 'turn.failed'):
            close_turn()
            in_turn = False
    if in_turn:
        close_turn()
    return n


def response_complete(row):
    """Relay 'response' row (relay_codex.py): 200 and the stream reached response.completed.
    Review 4b §2 ⑤."""
    return row.get('event') == 'response' and row.get('status') == 200 and row.get('completed') is True


def request_session(row):
    """Session id of a relay 'request' row (session-id header)."""
    return (row.get('session_headers') or {}).get('session-id')


def disallowed_tool_uses(tool_uses, disallowed=()):
    """Codex equivalents of the owner's list (WebSearch/WebFetch -> web_search, Agent ->
    collab:*, MCP -> mcp__*)."""
    return [t for t in tool_uses if t in WEB_TOOLS or (t or '').startswith('mcp__')
            or (t or '').startswith('collab:') or t in (disallowed or ())]


def usage_from_relay_log(path):
    usage = {'requests': 0, **{k: 0 for k in USAGE_KEYS + EXTRA_USAGE_KEYS}}
    latest = None
    for row in _rows(path):
        if row.get('event') == 'response':
            usage['requests'] += 1
            for k in USAGE_KEYS + ['reasoning']:
                usage[k] += (row.get('usage') or {}).get(k) or 0
            usage['reasoning_summary_chars'] += row.get('reasoning_summary_chars') or 0
            if row.get('ratelimit_headers'):
                latest = {'at': row.get('ts'), 'headers': row['ratelimit_headers']}
    return usage, latest


def _epoch(v, at=None):
    v = (v or '').strip() if isinstance(v, str) else ('' if v is None else str(v))
    if not v:
        return None
    try:
        x = float(v)
        if x > 1e12:
            return x / 1000.0
        return x if x > 1e9 else None
    except ValueError:
        pass
    try:
        return datetime.datetime.fromisoformat(v.replace('Z', '+00:00')).timestamp()
    except ValueError:
        return None


def budget_signal(headers, cfg=None, at=None):
    """Highest utilization over the x-codex-* families. Shapes read: <family>-used-percent
    (always 0..100: the ping of 10-25 saw integer percents such as "2"), or <family>-limit with <family>-remaining. Reset: <family>-reset-at
    (epoch/ISO) or <family>-reset-after-seconds (added to `at`, the response time, else now).
    None when nothing is readable (then only the 429 pause applies)."""
    B = cfg or config()['budget']
    h = {k.lower(): v for k, v in (headers or {}).items()}
    sufs = {B['utilizationSuffix']: 'utilization', B['limitSuffix']: 'limit',
            B['remainingSuffix']: 'remaining', B['resetSuffix']: 'reset',
            B.get('resetAfterSuffix', '-reset-after-seconds'): 'reset_after'}
    fams = {}
    for k, v in h.items():
        if not k.startswith(B['headerPrefix']):
            continue
        for suf, role in sorted(sufs.items(), key=lambda x: -len(x[0])):
            if k.endswith(suf):
                fams.setdefault(k[:-len(suf)], {})[role] = v
                break
    base = None
    if at:
        try:
            base = datetime.datetime.fromisoformat(str(at).replace('Z', '+00:00')).timestamp()
        except ValueError:
            base = None
    best = None
    unexpected = []
    for fam, d in fams.items():
        u = None
        try:
            if 'utilization' in d:
                # Always a percent. The old "u > 1 then /100" rule read 1 % as 100 % and paused the chain.
                # Shape guard (review 4b §3): a trailing '%' is stripped; a value written with a decimal
                # point and <= 1 (e.g. "0.85") is not the shape the ping saw, so it is read as a fraction
                # and flagged (the workflow records infra event budget_header_shape_unexpected).
                u, shape = utilization_percent(d['utilization'])
                if shape:
                    unexpected.append({'family': fam, 'value': d['utilization'], 'readAs': u, 'reason': shape})
            elif 'limit' in d and 'remaining' in d and float(d['limit']) > 0:
                u = 1.0 - float(d['remaining']) / float(d['limit'])
        except ValueError:
            u = None
        if u is None:
            continue
        reset = _epoch(d.get('reset'))
        if reset is None and d.get('reset_after') is not None:
            try:
                reset = (base or time.time()) + float(d['reset_after'])
            except ValueError:
                reset = None
        cand = {'family': fam, 'utilization': round(u, 4), 'resetEpoch': reset,
                'reset': d.get('reset') or d.get('reset_after')}
        if best is None or cand['utilization'] > best['utilization']:
            best = cand
    if best is not None and unexpected:
        best = {**best, 'shapeUnexpected': unexpected}
    return best


def utilization_percent(v):
    """<family>-used-percent -> (fraction, None) or (fraction, reason) when the shape is unexpected.
    Expected (ping 10-25): integer percent strings such as "2". A trailing '%' is stripped.
    A value with a decimal point and <= 1 is read as a fraction, flagged 'fraction_like'."""
    s = str(v).strip()
    if s.endswith('%'):
        s = s[:-1].strip()
    x = float(s)
    if '.' in s and x <= 1.0:
        return x, 'fraction_like'
    return x / 100.0, None
