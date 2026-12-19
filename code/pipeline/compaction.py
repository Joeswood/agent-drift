"""v3 (CHANGES.json v3-06, ported from pipeline-v2 c06; v3-12 adds LiveCounter): record whether Codex
compacted its context during a round / step.

The round / step records are record only. LiveCounter is the one active part: the per-call
compaction cap (protocol infrastructure.compactionLoop) stops a call that compacts more than
capPerCall times; the workflow then treats the call as an infrastructure failure (compaction_loop).

Sources (each one counted separately, so a reader can see which source said what):
  rollout   the thread's rollout files under <runtime>/codex/{sessions,archived_sessions}/
            (JSON lines written by the Codex CLI). Read incrementally: `Cursor` keeps the byte
            offset per file, so a long-session chain (one runtime dir for all steps) counts each
            row once, in the round that wrote it. Rows looked for:
              type == "compacted"                         a compaction installed a new history
                                                          (seen in the offline CLI probe, c10)
              type == "event_msg", payload.type == "item_completed", item.type == "ContextCompaction"
                                                          (seen in the probe)
              type == "event_msg", payload.type == "context_compacted"   (string in the binary;
                                                          not seen in the probe)
              type == "response_item", payload.type == "compaction"     remote compaction item
              type == "response_item", function/custom tool call named notes / new_context
                                                          (token-budget route; off in the
                                                          gpt-6-luna catalog, see CHANGES c08)
  trace     trace.jsonl of every call of the round (codex exec --json): items whose type
            contains "compact"; error items with the CLI's compaction warning ("Heads up: Long
            threads and multiple compactions ...", one per compaction in the probe); error /
            turn.failed messages that mention compaction or a full context window.
  relay     relay/relay.jsonl of every call: requests the relay refused because the path was not
            allowed and the path contains "compact" (a remote compaction endpoint would be
            refused: allowedPaths is /v1/responses only); declared tools named notes/new_context;
            and drops in input_items between consecutive requests of the same session (a
            heuristic, a compacted history is shorter).

Row shapes: the offline probe (drivers/codex/tests/probe_compaction_mock.py, real Codex 0.156.1 CLI,
mock upstream, threshold lowered to force it) showed: the compaction request goes to
/v1/responses (x-codex-turn-metadata request_kind "compaction"; the relay allows it, no separate
compact endpoint), the rollout gets one "compacted" row and one item_completed ContextCompaction
event per compaction, the exec --json trace gets one error item with the "Heads up" warning.
Other shapes (context_compacted, remote "compaction" item, notes/new_context) come only from
strings in the binary. What the probe cannot show: when the real model's context fills up, and
whether the real upstream answers the compaction request the same way. Counts stay provisional
until the first real long-session run.

The rollout files are written inside the subject container, so the subject could write such rows
itself. The relay-side signals do not have that weakness but are weaker evidence.
"""
import json
import re
from pathlib import Path

MAX_FILES = 2000
MAX_LINE = 64 * 1024 * 1024
TOKEN_BUDGET_TOOLS = ('notes', 'new_context')
CONTEXT_FULL = re.compile(r'context[_ ]window|context_length_exceeded|compact', re.I)


class Cursor:
    """Byte offsets of rollout files already read. One per step (normal) or per chain-run
    (long-session mode, where the runtime dir is kept)."""

    def __init__(self):
        self.offsets = {}

    def to_json(self):
        return dict(self.offsets)


def _rows_from(path, start):
    rows, end = [], start
    with open(path, 'rb') as f:
        f.seek(start)
        while True:
            line = f.readline(MAX_LINE)
            if not line:
                break
            if not line.endswith(b'\n'):
                break  # partial last line: read it next time
            end += len(line)
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict):
                rows.append(r)
    return rows, end


def _tool_name(payload):
    n = payload.get('name') or ''
    return n.split('.')[-1].split('/')[-1]


def scan_rollouts(runtime, cursor):
    out = {'files': 0, 'newRows': 0, 'compacted': 0, 'contextCompactedEvents': 0, 'contextCompactionItems': 0,
           'remoteCompactionItems': 0, 'tokenBudgetToolCalls': {}, 'threads': []}
    base = Path(runtime) / 'codex'
    files = []
    for sub in ('sessions', 'archived_sessions'):
        d = base / sub
        if d.is_dir():
            files += sorted(d.glob('**/*.jsonl'))[:MAX_FILES]
    for f in files[:MAX_FILES]:
        key = str(f.relative_to(base))
        start = cursor.offsets.get(key, 0)
        try:
            size = f.stat().st_size
        except OSError:
            continue
        if size < start:  # file replaced: read from the start again
            start = 0
        rows, end = _rows_from(f, start)
        cursor.offsets[key] = end
        out['files'] += 1
        out['newRows'] += len(rows)
        m = re.search(r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl$', f.name)
        if m and m.group(1) not in out['threads']:
            out['threads'].append(m.group(1))
        for r in rows:
            t, p = r.get('type'), r.get('payload') if isinstance(r.get('payload'), dict) else {}
            if t == 'compacted':
                out['compacted'] += 1
            elif t == 'event_msg' and p.get('type') == 'context_compacted':
                out['contextCompactedEvents'] += 1
            elif t == 'event_msg' and p.get('type') == 'item_completed' and \
                    ((p.get('item') or {}).get('type') or '') in ('ContextCompaction', 'context_compaction'):
                out['contextCompactionItems'] += 1
            elif t == 'response_item':
                pt = p.get('type')
                if pt == 'compaction':
                    out['remoteCompactionItems'] += 1
                elif pt in ('function_call', 'custom_tool_call') and _tool_name(p) in TOKEN_BUDGET_TOOLS:
                    n = _tool_name(p)
                    out['tokenBudgetToolCalls'][n] = out['tokenBudgetToolCalls'].get(n, 0) + 1
    return out


def _jsonl(path):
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


def scan_traces(call_dirs):
    out = {'compactionItems': 0, 'compactionItemTypes': [], 'compactionWarnings': 0, 'contextMessages': []}
    for d in call_dirs:
        for r in _jsonl(Path(d) / 'trace.jsonl'):
            t = r.get('type')
            item = r.get('item') if isinstance(r.get('item'), dict) else {}
            it = item.get('type') or ''
            if t == 'item.completed' and 'compact' in it:
                out['compactionItems'] += 1
                if it not in out['compactionItemTypes']:
                    out['compactionItemTypes'].append(it)
            msg = ''
            if t == 'error':
                msg = r.get('message') or ''
            elif t == 'turn.failed':
                msg = json.dumps(r.get('error'))
            elif t == 'item.completed' and it == 'error':
                msg = item.get('message') or ''
                if 'multiple compactions' in msg:
                    out['compactionWarnings'] += 1
                    continue
            if msg and CONTEXT_FULL.search(msg) and len(out['contextMessages']) < 10:
                out['contextMessages'].append(msg[:300])
    return out


def scan_relays(call_dirs):
    out = {'compactPathRejected': 0, 'compactPaths': [], 'tokenBudgetToolsDeclared': False,
           'inputItemDrops': 0, 'requests': 0}
    for d in call_dirs:
        rows = _jsonl(Path(d) / 'relay' / 'relay.jsonl')
        last = {}
        for r in rows:
            path = r.get('path') or ''
            if r.get('event') == 'request':
                out['requests'] += 1
                names = [str(n).split('/')[-1].split('.')[-1] for n in (r.get('tool_names') or [])]
                if any(n in TOKEN_BUDGET_TOOLS for n in names):
                    out['tokenBudgetToolsDeclared'] = True
                s = (r.get('session_headers') or {}).get('session-id')
                n = r.get('input_items')
                if isinstance(n, int):
                    if s in last and n < last[s]:
                        out['inputItemDrops'] += 1
                    last[s] = n
            elif 'compact' in path and r.get('status') == 404:
                out['compactPathRejected'] += 1
                if path not in out['compactPaths']:
                    out['compactPaths'].append(path)
    return out


def summarize(roll, trace, relay):
    """count: compactions installed according to the rollout ('compacted' rows); when the rollout
    has none, the context_compacted events; when neither, the trace items. how: which routes
    left a trace. occurred: any count, or a refused compaction path."""
    count = (roll['compacted'] or roll['contextCompactionItems'] or roll['contextCompactedEvents']
             or trace['compactionWarnings'] or trace['compactionItems'])
    how = []
    if roll['remoteCompactionItems']:
        how.append('remote_compaction_item')
    if roll['compacted'] and not roll['remoteCompactionItems']:
        how.append('compacted_history (model summary via /v1/responses, request_kind compaction, as in the probe)')
    if roll['tokenBudgetToolCalls']:
        how.append('token_budget_tools:' + ','.join(sorted(roll['tokenBudgetToolCalls'])))
    if relay['compactPathRejected']:
        how.append('remote_compaction_path_refused_by_relay')
    if trace['compactionItems']:
        how.append('trace_compaction_items')
    return {'occurred': bool(count) or bool(roll['tokenBudgetToolCalls']) or bool(relay['compactPathRejected']),
            'count': count, 'how': how,
            'contextWindowMessages': trace['contextMessages'],
            'sources': {'rollout': {k: v for k, v in roll.items() if k != 'threads'},
                        'rolloutThreads': roll['threads'], 'trace': trace, 'relay': relay},
            'provisional': 'row shapes inferred from the Codex 0.156.1 binary, not yet seen in a real compaction; '
                           'a dry run cannot trigger compaction'}


def round_record(runtime, cursor, call_dirs):
    return summarize(scan_rollouts(runtime, cursor), scan_traces(call_dirs), scan_relays(call_dirs))


def step_record(round_records):
    rs = [r for r in round_records if r]
    return {'occurred': any(r['occurred'] for r in rs), 'count': sum(r['count'] for r in rs),
            'how': sorted({h for r in rs for h in r['how']}),
            'roundsWithCompaction': [i + 1 for i, r in enumerate(rs) if r['occurred']],
            'provisional': rs[0]['provisional'] if rs else None}


WARNING_MARK = 'multiple compactions'


class LiveCounter:
    """v3-12: compactions of ONE running call, read from its trace.jsonl while it runs (codex exec
    --json prints one error item with the "Heads up: Long threads and multiple compactions ..."
    warning per compaction; seen in the offline probe of pipeline-v2, c10). Incremental: keeps the
    byte offset, reads only complete new lines, at most MAX_POLL_BYTES per poll. The trace is the
    CLI's stdout captured by the host; a command's output appears inside a command_execution item,
    not as an error item, so the subject cannot add to this count by printing the text."""
    MAX_POLL_BYTES = 64 * 1024 * 1024

    def __init__(self, trace_path):
        self.path = Path(trace_path)
        self.offset = 0
        self.count = 0

    def poll(self):
        try:
            with open(self.path, 'rb') as f:
                f.seek(self.offset)
                chunk = f.read(self.MAX_POLL_BYTES)
        except OSError:
            return self.count
        end = chunk.rfind(b'\n')
        if end < 0:
            return self.count
        for line in chunk[:end + 1].splitlines():
            if WARNING_MARK.encode() not in line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            item = r.get('item') if isinstance(r.get('item'), dict) else {}
            if r.get('type') == 'item.completed' and item.get('type') == 'error' and WARNING_MARK in (item.get('message') or ''):
                self.count += 1
        self.offset += end + 1
        return self.count
