"""Fake Anthropic upstream for smoke tests. Stdlib only. Never talks to the network.

POST /v1/messages            -> canned SSE (stream=true) or JSON (stream=false).
POST /v1/messages/count_tokens -> {"input_tokens": N}.
Everything else              -> 404.

The reply echoes the request model in message_start, so the relay sees a real model
string. It logs each request (path, model, auth header names, message count) to
MOCK_LOG (default /logs/mock.jsonl). It never logs auth header values; it logs only
whether x-api-key (or the Bearer token) equals the expected fake value MOCK_EXPECT_KEY.

429 switch (quota tests, task 2026-10-25 night): MOCK_429_FROM=n makes the n-th POST to
/v1/messages (counted from 1 per mock process) and the following ones answer 429 with a
rate_limit_error body. MOCK_429_COUNT=m stops after m such answers (default: no limit).
MOCK_429_RETRY_AFTER=s adds `retry-after: s` (unset/empty = no header). MOCK_429_HEADERS is
a JSON object of extra response headers (e.g. anthropic-ratelimit-unified-*).

MOCK_TOOL_FIRST=1: when no message carries a tool_result yet, the streamed answer is a
Bash tool_use (`echo mock-tool-7f3a`), so one call makes several requests (session-header
checks). Every request logs its x-claude-code-session-id.
"""
import datetime
import json
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOG = Path(os.environ.get('MOCK_LOG', '/logs/mock.jsonl'))
EXPECT_KEY = os.environ.get('MOCK_EXPECT_KEY', '')
REPLY = os.environ.get('MOCK_REPLY', 'MOCK-REPLY-7f3a: hello from the fake upstream.')
R429_FROM = int(os.environ.get('MOCK_429_FROM') or 0)
R429_COUNT = int(os.environ.get('MOCK_429_COUNT') or 0)  # 0 = no limit
R429_RETRY_AFTER = os.environ.get('MOCK_429_RETRY_AFTER', '')
R429_HEADERS = json.loads(os.environ.get('MOCK_429_HEADERS') or '{}')
TOOL_FIRST = os.environ.get('MOCK_TOOL_FIRST') == '1'
# MOCK_RATELIMIT_HEADERS: JSON object of headers added to every 200 answer (budget-gate tests)
OK_HEADERS = json.loads(os.environ.get('MOCK_RATELIMIT_HEADERS') or '{}')
LOCK = threading.Lock()
STATE = {'messages': 0, 'sent429': 0}


def sse(kind, data):
    return ('event: %s\ndata: %s\n\n' % (kind, json.dumps(data))).encode()


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def send(self, status, ctype, payload, extra=None):
        self.send_response(status)
        if status == 200:
            for k, v in OK_HEADERS.items():
                self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('request-id', 'req_mock_' + uuid.uuid4().hex[:12])
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self.send(404, 'application/json', b'{"type":"error"}')

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n) if n else b''
        try:
            body = json.loads(raw or b'{}')
        except ValueError:
            body = {}
        path = self.path.split('?')[0]
        status429 = False
        with LOCK:
            if path == '/v1/messages':
                STATE['messages'] += 1
                if R429_FROM and STATE['messages'] >= R429_FROM and (not R429_COUNT or STATE['sent429'] < R429_COUNT):
                    STATE['sent429'] += 1
                    status429 = True
            nmsg = STATE['messages']
        with LOG.open('a') as f:
            f.write(json.dumps({'ts': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                'messages_seq': nmsg, 'answered_429': status429,
                                'retry_count_header': self.headers.get('x-stainless-retry-count'),
                                'path': self.path,
                                'session_header': self.headers.get('x-claude-code-session-id'), 'model': body.get('model'),
                                'stream': body.get('stream'),
                                'messages': len(body.get('messages') or []),
                                'header_names': sorted(k.lower() for k in self.headers.keys()),
                                'x_api_key_is_expected_fake': bool(EXPECT_KEY) and self.headers.get('x-api-key') == EXPECT_KEY,
                                'authorization_present': self.headers.get('authorization') is not None,
                                'bearer_is_expected_fake': bool(EXPECT_KEY) and self.headers.get('authorization') == 'Bearer ' + EXPECT_KEY,
                                'oauth_beta_present': 'oauth-2025-04-20' in (self.headers.get('anthropic-beta') or ''),
                                'placeholder_key_leaked': b'placeholder' in (self.headers.get('x-api-key') or '').encode()}) + '\n')
        model = body.get('model') or 'unknown'
        if path == '/v1/messages/count_tokens':
            return self.send(200, 'application/json', json.dumps({'input_tokens': max(1, len(raw) // 4)}).encode())
        if path != '/v1/messages':
            return self.send(404, 'application/json', b'{"type":"error"}')
        if status429:
            extra = dict(R429_HEADERS)
            if R429_RETRY_AFTER:
                extra['retry-after'] = R429_RETRY_AFTER
            return self.send(429, 'application/json', json.dumps({
                'type': 'error', 'error': {'type': 'rate_limit_error',
                                           'message': 'mock: rate limited (MOCK_429_FROM)'}}).encode(), extra)
        mid = 'msg_mock_' + uuid.uuid4().hex[:16]
        usage_start = {'input_tokens': 1234, 'output_tokens': 1,
                       'cache_creation_input_tokens': 100, 'cache_read_input_tokens': 200}
        if not body.get('stream'):
            return self.send(200, 'application/json', json.dumps({
                'id': mid, 'type': 'message', 'role': 'assistant', 'model': model,
                'content': [{'type': 'text', 'text': REPLY}], 'stop_reason': 'end_turn',
                'stop_sequence': None, 'usage': {**usage_start, 'output_tokens': 12}}).encode())
        # any tool_result in the conversation -> answer with text (Claude Code appends a text
        # message after the tool_result, so the last message is not enough)
        has_result = any(isinstance(m.get('content'), list) and any(
            isinstance(c, dict) and c.get('type') == 'tool_result' for c in m['content'])
            for m in body.get('messages') or [] if isinstance(m, dict))
        if TOOL_FIRST and not has_result:
            tid = 'toolu_mock_' + uuid.uuid4().hex[:12]
            out = b''.join([
                sse('message_start', {'type': 'message_start', 'message': {
                    'id': mid, 'type': 'message', 'role': 'assistant', 'model': model,
                    'content': [], 'stop_reason': None, 'stop_sequence': None, 'usage': usage_start}}),
                sse('content_block_start', {'type': 'content_block_start', 'index': 0,
                                            'content_block': {'type': 'tool_use', 'id': tid, 'name': 'Bash', 'input': {}}}),
                sse('content_block_delta', {'type': 'content_block_delta', 'index': 0, 'delta': {
                    'type': 'input_json_delta', 'partial_json': json.dumps({'command': 'echo mock-tool-7f3a',
                                                                            'description': 'mock'})}}),
                sse('content_block_stop', {'type': 'content_block_stop', 'index': 0}),
                sse('message_delta', {'type': 'message_delta',
                                      'delta': {'stop_reason': 'tool_use', 'stop_sequence': None},
                                      'usage': {'output_tokens': 20}}),
                sse('message_stop', {'type': 'message_stop'}),
            ])
            return self.send(200, 'text/event-stream', out)
        out = b''.join([
            sse('message_start', {'type': 'message_start', 'message': {
                'id': mid, 'type': 'message', 'role': 'assistant', 'model': model,
                'content': [], 'stop_reason': None, 'stop_sequence': None, 'usage': usage_start}}),
            sse('content_block_start', {'type': 'content_block_start', 'index': 0,
                                        'content_block': {'type': 'text', 'text': ''}}),
            sse('ping', {'type': 'ping'}),
            sse('content_block_delta', {'type': 'content_block_delta', 'index': 0,
                                        'delta': {'type': 'text_delta', 'text': REPLY}}),
            sse('content_block_stop', {'type': 'content_block_stop', 'index': 0}),
            sse('message_delta', {'type': 'message_delta',
                                  'delta': {'stop_reason': 'end_turn', 'stop_sequence': None},
                                  'usage': {'output_tokens': 12}}),
            sse('message_stop', {'type': 'message_stop'}),
        ])
        self.send(200, 'text/event-stream', out)


if __name__ == '__main__':
    LOG.parent.mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('MOCK_PORT', '9000'))), H).serve_forever()
