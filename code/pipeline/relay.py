"""chain7 relay (E2): Anthropic Messages API proxy. Python stdlib only.

Runs in its own container. It is the only thing the subject container can reach.
- Forwards only POST /v1/messages and POST /v1/messages/count_tokens (query string kept).
  Everything else: 404, logged.
- Drops every client auth header. Injects the credential from /auth/credential
  (JSON {"kind": "api_key"|"oauth_token", "value": "..."}), read per request, never logged.
- Model guard: body.model must equal env RELAY_MODEL. Otherwise 403 locally, no
  forwarding, and /control/STOP is written.
- If /control/STOP or /global-control/STOP exists: 503, no forwarding.
- Streams the upstream answer through to the client and tees the raw bytes to
  /logs/upstream-NNNNNN.sse (or .json).
- One JSON line per event in /logs/relay.jsonl.
- Session gate (review 3.5, 2026-10-25 night): with RELAY_REQUIRE_SESSION=1 only requests
  whose x-claude-code-session-id equals /control/SESSION_ALLOW {"sessionId": ...} (written by
  the workflow before the call) are forwarded; every other request (no header, other id,
  file missing) gets 404 and a `session_rejected` log row. Stops a second `claude -p` or a
  curl from the subject's Bash from using the injected credential.
- Every response row carries `ratelimit_headers`: retry-after and anthropic-ratelimit-*
  (names and values) as returned by the upstream; the workflow reads the latest ones before
  each new round (budget gate).
- Quota pause (2026-10-25 night): an upstream 429 is logged with the names and values of
  retry-after and every anthropic-ratelimit-* response header (no auth header is ever
  logged) and /control/QUOTA_PAUSE is written with a resume time: retry-after if present,
  else the latest *-reset header among those, else now + 30 minutes. While
  /control/QUOTA_PAUSE or /global-control/QUOTA_PAUSE names a resume time in the future,
  requests are answered 429 locally (not forwarded). The workflow watches the file.

Env:
  RELAY_MODEL        required. The only model id allowed.
  RELAY_UPSTREAM     default https://api.anthropic.com (tests point it at the mock).
  RELAY_MARKER       a line from the repo CLAUDE.md. Logged as claude_md_marker_seen.
  RELAY_SAVE_BODIES  "1" saves every request body to /logs/request-NNNNNN.json.
  RELAY_PORT         default 8080.
  RELAY_QUOTA_LOCAL  "0" disables the local 429 during a quota pause (measurement only).
  RELAY_LOG_DIR / RELAY_CONTROL_DIR / RELAY_AUTH_FILE  path overrides for local tests.
"""
import datetime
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
AUTH_FILE = Path(os.environ.get('RELAY_AUTH_FILE', '/auth/credential'))
MODEL = os.environ.get('RELAY_MODEL', '')
UPSTREAM = urllib.parse.urlsplit(os.environ.get('RELAY_UPSTREAM', 'https://api.anthropic.com'))
MARKER = os.environ.get('RELAY_MARKER', '')
SAVE_BODIES = os.environ.get('RELAY_SAVE_BODIES') == '1'
ALLOWED_PATHS = {'/v1/messages', '/v1/messages/count_tokens'}
MAX_BODY = 32 * 1024 * 1024
MAX_LINE = 8 * 1024 * 1024
UPSTREAM_TIMEOUT = 900

# Headers copied from the client. Auth headers are never in this list.
FORWARD_HEADERS = ['content-type', 'accept', 'anthropic-version', 'anthropic-beta',
                   'user-agent', 'x-app', 'x-claude-code-session-id', 'x-client-request-id']
FORWARD_PREFIXES = ['x-stainless-']
STRIPPED_AUTH = ['authorization', 'x-api-key', 'proxy-authorization', 'cookie',
                 'anthropic-api-key']
OAUTH_BETA = 'oauth-2025-04-20'
QUOTA_DEFAULT_SECONDS = 1800
REQUIRE_SESSION = os.environ.get('RELAY_REQUIRE_SESSION') == '1'
# Quota matcher and header names come from the subject driver's config (protocol.json
# drivers.<driver>.quota, passed as RELAY_QUOTA_CONFIG). Default = the Anthropic entries.
QUOTA_CFG = {'statusCodes': [429], 'bodyErrorTypes': [], 'headerNames': ['retry-after'],
             'headerPrefixes': ['anthropic-ratelimit-'], 'retryAfterHeader': 'retry-after',
             'resetSuffix': '-reset', 'defaultPauseSeconds': QUOTA_DEFAULT_SECONDS,
             'localReplyBody': {'type': 'error', 'error': {'type': 'rate_limit_error',
                                                           'message': 'relay: quota pause active'}}}
QUOTA_CFG.update(json.loads(os.environ.get('RELAY_QUOTA_CONFIG') or '{}'))
# Guard checks, in order (protocol.json drivers.<driver>.relayChecks with values filled in,
# passed as RELAY_CHECKS). Types:
#   session_allowlist                 header SESSION_HEADER must equal control/SESSION_ALLOW -> else 404
#   body_equals {path, value, onMissing: allow|reject, paths: [...]}
#                                     dotted body field must equal value -> else 403 + STOP
# Without RELAY_CHECKS: the E2 behaviour (model == RELAY_MODEL; session gate if
# RELAY_REQUIRE_SESSION=1).
CHECKS = json.loads(os.environ.get('RELAY_CHECKS') or 'null')
if CHECKS is None:
    CHECKS = ([{'type': 'session_allowlist'}] if REQUIRE_SESSION else []) + \
        [{'type': 'body_equals', 'name': 'model', 'path': 'model', 'value': MODEL, 'onMissing': 'reject'}]
for _c in CHECKS:
    if _c.get('type') == 'body_equals' and _c.get('path') == 'model' and _c.get('value'):
        MODEL = _c['value']
# Header carrying the subject's session id (subject driver; Claude Code default).
SESSION_HEADER = os.environ.get('RELAY_SESSION_HEADER', 'x-claude-code-session-id').lower()
if SESSION_HEADER not in FORWARD_HEADERS:
    FORWARD_HEADERS.append(SESSION_HEADER)
# RELAY_QUOTA_LOCAL=0 forwards every request even during a pause (only for measuring how
# Claude Code itself retries on 429; the workflow never sets it).
QUOTA_LOCAL = os.environ.get('RELAY_QUOTA_LOCAL', '1') != '0'

LOCK = threading.Lock()
SEQ = 0
SESSIONS_SEEN = set()
LAST_TOOLS = {}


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


def stopped():
    return (CONTROL / 'STOP').exists() or (GLOBAL_CONTROL / 'STOP').exists()


def write_stop(reason):
    try:
        CONTROL.mkdir(parents=True, exist_ok=True)
        (CONTROL / 'STOP').write_text(json.dumps({**reason, 'ts': now(), 'by': 'relay'}) + '\n')
    except OSError as e:
        log({'event': 'stop_write_failed', 'error': str(e)})


def _parse_time(v, now_epoch):
    """retry-after / *-reset value -> epoch seconds, or None."""
    v = (v or '').strip()
    if not v:
        return None
    try:
        x = float(v)
        return x if x > 1e9 else now_epoch + x  # epoch seconds, else a delay in seconds
    except ValueError:
        pass
    try:
        return datetime.datetime.fromisoformat(v.replace('Z', '+00:00')).timestamp()
    except ValueError:
        pass
    try:
        import email.utils
        return email.utils.parsedate_to_datetime(v).timestamp()
    except Exception:
        return None


def quota_headers(headers):
    names = [x.lower() for x in QUOTA_CFG['headerNames']]
    prefixes = [x.lower() for x in QUOTA_CFG['headerPrefixes']]
    return {h.lower(): v for h, v in headers if h.lower() in names
            or any(h.lower().startswith(p) for p in prefixes)}


def is_quota_error(status, data=None):
    if status in QUOTA_CFG['statusCodes']:
        return True
    if QUOTA_CFG['bodyErrorTypes'] and data:
        try:
            obj = json.loads(data)
            return ((obj.get('error') or {}).get('type') or obj.get('type')) in QUOTA_CFG['bodyErrorTypes']
        except (ValueError, AttributeError):
            return False
    return False


def quota_pause_record(hdrs, seq, local=False):
    t = time.time()
    ra = _parse_time(hdrs.get(QUOTA_CFG['retryAfterHeader'].lower()), t)
    resets = [x for x in (_parse_time(v, t) for k, v in hdrs.items() if k.endswith(QUOTA_CFG['resetSuffix'])) if x]
    if ra:
        until, source = ra, QUOTA_CFG['retryAfterHeader']
    elif resets:
        until, source = max(resets), 'reset header'
    else:
        until, source = t + QUOTA_CFG['defaultPauseSeconds'], 'default %d s' % QUOTA_CFG['defaultPauseSeconds']
    return {'detectedAt': now(), 'resumeAtEpoch': round(until, 3),
            'resumeAt': datetime.datetime.fromtimestamp(until, datetime.timezone.utc).isoformat(),
            'source': source, 'headers': hdrs, 'seq': seq, 'local': local, 'by': 'relay'}


def active_pause():
    """The latest QUOTA_PAUSE (own control dir or global) whose resume time is in the future."""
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
        CONTROL.mkdir(parents=True, exist_ok=True)
        tmp = CONTROL / ('.QUOTA_PAUSE.%d' % os.getpid())
        tmp.write_text(json.dumps(rec) + '\n')
        tmp.replace(CONTROL / 'QUOTA_PAUSE')
    except OSError as e:
        log({'event': 'quota_pause_write_failed', 'error': str(e)})


def allowed_session():
    try:
        return json.loads((CONTROL / 'SESSION_ALLOW').read_text()).get('sessionId') or None
    except (OSError, ValueError):
        return None


def body_field(body, dotted):
    cur = body
    for part in dotted.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return False, None
        cur = cur[part]
    return True, cur


def credential_headers():
    cred = json.loads(AUTH_FILE.read_text())
    kind, value = cred.get('kind'), cred.get('value')
    if not isinstance(value, str) or not value:
        raise ValueError('credential value missing')
    if kind == 'api_key':
        return {'x-api-key': value}
    if kind == 'oauth_token':
        return {'authorization': 'Bearer ' + value}
    raise ValueError('credential kind must be api_key or oauth_token')


def tool_names(body):
    out = []
    for t in body.get('tools') or []:
        if isinstance(t, dict):
            out.append(t.get('name') or t.get('type') or '?')
    return out


class Usage:
    """Collects model and usage from message_start / message_delta SSE events."""

    def __init__(self):
        self.model = None
        self.usage = {}
        self.stop_reason = None
        self.errors = []
        self.message_id = None
        self.events = 0

    def take_usage(self, u):
        if not isinstance(u, dict):
            return
        for k in ['input_tokens', 'output_tokens', 'cache_creation_input_tokens',
                  'cache_read_input_tokens']:
            if u.get(k) is not None:
                self.usage[k] = u[k]

    def event(self, ev):
        self.events += 1
        kind = ev.get('type')
        if kind == 'message_start':
            m = ev.get('message') or {}
            self.model = m.get('model') or self.model
            self.message_id = m.get('id') or self.message_id
            self.take_usage(m.get('usage'))
        elif kind == 'message_delta':
            self.take_usage(ev.get('usage'))
            self.stop_reason = (ev.get('delta') or {}).get('stop_reason') or self.stop_reason
        elif kind == 'error':
            self.errors.append(ev.get('error') or ev)

    def whole(self, obj):
        if not isinstance(obj, dict):
            return
        if obj.get('type') == 'error':
            self.errors.append(obj.get('error') or obj)
        self.model = obj.get('model') or self.model
        self.message_id = obj.get('id') or self.message_id
        self.stop_reason = obj.get('stop_reason') or self.stop_reason
        self.take_usage(obj.get('usage'))
        if 'input_tokens' in obj and 'usage' not in obj:  # count_tokens answer
            self.take_usage({'input_tokens': obj['input_tokens']})

    def row(self):
        u = self.usage
        return {'response_model': self.model, 'message_id': self.message_id,
                'stop_reason': self.stop_reason,
                'usage': {'input': u.get('input_tokens'), 'output': u.get('output_tokens'),
                          'cache_creation': u.get('cache_creation_input_tokens'),
                          'cache_read': u.get('cache_read_input_tokens')},
                'upstream_errors': self.errors, 'sse_events': self.events}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'chain7-relay'

    def log_message(self, *args):
        pass

    def reply(self, status, obj, seq=None, reason='', extra=None):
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
        log({'event': 'rejected', 'seq': seq, 'status': status, 'reason': reason,
             'method': self.command, 'path': self.path})

    def not_found(self):
        n = int(self.headers.get('Content-Length') or 0)
        if 0 < n <= MAX_BODY:
            self.rfile.read(n)
        self.reply(404, {'type': 'error', 'error': {'type': 'not_found_error',
                                                    'message': 'relay: path not allowed'}},
                   reason='path not allowed')

    do_GET = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = not_found

    def do_CONNECT(self):
        self.not_found()

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path)
        if path.path not in ALLOWED_PATHS:
            return self.not_found()
        seq = next_seq()
        n = int(self.headers.get('Content-Length') or 0)
        if not 0 < n <= MAX_BODY:
            return self.reply(413, {'type': 'error', 'error': {'type': 'request_too_large',
                                                               'message': 'relay: body size'}},
                              seq, 'body size')
        raw = self.rfile.read(n)
        try:
            body = json.loads(raw)
        except ValueError:
            return self.reply(400, {'type': 'error', 'error': {'type': 'invalid_request_error',
                                                               'message': 'relay: invalid json'}},
                              seq, 'invalid json')
        session = self.headers.get(SESSION_HEADER)
        tools = tool_names(body)
        tools_hash = hashlib.sha256(json.dumps(tools).encode()).hexdigest()[:16]
        req = {'event': 'request', 'seq': seq, 'path': path.path, 'query': path.query,
               'model': body.get('model'), 'stream': bool(body.get('stream')),
               'session_header': session, 'bytes': n,
               'body_sha256': hashlib.sha256(raw).hexdigest(),
               'messages': len(body.get('messages') or []),
               'tool_count': len(tools), 'tools_sha16': tools_hash,
               'claude_md_marker_seen': bool(MARKER) and MARKER.encode() in raw,
               'marker_configured': bool(MARKER),
               'client_auth_headers_present': sorted(h for h in STRIPPED_AUTH if self.headers.get(h)),
               'thinking': body.get('thinking'),
               'output_config': body.get('output_config')}
        with LOCK:
            first_in_session = session not in SESSIONS_SEEN
            SESSIONS_SEEN.add(session)
            changed = LAST_TOOLS.get(session) != tools_hash
            LAST_TOOLS[session] = tools_hash
        req['first_in_session'] = first_in_session
        if first_in_session or changed:
            req['tool_names'] = tools
        log(req)
        if SAVE_BODIES:
            (LOG_DIR / f'request-{seq:06}.json').write_bytes(raw)
        if not (LOG_DIR / 'first-request.json').exists() and path.path == '/v1/messages':
            (LOG_DIR / 'first-request.json').write_bytes(raw)

        for c in CHECKS:
            if c.get('type') != 'session_allowlist':
                continue
            allow = allowed_session()
            if not allow or session != allow:
                log({'event': 'session_rejected', 'seq': seq, 'path': path.path, 'session_header': session,
                     'allowed_configured': bool(allow), 'user_agent': self.headers.get('user-agent')})
                return self.reply(404, {'type': 'error', 'error': {'type': 'not_found_error',
                                                                   'message': 'relay: session not allowed'}},
                                  seq, 'session not allowed')
        if stopped():
            return self.reply(503, {'type': 'error', 'error': {'type': 'overloaded_error',
                                                               'message': 'relay: STOP present'}},
                              seq, 'STOP present')
        pause = active_pause() if QUOTA_LOCAL else None
        if pause:
            left = max(1, int(pause['resumeAtEpoch'] - time.time() + 0.999))
            if not (CONTROL / 'QUOTA_PAUSE').exists():
                write_quota_pause({**pause, 'local': True, 'copiedFrom': 'global', 'seq': seq})
            return self.reply(QUOTA_CFG['statusCodes'][0], QUOTA_CFG['localReplyBody'],
                              seq, 'quota pause active until ' + pause['resumeAt'],
                              extra={QUOTA_CFG['retryAfterHeader']: str(left)})
        for c in CHECKS:
            if c.get('type') != 'body_equals' or (c.get('paths') and path.path not in c['paths']):
                continue
            present, got = body_field(body, c['path'])
            if not present and c.get('onMissing') == 'allow':
                continue
            if not c.get('value') or not present or got != c['value']:
                name = c.get('name') or c['path']
                write_stop({'reason': '%s guard' % name, 'expected': c.get('value'), 'got': got,
                            'present': present, 'seq': seq})
                return self.reply(403, {'type': 'error', 'error': {'type': 'permission_error',
                                                                   'message': 'relay: %s not allowed' % name}},
                                  seq, '%s guard: %r != %r' % (name, got, c.get('value')))
        try:
            auth = credential_headers()
        except Exception as e:  # never log the value
            write_stop({'reason': 'credential unreadable', 'class': type(e).__name__, 'seq': seq})
            return self.reply(503, {'type': 'error', 'error': {'type': 'api_error',
                                                               'message': 'relay: credential'}},
                              seq, 'credential unreadable: ' + type(e).__name__)
        self.forward(seq, path, raw, auth)

    def forward(self, seq, path, raw, auth):
        headers = {}
        for k, v in self.headers.items():
            lk = k.lower()
            if lk in FORWARD_HEADERS or any(lk.startswith(p) for p in FORWARD_PREFIXES):
                headers[k] = v
        headers.update(auth)
        if 'authorization' in auth:
            betas = [b.strip() for b in headers.get('anthropic-beta', '').split(',') if b.strip()]
            for k in list(headers):
                if k.lower() == 'anthropic-beta':
                    del headers[k]
            if OAUTH_BETA not in betas:
                betas.append(OAUTH_BETA)
            headers['anthropic-beta'] = ','.join(betas)
        headers['Host'] = UPSTREAM.netloc
        headers['Content-Length'] = str(len(raw))
        target = path.path + ('?' + path.query if path.query else '')
        started = time.monotonic()
        state = Usage()
        conn = None
        delivered = 0
        status = None
        spool = None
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
            sse = 'text/event-stream' in ctype
            spool = LOG_DIR / (f'upstream-{seq:06}.sse' if sse else f'upstream-{seq:06}.json')
            if is_quota_error(status):
                hdrs = quota_headers(resp.getheaders())
                rec = quota_pause_record(hdrs, seq)
                log({'event': 'rate_limited', 'seq': seq, 'status': status, 'headers': hdrs,
                     'resumeAt': rec['resumeAt'], 'resumeSource': rec['source']})
                write_quota_pause(rec)
            self.send_response(status)
            for h in ['Content-Type', 'request-id', 'anthropic-organization-id', 'retry-after',
                      'x-should-retry']:
                if resp.getheader(h):
                    self.send_header(h, resp.getheader(h))
            for h, v in resp.getheaders():
                if h.lower().startswith('anthropic-ratelimit-'):
                    self.send_header(h, v)
            self.send_header('Connection', 'close')
            self.end_headers()
            with spool.open('wb') as f:
                if sse:
                    while True:
                        line = resp.readline(MAX_LINE + 1)
                        if not line:
                            break
                        if len(line) > MAX_LINE:
                            raise RuntimeError('SSE line over 8 MiB')
                        f.write(line)
                        if line.startswith(b'data:'):
                            try:
                                state.event(json.loads(line[5:].strip()))
                            except ValueError:
                                pass
                        self.wfile.write(line)
                        self.wfile.flush()
                        delivered += len(line)
                else:
                    data = resp.read(MAX_BODY + 1)
                    f.write(data)
                    if not is_quota_error(status) and is_quota_error(status, data):  # body-shaped quota error
                        hdrs = quota_headers(resp.getheaders())
                        rec = quota_pause_record(hdrs, seq)
                        log({'event': 'rate_limited', 'seq': seq, 'status': status, 'headers': hdrs,
                             'matchedBy': 'body', 'resumeAt': rec['resumeAt'], 'resumeSource': rec['source']})
                        write_quota_pause(rec)
                    try:
                        state.whole(json.loads(data))
                    except ValueError:
                        pass
                    self.wfile.write(data)
                    self.wfile.flush()
                    delivered += len(data)
            # usage-type headers on every response (budget gate); never an auth header
            log({'event': 'response', 'seq': seq, 'path': path.path, 'status': status,
                 'seconds': round(time.monotonic() - started, 3), 'raw': spool.name,
                 'bytes': delivered, 'ratelimit_headers': quota_headers(resp.getheaders()), **state.row()})
            if status in (401, 403):
                write_stop({'reason': 'upstream auth/permission error', 'status': status,
                            'seq': seq})
            if state.model and state.model != MODEL:
                write_stop({'reason': 'upstream response model differs', 'expected': MODEL,
                            'got': state.model, 'seq': seq})
        except Exception as e:
            log({'event': 'transport_error', 'seq': seq, 'status': status,
                 'class': type(e).__name__, 'message': str(e), 'delivered_bytes': delivered,
                 'raw': spool.name if spool else None, **state.row()})
            if status is None and delivered == 0:
                try:
                    self.reply(502, {'type': 'error', 'error': {'type': 'api_error',
                                                                'message': 'relay: upstream unreachable'}},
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
    log({'event': 'relay_start', 'model': MODEL, 'checks': CHECKS, 'quota_config': QUOTA_CFG, 'upstream': urllib.parse.urlunsplit(UPSTREAM),
         'marker_configured': bool(MARKER), 'save_bodies': SAVE_BODIES,
         'auth_file_present': AUTH_FILE.exists()})
    http.server.ThreadingHTTPServer(('0.0.0.0', port), Handler).serve_forever()


if __name__ == '__main__':
    main()
