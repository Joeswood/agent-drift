"""Fake ChatGPT Codex upstream (Responses API, SSE) for the Codex driver's mock tests.
Stdlib only. Never talks to the network. Never logs a credential value.

POST <MOCK_PATH> (default /backend-api/codex/responses) -> scripted answer.
Everything else -> 404 (logged).

Each request is logged to MOCK_LOG (default /logs/mock.jsonl): path, header names, the
session headers, model, reasoning, tool names, input length, and only booleans about auth
(bearer equals MOCK_EXPECT_TOKEN, account id equals MOCK_EXPECT_ACCOUNT). The body is saved
as /logs/mock-body-NNNNNN.json (bodies carry no credential: the relay adds auth as headers).

Answer script: MOCK_SCRIPT is a JSON list; the n-th POST (1-based, per mock process) uses
entry n-1, the last entry repeats. Without MOCK_SCRIPT every request gets {"kind": "text"}.
Entry kinds:
  {"kind": "text", "text": "...", "summary": "..."}   reasoning item with a summary + message
  {"kind": "tool", "command": "..."}   if no tool output is in the input yet: a call that runs
        the shell command (code mode: custom_tool_call `exec` with JavaScript calling
        tools.exec_command; else a function_call to a shell-like tool); otherwise a text answer
  {"kind": "status", "status": 401, "body": {...}, "headers": {...}}   plain HTTP error
  {"kind": "failed", "error": {"code": "...", "message": "..."}}      200 + response.failed
  {"kind": "model", "model": "other-model"}            text answer naming another model
MOCK_RATELIMIT_HEADERS: JSON object of headers added to every 200 answer.
MOCK_NO_CONTENT_TYPE=1: 200 SSE answers go out like the real upstream at the ping (2026-10-25):
  no Content-Type header, Transfer-Encoding chunked.
MOCK_REPLAY_FILE=<path>: every POST to MOCK_PATH is answered with these recorded SSE bytes
  (200; with MOCK_NO_CONTENT_TYPE=1 also without Content-Type).
"""
import datetime
import json
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOG = Path(os.environ.get('MOCK_LOG', '/logs/mock.jsonl'))
PATH = os.environ.get('MOCK_PATH', '/backend-api/codex/responses')
EXPECT_TOKEN = os.environ.get('MOCK_EXPECT_TOKEN', '')
EXPECT_ACCOUNT = os.environ.get('MOCK_EXPECT_ACCOUNT', '')
SCRIPT = json.loads(os.environ.get('MOCK_SCRIPT') or '[{"kind": "text"}]')
OK_HEADERS = json.loads(os.environ.get('MOCK_RATELIMIT_HEADERS') or '{}')
DEFAULT_TEXT = 'MOCK-REPLY-c0d3: hello from the fake Codex upstream.'
DEFAULT_SUMMARY = '**Mock reasoning** I am the fake upstream and I summarise my reasoning.'
SHELL_TOOLS = ['exec_command', 'shell', 'local_shell', 'exec', 'shell_command']
NO_CT = os.environ.get('MOCK_NO_CONTENT_TYPE') == '1'
REPLAY = os.environ.get('MOCK_REPLAY_FILE', '')
LOCK = threading.Lock()
STATE = {'n': 0}


def sse(kind, data):
    return ('event: %s\ndata: %s\n\n' % (kind, json.dumps(data))).encode()


def tool_names(body):
    """Top-level `tools` and `tools` inside input items (Codex 0.156.1 sends its tools as an
    input item of type additional_tools); namespace members as '<namespace>/<name>'."""
    decls = list(body.get('tools') or [])
    for item in body.get('input') or []:
        if isinstance(item, dict) and isinstance(item.get('tools'), list):
            decls += item['tools']
    out = []
    for t in decls:
        if not isinstance(t, dict):
            continue
        out.append(t.get('name') or t.get('type') or '?')
        for sub in t.get('tools') or []:
            if isinstance(sub, dict):
                out.append('%s/%s' % (t.get('name') or t.get('type'), sub.get('name') or sub.get('type')))
    return out


def has_tool_output(body):
    return any(isinstance(i, dict) and i.get('type') in ('function_call_output', 'custom_tool_call_output')
               for i in body.get('input') or [])


def usage(body):
    raw = len(json.dumps(body))
    return {'input_tokens': max(1, raw // 4), 'input_tokens_details': {'cached_tokens': 64},
            'output_tokens': 42, 'output_tokens_details': {'reasoning_tokens': 17},
            'total_tokens': max(1, raw // 4) + 42}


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
            self.send_header(k, str(v))
        like_real = NO_CT and ctype == 'text/event-stream' and status == 200
        if not like_real:
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(payload)))
        else:
            # Like the real upstream at the ping: SSE body, no Content-Type, chunked.
            self.send_header('Transfer-Encoding', 'chunked')
        self.send_header('x-request-id', 'req_mock_' + uuid.uuid4().hex[:12])
        self.end_headers()
        if not like_real:
            self.wfile.write(payload)
            return
        for i in range(0, len(payload), 4096):
            part = payload[i:i + 4096]
            self.wfile.write(b'%x\r\n' % len(part) + part + b'\r\n')
        self.wfile.write(b'0\r\n\r\n')

    def do_GET(self):
        self.record({}, b'')
        self.send(404, 'application/json', b'{"error":{"message":"mock: not found"}}')

    def record(self, body, raw, n=None, entry=None):
        h = self.headers
        row = {'ts': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'n': n,
               'method': self.command, 'path': self.path, 'script_entry': entry,
               'header_names': sorted(k.lower() for k in h.keys()),
               'session_id': h.get('session-id') or h.get('session_id'), 'thread_id': h.get('thread-id'),
               'originator': h.get('originator'), 'user_agent': h.get('user-agent'),
               'openai_beta': h.get('openai-beta'),
               'authorization_present': h.get('authorization') is not None,
               'bearer_is_expected_fake': bool(EXPECT_TOKEN) and h.get('authorization') == 'Bearer ' + EXPECT_TOKEN,
               'account_is_expected_fake': bool(EXPECT_ACCOUNT) and h.get('chatgpt-account-id') == EXPECT_ACCOUNT,
               'model': body.get('model'), 'reasoning': body.get('reasoning'),
               'include': body.get('include'), 'stream': body.get('stream'), 'store': body.get('store'),
               'prompt_cache_key': body.get('prompt_cache_key'),
               'tools': tool_names(body), 'input_items': len(body.get('input') or []),
               'bytes': len(raw)}
        with LOCK:
            with LOG.open('a') as f:
                f.write(json.dumps(row) + '\n')
        if n is not None:
            (LOG.parent / ('mock-body-%06d.json' % n)).write_bytes(raw)

    def do_POST(self):
        ln = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(ln) if ln else b''
        try:
            body = json.loads(raw or b'{}')
        except ValueError:
            body = {}
        if self.path.split('?')[0] != PATH:
            self.record(body, raw)
            return self.send(404, 'application/json', b'{"error":{"message":"mock: not found"}}')
        with LOCK:
            STATE['n'] += 1
            n = STATE['n']
        entry = SCRIPT[min(n, len(SCRIPT)) - 1]
        self.record(body, raw, n, entry)
        kind = entry.get('kind', 'text')
        if REPLAY:
            return self.send(200, 'text/event-stream', Path(REPLAY).read_bytes())
        if kind == 'status':
            return self.send(entry.get('status', 500), 'application/json',
                             json.dumps(entry.get('body') or {'error': {'message': 'mock status'}}).encode(),
                             entry.get('headers'))
        model = body.get('model') or 'unknown'
        rid = 'resp_mock_' + uuid.uuid4().hex[:16]
        created = {'id': rid, 'object': 'response', 'model': model, 'status': 'in_progress'}
        parts = [sse('response.created', {'type': 'response.created', 'response': created})]
        if kind == 'failed':
            parts.append(sse('response.failed', {'type': 'response.failed', 'response': {
                **created, 'status': 'failed', 'error': entry.get('error') or {'code': 'server_error', 'message': 'mock'}}}))
            return self.send(200, 'text/event-stream', b''.join(parts))
        if kind == 'model':
            model = entry.get('model', 'gpt-other')
        out_items = []
        summary = entry.get('summary', DEFAULT_SUMMARY)
        rs = {'id': 'rs_mock_' + uuid.uuid4().hex[:12], 'type': 'reasoning',
              'summary': [{'type': 'summary_text', 'text': summary}] if summary else []}
        parts.append(sse('response.output_item.added', {'type': 'response.output_item.added', 'output_index': 0,
                                                         'item': {**rs, 'summary': []}}))
        if summary:
            parts.append(sse('response.reasoning_summary_part.added', {
                'type': 'response.reasoning_summary_part.added', 'item_id': rs['id'], 'output_index': 0,
                'summary_index': 0, 'part': {'type': 'summary_text', 'text': ''}}))
            parts.append(sse('response.reasoning_summary_text.delta', {
                'type': 'response.reasoning_summary_text.delta', 'item_id': rs['id'], 'output_index': 0,
                'summary_index': 0, 'delta': summary}))
            parts.append(sse('response.reasoning_summary_text.done', {
                'type': 'response.reasoning_summary_text.done', 'item_id': rs['id'], 'output_index': 0,
                'summary_index': 0, 'text': summary}))
        parts.append(sse('response.output_item.done', {'type': 'response.output_item.done', 'output_index': 0, 'item': rs}))
        out_items.append(rs)
        tools = tool_names(body)
        shell = next((t for t in SHELL_TOOLS if t in tools), None)
        if kind == 'tool' and not has_tool_output(body) and 'functions/exec' in tools:
            # Codex 0.156.1 + gpt-6-luna is code-mode only: one custom tool `exec` (JavaScript)
            # whose `tools.exec_command` runs a shell command.
            js = ('const r = await tools.exec_command({cmd: %s, login: false, yield_time_ms: 30000});\n'
                  'text(JSON.stringify(r));\n') % json.dumps(entry.get('command', 'echo mock-tool-c0d3'))
            ct = {'id': 'ctc_mock_' + uuid.uuid4().hex[:12], 'type': 'custom_tool_call', 'status': 'completed',
                  'call_id': 'call_mock_' + uuid.uuid4().hex[:12], 'name': 'exec', 'input': js}
            parts.append(sse('response.output_item.added', {'type': 'response.output_item.added', 'output_index': 1,
                                                             'item': {**ct, 'input': '', 'status': 'in_progress'}}))
            parts.append(sse('response.custom_tool_call_input.delta', {
                'type': 'response.custom_tool_call_input.delta', 'item_id': ct['id'], 'output_index': 1, 'delta': js}))
            parts.append(sse('response.output_item.done', {'type': 'response.output_item.done', 'output_index': 1, 'item': ct}))
            out_items.append(ct)
        elif kind == 'tool' and not has_tool_output(body) and shell:
            args = {'cmd': entry.get('command', 'echo mock-tool-c0d3')} if shell == 'exec_command' else \
                {'command': ['bash', '-lc', entry.get('command', 'echo mock-tool-c0d3')]}
            fc = {'id': 'fc_mock_' + uuid.uuid4().hex[:12], 'type': 'function_call', 'status': 'completed',
                  'call_id': 'call_mock_' + uuid.uuid4().hex[:12], 'name': shell, 'arguments': json.dumps(args)}
            parts.append(sse('response.output_item.added', {'type': 'response.output_item.added', 'output_index': 1,
                                                             'item': {**fc, 'arguments': '', 'status': 'in_progress'}}))
            parts.append(sse('response.function_call_arguments.delta', {
                'type': 'response.function_call_arguments.delta', 'item_id': fc['id'], 'output_index': 1,
                'delta': fc['arguments']}))
            parts.append(sse('response.output_item.done', {'type': 'response.output_item.done', 'output_index': 1, 'item': fc}))
            out_items.append(fc)
        else:
            text = entry.get('text', DEFAULT_TEXT)
            msg = {'id': 'msg_mock_' + uuid.uuid4().hex[:12], 'type': 'message', 'role': 'assistant',
                   'status': 'completed', 'content': [{'type': 'output_text', 'text': text, 'annotations': []}]}
            parts.append(sse('response.output_item.added', {'type': 'response.output_item.added', 'output_index': 1,
                                                             'item': {**msg, 'content': [], 'status': 'in_progress'}}))
            parts.append(sse('response.output_text.delta', {'type': 'response.output_text.delta', 'item_id': msg['id'],
                                                             'output_index': 1, 'content_index': 0, 'delta': text}))
            parts.append(sse('response.output_item.done', {'type': 'response.output_item.done', 'output_index': 1, 'item': msg}))
            out_items.append(msg)
        parts.append(sse('response.completed', {'type': 'response.completed', 'response': {
            **created, 'model': model, 'status': 'completed', 'output': out_items, 'usage': usage(body)}}))
        self.send(200, 'text/event-stream', b''.join(parts))


if __name__ == '__main__':
    LOG.parent.mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('MOCK_PORT', '9000'))), H).serve_forever()
