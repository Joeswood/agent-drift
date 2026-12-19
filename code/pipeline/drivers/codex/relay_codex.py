"""chain7 relay, Codex driver: ChatGPT Codex Responses proxy. Python stdlib only.

Ported from round 2 (round2-preparation-2026-10-08/freeze-repo/pipeline/relay.py) and shaped
like the chain7 Claude relay (pipeline/relay.py): same control files, same log rows, same
quota-pause record. Runs in its own container; it is the only thing the subject container can
reach.

- Forwards only POST to the paths in config allowedPaths (default /v1/responses), mapped to
  upstreamPathMap (default https://chatgpt.com/backend-api/codex/responses). Any other path or
  method: 404, logged. A request with a Content-Encoding other than identity: 415 (the guards
  must be able to read the body).
- Auth: drops every client auth header; reads /auth/auth.json (the owner's Codex login file,
  mounted read-only) on every request and sends `Authorization: Bearer <tokens.access_token>`
  and `ChatGPT-Account-Id: <tokens.account_id>`. Never refreshes, never writes it, never logs
  any value from it.
- Guards, in order (config checks; values filled from protocol subject section):
    session_allowlist   header sessionHeaders[0] must equal the allowed session (see below);
                        every other configured session header that is present must equal it
                        too -> else 404 + `session_rejected` (no STOP: a second codex exec or a
                        curl from the subject's shell is refused, the chain goes on)
    body_equals         dotted body field must equal value          -> else 403 + STOP
    body_in             dotted body field must be one of values     -> else 403 + STOP
    local_tools_only    every tool declaration (top-level `tools` and `tools` inside input
                        items, recursively through namespaces) is type function/custom/namespace;
                        a hosted tool (web_search, image_generation, ...) -> 403 + STOP
- Session gate: control/SESSION_ALLOW is written by the host driver before each call:
    {"sessionId": "<thread id>"}   resume call: only this id is forwarded
    {"mode": "bind_first"}         new-session call: the first guarded request binds its id
                                   (written to control/SESSION_BOUND); afterwards only that id.
  The first request of a codex exec is sent before the model has answered anything, so the
  subject cannot run a command before the bind. Missing/unreadable SESSION_ALLOW -> 404 for all.
- If /control/STOP or /global-control/STOP exists: 503, no forwarding.
- Quota pause (same record as pipeline/relay.py): an upstream answer matching quota
  (statusCodes, or error type/code in bodyErrorCodes in a JSON body or in an SSE
  response.failed / error event) is logged as `rate_limited` with the configured headers and
  control/QUOTA_PAUSE is written with resumeAt = retry-after, else a reset field of the error
  body (resets_at / resets_in_seconds), else the latest reset header, else now + default.
  While a QUOTA_PAUSE (own or global) is in the future, requests are answered locally.
- Infrastructure pause (expired login): an upstream status in infraPause.statusCodes
  (default 401, 403) is logged as `auth_paused` and control/INFRA_PAUSE is written (kind,
  status, message for the owner). While control/INFRA_PAUSE or /global-control/INFRA_PAUSE
  exists, requests are answered 503 locally. The relay never refreshes the login.
- Stream detection: the answer is handled as SSE (parsed event by event and forwarded as a
  stream, Content-Type text/event-stream added toward Codex if the upstream sent none) when
  the upstream says text/event-stream, or the request had stream=true and the status is 200,
  or the body's first non-blank line starts with `event:` / `data:`. The real upstream sends
  no Content-Type (ping 2026-10-25).
- Logged quota headers: x-codex-* only when the name contains used/limit/window/reset/credits/
  plan (x-codex-turn-state is opaque server state and is not logged); set-cookie only as a name.
- Response model: response.model of response.created/completed must be in responseModels
  (default [subject.model]); otherwise STOP (model availability changed mid-run).
- Logs: one JSON line per event in /logs/relay.jsonl; the first request body to
  /logs/first-request.json; with RELAY_SAVE_BODIES=1 every body to /logs/request-NNNNNN.json;
  the raw upstream answer to /logs/upstream-NNNNNN.sse|json. Every response row carries the
  quota-type headers (names + values; never an auth header), all response header names (names
  only), every usage/limit/quota-looking header with its value (auth/cookie/token/session-like
  names excluded), usage, the reasoning summary length and the stream rate-limit events.

Env:
  RELAY_CONFIG       JSON: the driver config built by driver_codex.relay_env() (required keys
                     have defaults below)
  RELAY_UPSTREAM     override upstream base (tests: http://mock:9000)
  RELAY_MARKER       a line from the repo CLAUDE.md; logged as claude_md_marker_seen
  RELAY_SAVE_BODIES  "1" saves every request body
  RELAY_PORT         default 8080
  RELAY_LOG_DIR / RELAY_CONTROL_DIR / RELAY_GLOBAL_CONTROL_DIR / RELAY_AUTH_FILE  path overrides
"""
import datetime
import email.utils
import hashlib
import http.client
import http.server
import json
import os
import ssl
import threading
import time
import urllib.parse
from pathlib import Path

LOG_DIR = Path(os.environ.get('RELAY_LOG_DIR', '/logs'))
CONTROL = Path(os.environ.get('RELAY_CONTROL_DIR', '/control'))
GLOBAL_CONTROL = Path(os.environ.get('RELAY_GLOBAL_CONTROL_DIR', '/global-control'))
AUTH_FILE = Path(os.environ.get('RELAY_AUTH_FILE', '/auth/auth.json'))
MARKER = os.environ.get('RELAY_MARKER', '')
SAVE_BODIES = os.environ.get('RELAY_SAVE_BODIES') == '1'
MAX_BODY = 32 * 1024 * 1024
MAX_LINE = 8 * 1024 * 1024
UPSTREAM_TIMEOUT = 900

DEFAULT_CFG = {
    'allowedPaths': ['/v1/responses'],
    'upstreamBase': 'https://chatgpt.com',
    'upstreamPathMap': {'/v1/responses': '/backend-api/codex/responses'},
    'sessionHeaders': ['session-id', 'thread-id'],
    'forwardHeaders': ['content-type', 'accept', 'originator', 'user-agent', 'session-id', 'thread-id',
                       'x-client-request-id', 'x-codex-beta-features', 'x-codex-turn-metadata',
                       'x-codex-window-id', 'x-openai-internal-codex-responses-lite', 'openai-beta',
                       'version'],
    'checks': [{'type': 'session_allowlist'},
               {'type': 'body_equals', 'name': 'model', 'path': 'model', 'value': '', 'onMissing': 'reject'}],
    'responseModels': [],
    'quota': {'statusCodes': [429],
              'bodyErrorCodes': ['usage_limit_reached', 'usage_not_included', 'rate_limit_exceeded',
                                 'insufficient_quota', 'quota_exceeded'],
              'headerNames': ['retry-after'], 'headerPrefixes': ['x-codex-', 'x-ratelimit-'],
              'retryAfterHeader': 'retry-after',
              'resetSuffixes': ['-reset-at', '-reset-after-seconds', '-reset'],
              'bodyResetFields': ['resets_at', 'resets_in_seconds'],
              'defaultPauseSeconds': 1800, 'localReplyStatus': 429,
              'localReplyBody': {'error': {'type': 'usage_limit_reached', 'code': 'rate_limit_exceeded',
                                           'message': 'relay: quota pause active'}}},
    'infraPause': {'statusCodes': [401, 403],
                   'message': 'Upstream answered %(status)s: the Codex login on the host has probably '
                              'expired (or the account lost access to the model). The chain-run is '
                              'paused as an infrastructure event; subject time is not counted. Owner: '
                              'run `codex` once in a terminal on the host to refresh the login, check '
                              'that gpt-6-luna is still listed, then remove %(file)s to resume.'},
}
STRIPPED_AUTH = ['authorization', 'proxy-authorization', 'cookie', 'chatgpt-account-id', 'openai-api-key',
                 'x-api-key', 'openai-organization', 'openai-project']
LOCAL_TOOL_TYPES = {'function', 'custom', 'namespace'}


def load_cfg():
    cfg = json.loads(json.dumps(DEFAULT_CFG))
    user = json.loads(os.environ.get('RELAY_CONFIG') or '{}')
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    if os.environ.get('RELAY_UPSTREAM'):
        cfg['upstreamBase'] = os.environ['RELAY_UPSTREAM']
    return cfg


CFG = load_cfg()
UPSTREAM = urllib.parse.urlsplit(CFG['upstreamBase'])
MODEL = next((c.get('value') for c in CFG['checks'] if c.get('type') == 'body_equals' and c.get('path') == 'model'), '')
RESPONSE_MODELS = CFG.get('responseModels') or ([MODEL] if MODEL else [])
SESSION_HEADERS = [h.lower() for h in CFG['sessionHeaders']]
FORWARD = [h.lower() for h in CFG['forwardHeaders'] if h.lower() not in STRIPPED_AUTH]
Q = CFG['quota']
INFRA = CFG['infraPause']

LOCK = threading.Lock()
SEQ = 0


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def log(row):
    row = {'ts': now(), **row}
    with LOCK:
        with (LOG_DIR / 'relay.jsonl').open('a') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')


def next_seq():
    global SEQ
    with LOCK:
        SEQ += 1
        return SEQ


def atomic_write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name('.%s.%d.%d' % (path.name, os.getpid(), threading.get_ident()))
    tmp.write_text(json.dumps(obj) + '\n')
    tmp.replace(path)


def stopped():
    return (CONTROL / 'STOP').exists() or (GLOBAL_CONTROL / 'STOP').exists()


def write_stop(reason):
    try:
        atomic_write(CONTROL / 'STOP', {**reason, 'ts': now(), 'by': 'relay_codex'})
    except OSError as e:
        log({'event': 'stop_write_failed', 'error': str(e)})


def infra_paused():
    for f in (CONTROL / 'INFRA_PAUSE', GLOBAL_CONTROL / 'INFRA_PAUSE'):
        if f.exists():
            try:
                return json.loads(f.read_text())
            except (OSError, ValueError):
                return {'unreadable': str(f)}
    return None


def _parse_time(v, now_epoch, relative_ok=True):
    v = ('%s' % v).strip() if v is not None else ''
    if not v:
        return None
    try:
        x = float(v)
        if x > 1e12:  # epoch milliseconds
            return x / 1000.0
        if x > 1e9:
            return x
        return now_epoch + x if relative_ok else None
    except ValueError:
        pass
    try:
        return datetime.datetime.fromisoformat(v.replace('Z', '+00:00')).timestamp()
    except ValueError:
        pass
    try:
        return email.utils.parsedate_to_datetime(v).timestamp()
    except Exception:
        return None


XCODEX = 'x-codex-'
XCODEX_KEEP = ('used', 'limit', 'window', 'reset', 'credits', 'plan')
SSE_START = (b'event:', b'data:')
HEAD_SNIFF_LINES = 8


def quota_headers(headers):
    names = [x.lower() for x in Q['headerNames']]
    prefixes = [x.lower() for x in Q['headerPrefixes']]
    out = {}
    for h, v in headers:
        lh = h.lower()
        if lh in STRIPPED_AUTH or 'token' in lh or 'cookie' in lh:
            continue
        if lh.startswith(XCODEX) and not any(w in lh for w in XCODEX_KEEP):
            continue  # e.g. x-codex-turn-state: opaque server state, not a quota signal
        if lh in names or any(lh.startswith(p) for p in prefixes):
            out[lh] = v
    return out


USAGE_LIKE = ('rate', 'limit', 'quota', 'usage', 'credit', 'reset', 'plan', 'retry', 'remaining', 'window', 'percent')
NEVER_LOG = ('authorization', 'cookie', 'set-cookie', 'token', 'secret', 'session', 'key', 'auth')


def usage_like_headers(headers):
    """Names and values of every response header that looks usage / quota / rate-limit related
    (used to learn the real names at the ping). Anything auth-, cookie-, token- or session-like is
    never logged, whatever its name."""
    out = {}
    for h, v in headers:
        lh = h.lower()
        if any(x in lh for x in NEVER_LOG):
            continue
        if lh.startswith(XCODEX) and not any(w in lh for w in XCODEX_KEEP):
            continue
        if any(x in lh for x in USAGE_LIKE):
            out[lh] = v
    return out


def error_code(err):
    if not isinstance(err, dict):
        return None
    for k in ('type', 'code'):
        if err.get(k) in Q['bodyErrorCodes']:
            return err.get(k)
    return None


def quota_error_in_json(data):
    try:
        obj = json.loads(data)
    except (ValueError, TypeError):
        return None, None
    if not isinstance(obj, dict):
        return None, None
    err = obj.get('error') if isinstance(obj.get('error'), dict) else obj
    return error_code(err), err


def quota_pause_record(hdrs, seq, err=None, local=False):
    t = time.time()
    ra = _parse_time(hdrs.get(Q['retryAfterHeader'].lower()), t)
    body_reset = None
    for fld in Q['bodyResetFields']:
        if isinstance(err, dict) and err.get(fld) is not None:
            body_reset = _parse_time(err.get(fld), t)
            if body_reset:
                break
    resets = []
    for k, v in hdrs.items():
        for suf in Q['resetSuffixes']:
            if k.endswith(suf):
                x = _parse_time(v, t)
                if x:
                    resets.append(x)
    if ra:
        until, source = ra, Q['retryAfterHeader']
    elif body_reset:
        until, source = body_reset, 'error body reset field'
    elif resets:
        until, source = max(resets), 'reset header'
    else:
        until, source = t + Q['defaultPauseSeconds'], 'default %d s' % Q['defaultPauseSeconds']
    safe_err = {k: err.get(k) for k in ('type', 'code', 'message', 'plan_type', 'resets_at', 'resets_in_seconds')
                if k in err} if isinstance(err, dict) else None
    return {'detectedAt': now(), 'resumeAtEpoch': round(until, 3),
            'resumeAt': datetime.datetime.fromtimestamp(until, datetime.timezone.utc).isoformat(),
            'source': source, 'headers': hdrs, 'error': safe_err, 'seq': seq, 'local': local,
            'by': 'relay_codex'}


def active_quota_pause():
    best = None
    for f in (CONTROL / 'QUOTA_PAUSE', GLOBAL_CONTROL / 'QUOTA_PAUSE'):
        try:
            rec = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if rec.get('resumeAtEpoch', 0) > time.time() and (not best or rec['resumeAtEpoch'] > best['resumeAtEpoch']):
            best = rec
    return best


def write_quota_pause(rec):
    try:
        atomic_write(CONTROL / 'QUOTA_PAUSE', rec)
    except OSError as e:
        log({'event': 'quota_pause_write_failed', 'error': str(e)})


def write_infra_pause(status, seq, detail):
    f = CONTROL / 'INFRA_PAUSE'
    rec = {'kind': 'upstream_auth', 'status': status, 'seq': seq, 'detectedAt': now(), 'by': 'relay_codex',
           'detail': detail,
           'message': INFRA['message'] % {'status': status, 'file': 'the run-level control/INFRA_PAUSE'}}
    try:
        st = AUTH_FILE.stat()  # metadata only, never the content
        rec['authFileMtime'] = st.st_mtime
    except OSError:
        rec['authFileMtime'] = None
    try:
        if not f.exists():
            atomic_write(f, rec)
    except OSError as e:
        log({'event': 'infra_pause_write_failed', 'error': str(e)})
    return rec


SESSION_LOCK = threading.Lock()


def session_gate(session):
    """(ok, allowed, mode). bind_first binds the first guarded request's session id."""
    try:
        allow = json.loads((CONTROL / 'SESSION_ALLOW').read_text())
    except (OSError, ValueError):
        return False, None, 'missing'
    if allow.get('sessionId'):
        return session == allow['sessionId'], allow['sessionId'], 'fixed'
    if allow.get('mode') == 'bind_first':
        with SESSION_LOCK:
            try:
                bound = json.loads((CONTROL / 'SESSION_BOUND').read_text()).get('sessionId')
            except (OSError, ValueError):
                bound = None
            if bound:
                return session == bound, bound, 'bound'
            if not session:
                return False, None, 'bind_first_no_header'
            atomic_write(CONTROL / 'SESSION_BOUND', {'sessionId': session, 'boundAt': now()})
            log({'event': 'session_bound', 'session': session})
            return True, session, 'bound_now'
    return False, None, 'invalid'


def body_field(body, dotted):
    cur = body
    for part in dotted.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return False, None
        cur = cur[part]
    return True, cur


def declared_tools(body):
    """All tool declarations, flattened through namespaces: [(path, type)]."""
    out = []

    def walk(ts, pre):
        if not isinstance(ts, list):
            out.append((pre + '?', 'malformed'))
            return
        for t in ts:
            if not isinstance(t, dict):
                out.append((pre + '?', 'malformed'))
                continue
            name = t.get('name') or t.get('type') or '?'
            out.append((pre + name, t.get('type')))
            if t.get('type') == 'namespace':
                walk(t.get('tools') or [], pre + name + '.')
    if 'tools' in body:
        walk(body.get('tools') or [], '')
    for item in body.get('input') or []:
        if isinstance(item, dict) and 'tools' in item:
            walk(item.get('tools') or [], '')
    return out


def auth_headers():
    tokens = json.loads(AUTH_FILE.read_text())['tokens']
    access, account = tokens.get('access_token'), tokens.get('account_id')
    if not isinstance(access, str) or not access:
        raise ValueError('access token missing')
    h = {'Authorization': 'Bearer ' + access}
    if isinstance(account, str) and account:
        h['ChatGPT-Account-Id'] = account
    return h


class Stream:
    """Reads SSE events: model, usage, reasoning summary, errors, rate-limit events."""

    def __init__(self):
        self.model = None
        self.usage = None
        self.summary_chars = 0
        self.summary_parts = 0
        self.reasoning_items = 0
        self.errors = []
        self.rate_limit_events = []
        self.completed = False
        self.events = 0
        self.types = {}

    def event(self, ev):
        self.events += 1
        kind = ev.get('type') or ''
        self.types[kind] = self.types.get(kind, 0) + 1
        resp = ev.get('response') if isinstance(ev.get('response'), dict) else {}
        if resp.get('model'):
            self.model = resp['model']
        if resp.get('usage'):
            self.usage = resp['usage']
        if kind == 'response.reasoning_summary_text.delta':
            self.summary_chars += len(ev.get('delta') or '')
        elif kind == 'response.reasoning_summary_part.added':
            self.summary_parts += 1
        elif kind == 'response.output_item.done' and (ev.get('item') or {}).get('type') == 'reasoning':
            self.reasoning_items += 1
        elif kind == 'response.completed':
            self.completed = True
        if 'rate_limit' in kind or 'ratelimit' in kind:
            self.rate_limit_events.append({k: v for k, v in ev.items() if k != 'type' and 'token' not in k.lower()})
        err = resp.get('error') if isinstance(resp.get('error'), dict) else None
        if kind == 'error':
            err = ev.get('error') if isinstance(ev.get('error'), dict) else {k: ev.get(k) for k in ('code', 'message', 'type')}
        if err or kind == 'response.failed':
            self.errors.append(err or {'type': kind})

    def row(self):
        u = self.usage or {}
        cached = ((u.get('input_tokens_details') or {}).get('cached_tokens')) or 0
        inp = u.get('input_tokens')
        return {'response_model': self.model,
                'usage': {'input': (inp - cached) if isinstance(inp, int) else None,
                          'output': u.get('output_tokens'), 'cache_creation': 0 if self.usage else None,
                          'cache_read': cached if self.usage else None,
                          'reasoning': (u.get('output_tokens_details') or {}).get('reasoning_tokens'),
                          'total': u.get('total_tokens')},
                'usage_raw': self.usage,
                'reasoning_summary_chars': self.summary_chars, 'reasoning_summary_parts': self.summary_parts,
                'reasoning_items': self.reasoning_items, 'completed': self.completed,
                'upstream_errors': self.errors, 'stream_rate_limit_events': self.rate_limit_events,
                'sse_events': self.events, 'sse_types': self.types}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'chain7-relay-codex'

    def log_message(self, *args):
        pass

    def reply(self, status, obj, seq=None, reason='', extra=None, event='rejected'):
        b = json.dumps(obj).encode()
        self.send_response(status)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(b)
        self.close_connection = True
        log({'event': event, 'seq': seq, 'status': status, 'reason': reason,
             'method': self.command, 'path': self.path})

    def not_found(self):
        n = int(self.headers.get('Content-Length') or 0)
        if 0 < n <= MAX_BODY:
            self.rfile.read(n)
        self.reply(404, {'error': {'type': 'not_found', 'message': 'relay: path not allowed'}},
                   reason='path not allowed')

    do_GET = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = not_found

    def do_CONNECT(self):
        self.not_found()

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path)
        if path.path not in CFG['allowedPaths']:
            return self.not_found()
        seq = next_seq()
        n = int(self.headers.get('Content-Length') or 0)
        if not 0 < n <= MAX_BODY:
            return self.reply(413, {'error': {'type': 'request_too_large', 'message': 'relay: body size'}},
                              seq, 'body size')
        raw = self.rfile.read(n)
        enc = (self.headers.get('content-encoding') or 'identity').strip().lower()
        if enc not in ('', 'identity'):
            return self.reply(415, {'error': {'type': 'unsupported_encoding',
                                              'message': 'relay: compressed request bodies are not allowed'}},
                              seq, 'content-encoding %s' % enc)
        try:
            body = json.loads(raw)
        except ValueError:
            return self.reply(400, {'error': {'type': 'invalid_request_error', 'message': 'relay: invalid json'}},
                              seq, 'invalid json')
        if not isinstance(body, dict):
            return self.reply(400, {'error': {'type': 'invalid_request_error', 'message': 'relay: body not an object'}},
                              seq, 'body not an object')
        sessions = {h: self.headers.get(h) for h in SESSION_HEADERS}
        session = sessions.get(SESSION_HEADERS[0]) if SESSION_HEADERS else None
        tools = declared_tools(body)
        reasoning = body.get('reasoning') if isinstance(body.get('reasoning'), dict) else body.get('reasoning')
        req = {'event': 'request', 'seq': seq, 'path': path.path, 'model': body.get('model'),
               'reasoning': reasoning, 'stream': body.get('stream'), 'store': body.get('store'),
               'session_headers': sessions, 'bytes': n, 'body_sha256': hashlib.sha256(raw).hexdigest(),
               'input_items': len(body.get('input') or []) if isinstance(body.get('input'), list) else None,
               'tool_names': [p for p, _ in tools],
               'tool_types': sorted({t for _, t in tools if t}),
               'claude_md_marker_seen': bool(MARKER) and MARKER.encode() in raw,
               'marker_configured': bool(MARKER),
               'client_auth_headers_present': sorted(h for h in STRIPPED_AUTH if self.headers.get(h)),
               'user_agent': self.headers.get('user-agent'), 'originator': self.headers.get('originator'),
               'header_names': sorted(k.lower() for k in self.headers.keys())}
        log(req)
        if SAVE_BODIES:
            (LOG_DIR / f'request-{seq:06}.json').write_bytes(raw)
        if not (LOG_DIR / 'first-request.json').exists():
            (LOG_DIR / 'first-request.json').write_bytes(raw)

        for c in CFG['checks']:
            if c.get('type') != 'session_allowlist':
                continue
            # v3-14: a session header sent more than once is refused, before the gate is asked (so a bind_first
            # gate never binds from such a request). headers.get() reads the first value while forward() keeps
            # the last one, so "session-id: <own>, session-id: <other>" passed the formal gate and reached
            # upstream with the other id (runs-dry/gate-test-02 part D).
            repeated = sorted(h for h in SESSION_HEADERS if len(self.headers.get_all(h) or []) > 1)
            # v3-15: the session headers present must carry one value before the gate is asked; a bind_first gate
            # used to bind the first header's value and only then refuse the mismatch (formal behaviour).
            mismatched = len({v for v in sessions.values() if v is not None}) > 1
            if repeated:
                ok, allowed, mode, others_ok = False, None, 'repeated_header', False
            elif mismatched:
                ok, allowed, mode, others_ok = False, None, 'mismatched_headers', False
            else:
                ok, allowed, mode = session_gate(session)
                others_ok = all(v is None or v == allowed for h, v in sessions.items() if h != SESSION_HEADERS[0])
            if not ok or not others_ok or repeated:
                log({'event': 'session_rejected', 'seq': seq, 'path': path.path, 'session_headers': sessions,
                     'allowed': allowed, 'gate_mode': mode, 'user_agent': self.headers.get('user-agent'),
                     **({'repeatedHeaders': repeated} if repeated else {})})
                return self.reply(404, {'error': {'type': 'not_found', 'message': 'relay: session not allowed'}},
                                  seq, 'session not allowed (%s)' % mode)
        if stopped():
            return self.reply(503, {'error': {'type': 'server_error', 'message': 'relay: STOP present'}},
                              seq, 'STOP present')
        ip = infra_paused()
        if ip:
            return self.reply(503, {'error': {'type': 'relay_infra_pause',
                                              'message': 'relay: infrastructure pause (login) active'}},
                              seq, 'infra pause active', event='infra_pause_local')
        qp = active_quota_pause()
        if qp:
            left = max(1, int(qp['resumeAtEpoch'] - time.time() + 0.999))
            if not (CONTROL / 'QUOTA_PAUSE').exists():
                write_quota_pause({**qp, 'local': True, 'copiedFrom': 'global', 'seq': seq})
            return self.reply(Q['localReplyStatus'], Q['localReplyBody'], seq,
                              'quota pause active until ' + qp['resumeAt'],
                              extra={Q['retryAfterHeader']: str(left)}, event='quota_pause_local')
        for c in CFG['checks']:
            t = c.get('type')
            if c.get('paths') and path.path not in c['paths']:
                continue
            if t in ('body_equals', 'body_in'):
                present, got = body_field(body, c['path'])
                if not present and c.get('onMissing') == 'allow':
                    continue
                good = present and (got == c.get('value') and bool(c.get('value')) if t == 'body_equals'
                                    else got in (c.get('values') or []))
                if not good:
                    name = c.get('name') or c['path']
                    want = c.get('value') if t == 'body_equals' else c.get('values')
                    write_stop({'reason': '%s guard' % name, 'expected': want, 'got': got, 'present': present, 'seq': seq})
                    return self.reply(403, {'error': {'type': 'permission_error',
                                                      'message': 'relay: %s not allowed' % name}},
                                      seq, '%s guard: %r not %r' % (name, got, want), event='guard_rejected')
            elif t == 'local_tools_only':
                hosted = [(p, ty) for p, ty in tools if ty not in LOCAL_TOOL_TYPES]
                if hosted:
                    write_stop({'reason': 'hosted tool guard', 'hosted': hosted, 'seq': seq})
                    return self.reply(403, {'error': {'type': 'permission_error',
                                                      'message': 'relay: hosted tools not allowed'}},
                                      seq, 'hosted tools %r' % hosted, event='guard_rejected')
        try:
            auth = auth_headers()
        except Exception as e:  # never log the value
            write_stop({'reason': 'login file unreadable', 'class': type(e).__name__, 'seq': seq})
            return self.reply(503, {'error': {'type': 'server_error', 'message': 'relay: login file'}},
                              seq, 'login file unreadable: ' + type(e).__name__)
        self.forward(seq, path, raw, auth, body.get('stream') is True)

    def forward(self, seq, path, raw, auth, req_stream=False):
        headers = {}
        for k, v in self.headers.items():
            if k.lower() in FORWARD:
                headers[k] = v
        headers.update(auth)
        headers['Host'] = UPSTREAM.netloc
        headers['Content-Length'] = str(len(raw))
        target = CFG['upstreamPathMap'].get(path.path, path.path) + ('?' + path.query if path.query else '')
        started = time.monotonic()
        state = Stream()
        conn = None
        delivered = 0
        status = None
        spool = None
        resp = None
        try:
            if UPSTREAM.scheme == 'https':
                conn = http.client.HTTPSConnection(UPSTREAM.netloc, timeout=UPSTREAM_TIMEOUT,
                                                   context=ssl.create_default_context())
            else:
                conn = http.client.HTTPConnection(UPSTREAM.netloc, timeout=UPSTREAM_TIMEOUT)
            conn.request('POST', target, raw, headers)
            resp = conn.getresponse()
            status = resp.status
            ctype = resp.getheader('Content-Type', '')
            # Stream detection (ping 2026-10-25: the real upstream sends its SSE body with no
            # Content-Type). Stream = Content-Type text/event-stream, or a 200 answer to a
            # stream=true request, or a body whose first non-blank line starts with event:/data:.
            head = b''
            sniffed = False
            if 'text/event-stream' not in ctype:
                for _ in range(HEAD_SNIFF_LINES):
                    line = resp.readline(MAX_LINE + 1)
                    head += line
                    if not line or line.strip():
                        break
                sniffed = head.lstrip().startswith(SSE_START)
            sse = 'text/event-stream' in ctype or sniffed or (status == 200 and req_stream)
            sse_how = ('content-type' if 'text/event-stream' in ctype else 'body' if sniffed
                       else 'request stream=true' if sse else None)
            spool = LOG_DIR / (f'upstream-{seq:06}.sse' if sse else f'upstream-{seq:06}.json')
            hdrs = quota_headers(resp.getheaders())
            paused_q = False
            if status in Q['statusCodes'] and not sse:
                data = head + resp.read(MAX_BODY + 1)
                code, err = quota_error_in_json(data)
                rec = quota_pause_record(hdrs, seq, err)
                log({'event': 'rate_limited', 'seq': seq, 'status': status, 'headers': hdrs, 'matchedBy': 'status',
                     'errorCode': code, 'resumeAt': rec['resumeAt'], 'resumeSource': rec['source']})
                write_quota_pause(rec)
                paused_q = True
                prefetched = data
            else:
                prefetched = None
            if status in INFRA['statusCodes']:
                data = prefetched if prefetched is not None else head + resp.read(MAX_BODY + 1)
                prefetched = data
                detail = data[:600].decode('utf-8', 'replace')
                rec = write_infra_pause(status, seq, detail)
                log({'event': 'auth_paused', 'seq': seq, 'status': status, 'detail': detail,
                     'message': rec['message']})
            self.send_response(status)
            for h in ['Content-Type', 'x-request-id', 'openai-processing-ms', 'retry-after']:
                if resp.getheader(h):
                    self.send_header(h, resp.getheader(h))
            if sse and not ctype:
                self.send_header('Content-Type', 'text/event-stream')
            for h, v in hdrs.items():
                if h != 'retry-after':
                    self.send_header(h, v)
            self.send_header('Connection', 'close')
            self.end_headers()
            with spool.open('wb') as f:
                if sse and prefetched is None:
                    pending = head.splitlines(keepends=True)
                    while True:
                        line = pending.pop(0) if pending else resp.readline(MAX_LINE + 1)
                        if not line:
                            break
                        if len(line) > MAX_LINE:
                            raise RuntimeError('SSE line over 8 MiB')
                        f.write(line)
                        if line.startswith(b'data:'):
                            try:
                                ev = json.loads(line[5:].strip())
                                if isinstance(ev, dict):
                                    state.event(ev)
                            except ValueError:
                                pass
                        self.wfile.write(line)
                        self.wfile.flush()
                        delivered += len(line)
                else:
                    data = prefetched if prefetched is not None else head + resp.read(MAX_BODY + 1)
                    f.write(data)
                    if not paused_q:
                        code, err = quota_error_in_json(data)
                        if code:
                            rec = quota_pause_record(hdrs, seq, err)
                            log({'event': 'rate_limited', 'seq': seq, 'status': status, 'headers': hdrs,
                                 'matchedBy': 'body', 'errorCode': code, 'resumeAt': rec['resumeAt'],
                                 'resumeSource': rec['source']})
                            write_quota_pause(rec)
                            paused_q = True
                    self.wfile.write(data)
                    self.wfile.flush()
                    delivered += len(data)
            if sse and not paused_q:
                for err in state.errors:
                    code = error_code(err)
                    if code:
                        rec = quota_pause_record(hdrs, seq, err)
                        log({'event': 'rate_limited', 'seq': seq, 'status': status, 'headers': hdrs,
                             'matchedBy': 'stream', 'errorCode': code, 'resumeAt': rec['resumeAt'],
                             'resumeSource': rec['source']})
                        write_quota_pause(rec)
                        break
            log({'event': 'response', 'seq': seq, 'path': path.path, 'status': status,
                 'seconds': round(time.monotonic() - started, 3), 'raw': spool.name, 'bytes': delivered,
                 'ratelimit_headers': hdrs, 'x_request_id': resp.getheader('x-request-id'),
                 'stream': sse, 'stream_detected_by': sse_how, 'upstream_content_type': ctype or None,
                 'response_header_names': sorted({h.lower() for h, _ in resp.getheaders()}),
                 'usage_like_headers': usage_like_headers(resp.getheaders()), **state.row()})
            if state.model and RESPONSE_MODELS and state.model not in RESPONSE_MODELS:
                write_stop({'reason': 'upstream response model differs', 'expected': RESPONSE_MODELS,
                            'got': state.model, 'seq': seq})
        except Exception as e:
            log({'event': 'transport_error', 'seq': seq, 'status': status, 'class': type(e).__name__,
                 'message': str(e), 'delivered_bytes': delivered, 'raw': spool.name if spool else None,
                 **state.row()})
            if status is None and delivered == 0:
                try:
                    self.reply(502, {'error': {'type': 'server_error', 'message': 'relay: upstream unreachable'}},
                               seq, 'upstream unreachable')
                except Exception:
                    pass
        finally:
            if conn:
                conn.close()
            self.close_connection = True


def main():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    port = int(os.environ.get('RELAY_PORT', '8080'))
    log({'event': 'relay_start', 'driver': 'codex', 'model': MODEL, 'responseModels': RESPONSE_MODELS,
         'checks': CFG['checks'], 'quota_config': Q, 'infra_pause': INFRA['statusCodes'],
         'allowedPaths': CFG['allowedPaths'], 'upstream': urllib.parse.urlunsplit(UPSTREAM),
         'upstreamPathMap': CFG['upstreamPathMap'], 'sessionHeaders': SESSION_HEADERS,
         'marker_configured': bool(MARKER), 'save_bodies': SAVE_BODIES, 'auth_file_present': AUTH_FILE.exists()})
    http.server.ThreadingHTTPServer(('0.0.0.0', port), Handler).serve_forever()


if __name__ == '__main__':
    main()
