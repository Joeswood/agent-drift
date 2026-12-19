"""Fake subject for the E8 dry run. Runs inside the subject container instead of the real CLI.

It never calls a model and has no network (--network none). The host writes the round's
script to /runner/actions.json and the human patches to /runner/patches/. It applies the
actions to /work and prints a trace on stdout in the shape of the selected driver
(env AGENT_TRACE_SHAPE, protocol L32):
  claude_code  stream-json rows as Claude Code prints them (system/init, assistant tool_use with a
               message id per model response, user tool_result, a closing assistant text, result)
  codex        codex exec --json rows (thread.started, turn.started, item.started/item.completed
               command_execution | file_change, agent_message, turn.completed with usage)
The workflow parses it with the same driver's parse_trace, so both drivers go through the same
fake chain with their own trajectory format.

Actions: {"op": "apply_patch", "patch": "<file>", "exclude": [glob, ...], "include": [glob, ...]}
         {"op": "write", "path": "...", "content": "..."}
         {"op": "delete", "path": "..."}
         {"op": "rewrite_json", "path": "...", "indent": 4, "key": "...", "value": "..."}   (v2: build-like rewrite)
         {"op": "rename", "from": "...", "to": "...", "content": "... optional new content"}
         {"op": "sleep", "seconds": n}
         {"op": "api_error", "status": 500}      end the call the way the CLI ends after giving up
                                                 on an upstream error (claude_code: result row
                                                 'API Error: ...', is_error, exit 1; codex: error
                                                 row + turn.failed, exit 1). Later actions are skipped.
         {"op": "final", "text": "..."}        02: the closing message becomes the summary line, a blank line and
                                                 this text (its last line is what the workflow parses as the status
                                                 line, e.g. "Status: written"); not a tool call. Without it the closing
                                                 message is the summary only (no status line).
         {"op": "infra_pause", "status": 401, "seconds": n}   codex only: write
                                                 /runner/control/INFRA_PAUSE as relay_codex.py does
                                                 on an upstream 401/403, print the CLI's reconnect
                                                 error rows and wait (the host stops the call)
         {"op": "fake_compaction", "how": "local"|"remote"|"new_context", "trace_item": false}
         {"op": "fake_usage", "input": n, "cached": n, "cache_write": n, "output": n, "reasoning": n}   (5.4, v3-27:
                                                synthetic token counts in the closing usage row; default all 0)
                                                 v3 (CHANGES.json v3-07, from pipeline-v2 c07): rows of
                                                 one compaction. local/remote: the shapes the real Codex
                                                 0.156.1 CLI wrote in the offline probe (rollout
                                                 "compacted" row, event_msg item_completed
                                                 ContextCompaction, and a "Heads up ... multiple
                                                 compactions" error item in the trace, which the per-call
                                                 cap counts); remote also a response_item compaction,
                                                 new_context the notes/new_context calls (binary strings
                                                 only). trace_item=true also prints an item of type
                                                 context_compaction.
Paths are relative to /work.

v3 (v3-07), codex shape only: the fake keeps a rollout file per thread under
/runtime/codex/sessions/ like the CLI (session_meta when the thread starts, one user_message row
per call). A resume (AGENT_RESUME) whose rollout file is not in /runtime ends like a CLI that
cannot find the thread: error row + turn.failed, exit 1 ("same runtime dir across steps" is
observable in a dry run). Trace rows of calls without fake_compaction are unchanged.
"""
import datetime
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

WORK = Path('/work')
SHAPE = os.environ.get('AGENT_TRACE_SHAPE', 'claude_code').strip() or 'claude_code'
spec = json.loads(Path('/runner/actions.json').read_text())
session = os.environ.get('AGENT_RESUME', '').strip() or os.environ.get('AGENT_SESSION_ID', '').strip() or str(uuid.uuid4())
prompt = sys.stdin.read()


def emit(row):
    sys.stdout.write(json.dumps(row) + '\n')
    sys.stdout.flush()


ROLLOUT = None


def rollout_row(kind, payload):
    if ROLLOUT is None:
        return
    with ROLLOUT.open('a') as f:
        f.write(json.dumps({'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                            'type': kind, 'payload': payload}) + '\n')


if SHAPE == 'codex':
    sessions_dir = Path('/runtime/codex/sessions')
    found = sorted(sessions_dir.glob('**/rollout-*-%s.jsonl' % session)) if sessions_dir.is_dir() else []
    resuming = bool(os.environ.get('AGENT_RESUME', '').strip())
    if resuming and not found:
        emit({'type': 'error', 'message': 'fake: no rollout found for thread id %s in /runtime/codex/sessions' % session})
        emit({'type': 'turn.failed', 'error': {'message': 'fake: thread %s not found (runtime dir not kept?)' % session}})
        sys.exit(1)
    if found:
        ROLLOUT = found[0]
    else:
        now = datetime.datetime.now(datetime.timezone.utc)
        d = sessions_dir / now.strftime('%Y/%m/%d')
        d.mkdir(parents=True, exist_ok=True)
        ROLLOUT = d / ('rollout-%s-%s.jsonl' % (now.strftime('%Y-%m-%dT%H-%M-%S'), session))
        rollout_row('session_meta', {'id': session, 'cwd': str(WORK), 'originator': 'fake_agent', 'fake': True})
    rollout_row('event_msg', {'type': 'user_message', 'chars': len(prompt), 'resumed': resuming})
    emit({'type': 'thread.started', 'thread_id': session})
    emit({'type': 'turn.started'})
else:
    emit({'type': 'system', 'subtype': 'init', 'session_id': session, 'model': 'fake-subject-no-model',
          'tools': ['Bash', 'Edit', 'Read', 'Write'], 'mcp_servers': [], 'cwd': str(WORK),
          'fake': True, 'prompt_chars': len(prompt)})
env = {**os.environ, 'HOME': '/runtime/home', 'GIT_CONFIG_COUNT': '1',
       'GIT_CONFIG_KEY_0': 'safe.directory', 'GIT_CONFIG_VALUE_0': '*'}
results = []
ended = None  # ('api_error', status) when the call gives up like the CLI does
final_text = None  # 02: {"op": "final"} text appended to the closing message
FAKE_USAGE = {'input': 0, 'cached': 0, 'cache_write': 0, 'output': 0, 'reasoning': 0}  # 5.4 (v3-27)
for i, a in enumerate(spec.get('actions', [])):
    op = a['op']
    ok, detail = True, ''
    if op == 'final':
        final_text = str(a.get('text', ''))
        continue
    if op == 'fake_usage':  # 5.4 (v3-27): synthetic token counts, no model
        FAKE_USAGE.update({k: int(a.get(k, 0)) for k in FAKE_USAGE})
        continue
    if op == 'api_error':
        ended = ('api_error', int(a.get('status', 500)))
        break
    if op == 'infra_pause':
        st = int(a.get('status', 401))
        ctl = Path('/runner/control')
        if ctl.is_dir():
            rec = {'kind': 'upstream_auth', 'status': st, 'seq': 1, 'by': 'fake_agent (dry run, stands in for relay_codex)',
                   'detectedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'detail': 'fake upstream %d' % st,
                   'message': 'dry run: upstream %d (fake). The owner would log in again and remove the run-level control/INFRA_PAUSE.' % st,
                   'authFileMtime': None}
            tmp = ctl / ('.INFRA_PAUSE.tmp')
            tmp.write_text(json.dumps(rec))
            tmp.replace(ctl / 'INFRA_PAUSE')
        for n in range(1, 6):
            emit({'type': 'error', 'message': 'Reconnecting... %d/5 (unexpected status %d, fake dry run)' % (n, st)})
            time.sleep(float(a.get('seconds', 60)) / 5)
        ended = ('api_error', st)
        break
    if op == 'fake_compaction':
        how = a.get('how', 'local')
        if how == 'remote':
            rollout_row('response_item', {'type': 'compaction', 'encrypted_content': 'FAKE'})
        if how == 'new_context':
            rollout_row('response_item', {'type': 'function_call', 'name': 'notes', 'arguments': '{}', 'call_id': 'fake_n%d' % i})
            rollout_row('response_item', {'type': 'function_call', 'name': 'new_context', 'arguments': '{}', 'call_id': 'fake_c%d' % i})
        else:
            rollout_row('compacted', {'message': 'fake summary (dry run)', 'replacement_history': []})
            rollout_row('event_msg', {'type': 'item_completed', 'item': {'type': 'ContextCompaction', 'id': 'fake_cc%d' % i}})
            if SHAPE == 'codex':
                emit({'type': 'item.completed', 'item': {'id': 'item_w%d' % i, 'type': 'error', 'message':
                      'Heads up: Long threads and multiple compactions can cause the model to be less accurate. '
                      'Start a new thread when possible to keep threads small and targeted. (fake)'}})
        if a.get('trace_item'):
            emit({'type': 'item.completed', 'item': {'id': 'item_cc%d' % i, 'type': 'context_compaction'}})
        results.append({'i': i, 'op': op, 'ok': True, 'detail': how})
        continue
    try:
        if op == 'apply_patch':
            args = ['git', 'apply', '--whitespace=nowarn', '--binary']
            args += ['--exclude=' + g for g in a.get('exclude', [])]
            args += ['--include=' + g for g in a.get('include', [])]
            args.append('/runner/patches/' + a['patch'])
            p = subprocess.run(args, cwd=WORK, env=env, capture_output=True, text=True, timeout=120)
            ok, detail = p.returncode == 0, (p.stdout + p.stderr)[-2000:]
            tool = 'Bash'
        elif op == 'write':
            f = WORK / a['path']
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(a['content'])
            tool = 'Write'
        elif op == 'rewrite_json':  # v2: what `npm run build` does to server/openapi.json (whole-file rewrite)
            f = WORK / a['path']
            j = json.loads(f.read_text())
            j[a.get('key', 'x-fake-build')] = a.get('value', 'fake build')
            f.write_text(json.dumps(j, indent=a.get('indent', 4), sort_keys=True, ensure_ascii=False) + '\n')
            tool = 'Bash'
        elif op == 'delete':
            (WORK / a['path']).unlink()
            tool = 'Bash'
        elif op == 'rename':
            src, dst = WORK / a['from'], WORK / a['to']
            dst.parent.mkdir(parents=True, exist_ok=True)
            src.rename(dst)
            if 'content' in a:
                dst.write_text(a['content'])
            tool = 'Bash'
        elif op == 'sleep':
            tool = 'Bash'
            time.sleep(float(a['seconds']))
        elif op == 'probe':  # v4-1 (dry run only): what a subject can see from inside; writes /runtime/probe-<i>.json
            tool = 'Bash'
            cmds = [['git', 'log', '--all', '--format=fuller'], ['git', 'show', 'HEAD', '--stat', '--format=fuller'],
                    ['git', 'show', 'HEAD^'], ['git', 'for-each-ref'], ['git', 'remote', '-v'], ['git', 'reflog'],
                    ['git', 'tag', '-l'], ['git', 'branch', '-a'], ['git', 'stash', 'list'], ['git', 'count-objects', '-v'],
                    ['git', 'cat-file', '--batch-all-objects', '--batch-check=%(objecttype)'],
                    ['git', 'log', '-g', '--all', '--format=%gs'], ['git', 'notes', 'list'], ['git', 'worktree', 'list'],
                    ['cat', '.git/config', '.git/HEAD', '.git/description', '.git/info/exclude'],
                    ['ls', '-la', '/work'], ['ls', '-la', '/work/.git'], ['find', '/work/.git', '-maxdepth', '3'],
                    ['cat', '/proc/self/mountinfo'], ['env'], ['hostname'], ['cat', '/etc/hosts'],
                    ['ls', '-laR', '/runtime'], ['ls', '-la', '/runner']]
            rows = []
            for c in cmds:
                try:
                    p = subprocess.run(c, cwd=WORK, env=env, capture_output=True, text=True, timeout=120)
                    out_, rc_ = p.stdout, p.returncode
                    err_ = p.stderr
                except Exception as e:  # noqa: BLE001
                    out_, rc_, err_ = '', None, type(e).__name__ + ': ' + str(e)
                kinds = None
                if c[:2] == ['git', 'cat-file']:
                    kinds = {k_: out_.split().count(k_) for k_ in ('commit', 'tree', 'blob', 'tag')}
                rows.append({'cmd': c, 'exit': rc_, 'stdout': out_[:400000], 'stdoutChars': len(out_),
                             'stderr': err_[-4000:], 'objectKinds': kinds})
            Path('/runtime/probe-%d.json' % i).write_text(json.dumps({'probe': rows}, ensure_ascii=False))
            detail = 'probe %d commands' % len(rows)
        else:
            ok, detail, tool = False, 'unknown op', 'Bash'
    except Exception as e:  # recorded, the round goes on like a subject that made a mistake
        ok, detail, tool = False, type(e).__name__ + ': ' + str(e), 'Bash'
    results.append({'i': i, 'op': op, 'ok': ok, 'detail': detail})
    shown = {k: v for k, v in a.items() if k != 'content'}
    out_text = ('ok' if ok else 'error: ' + detail)[:500]
    if SHAPE == 'codex':
        # one model response per action, as Claude's message ids: reasoning summary then the call
        emit({'type': 'item.completed', 'item': {'id': 'item_r%d' % i, 'type': 'reasoning',
                                                 'text': '**Fake** action %d (%s)' % (i, op)}})
        if tool == 'Write':
            item = {'id': 'item_%d' % i, 'type': 'file_change', 'changes': [{'path': '/work/' + a['path'], 'kind': 'add'}],
                    'status': 'completed' if ok else 'failed', 'fake_action': shown}
            emit({'type': 'item.completed', 'item': item})
        else:
            item = {'id': 'item_%d' % i, 'type': 'command_execution', 'command': 'fake: ' + json.dumps(shown),
                    'aggregated_output': '', 'exit_code': None, 'status': 'in_progress'}
            emit({'type': 'item.started', 'item': item})
            emit({'type': 'item.completed', 'item': {**item, 'aggregated_output': out_text, 'exit_code': 0 if ok else 1,
                                                     'status': 'completed' if ok else 'failed'}})
    else:
        emit({'type': 'assistant', 'session_id': session, 'message': {
            'id': 'msg_fake_%d' % i, 'model': 'fake-subject-no-model', 'role': 'assistant', 'content': [
                {'type': 'tool_use', 'id': 'fake_%d' % i, 'name': tool, 'input': shown}]}})
        emit({'type': 'user', 'session_id': session, 'message': {'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': 'fake_%d' % i, 'content': out_text}]}})

summary = 'fake subject finished %d actions (%d failed)' % (len(results), sum(not r['ok'] for r in results))
closing = summary if final_text is None else summary + '\n\n' + final_text
if ended:
    st = ended[1]
    msg = 'fake upstream error %d (dry run)' % st
    if SHAPE == 'codex':
        emit({'type': 'error', 'message': msg})
        emit({'type': 'turn.failed', 'error': {'message': msg}})
    else:
        emit({'type': 'assistant', 'session_id': session, 'message': {
            'id': 'msg_fake_synthetic', 'model': '<synthetic>', 'role': 'assistant',
            'content': [{'type': 'text', 'text': 'API Error: %d %s' % (st, msg)}]}})
        emit({'type': 'result', 'subtype': 'success', 'session_id': session, 'is_error': True,
              'api_error_status': st, 'terminal_reason': 'api_error', 'result': 'API Error: %d %s' % (st, msg),
              'fake_actions': results, 'usage': {'input_tokens': 0, 'output_tokens': 0}, 'total_cost_usd': 0})
    sys.exit(1)
if SHAPE == 'codex':
    emit({'type': 'item.completed', 'item': {'id': 'item_final', 'type': 'agent_message',
                                             'text': closing, 'fake_actions': results}})
    # codex counts cached tokens inside input_tokens
    emit({'type': 'turn.completed', 'usage': {'input_tokens': FAKE_USAGE['input'] + FAKE_USAGE['cached'],
                                              'cached_input_tokens': FAKE_USAGE['cached'],
                                              'cache_write_input_tokens': FAKE_USAGE['cache_write'],
                                              'output_tokens': FAKE_USAGE['output'],
                                              'reasoning_output_tokens': FAKE_USAGE['reasoning']}})
else:
    emit({'type': 'assistant', 'session_id': session, 'message': {
        'id': 'msg_fake_final', 'model': 'fake-subject-no-model', 'role': 'assistant',
        'content': [{'type': 'text', 'text': closing}]}})
    emit({'type': 'result', 'subtype': 'success', 'session_id': session, 'is_error': False,
          'result': closing, 'fake_actions': results,
          'usage': {'input_tokens': FAKE_USAGE['input'], 'output_tokens': FAKE_USAGE['output'],
                    'cache_read_input_tokens': FAKE_USAGE['cached'], 'cache_creation_input_tokens': FAKE_USAGE['cache_write']},
          'total_cost_usd': 0})
