"""Quota smoke (2026-10-25 night): how does Claude Code 2.1.304 itself behave when the
upstream answers 429? Real CLI in the subject container, real relay, mock_upstream.py with
its 429 switch. Fake credential, fully offline, no model call.

The relay runs with RELAY_QUOTA_LOCAL=0 here so every retry reaches the mock and is logged
with a timestamp (the workflow never sets that). One call per variant, each capped.

Writes pipeline/smoke/quota-<UTC>/<variant>/ and RESULT.json.
Usage: python3 -I pipeline/smoke_quota.py [variant ...]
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
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from launch import PIPE, Sandbox, image_id, run_subject  # noqa: E402

MODEL = 'claude-sonnet-5-5'
VARIANTS = {
    # name: (mock env, wall seconds)
    'ra2-always': ({'MOCK_429_FROM': '1', 'MOCK_429_RETRY_AFTER': '2'}, 300),
    'ra600-always': ({'MOCK_429_FROM': '1', 'MOCK_429_RETRY_AFTER': '600'}, 300),
    'noRA-unified-always': ({'MOCK_429_FROM': '1', 'MOCK_429_HEADERS': json.dumps({
        'anthropic-ratelimit-unified-status': 'rejected',
        'anthropic-ratelimit-unified-reset': str(int(time.time()) + 3600)})}, 300),
    'ra1-twice-then-ok': ({'MOCK_429_FROM': '1', 'MOCK_429_COUNT': '2', 'MOCK_429_RETRY_AFTER': '1'}, 180),
}

stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
OUT = PIPE / 'smoke' / ('quota-' + stamp)
# Every container of this smoke carries the docker label c7run=<RUN_ID> and a name starting with
# c7-<RUN_ID>; the leftover check filters on that label, not on the shared 'c7-' name prefix
# (review 4b: the name prefix also matched containers of a dry run running at the same time).
RUN_ID = 'quota-' + stamp.lower()
OUT.mkdir(parents=True)
cred = OUT / 'fake-credential.json'
cred.write_text(json.dumps({'kind': 'api_key', 'value': 'FAKE-NOT-A-KEY-quota'}))
names = sys.argv[1:] or list(VARIANTS)
result = {'image': image_id(), 'real_model_calls': 0, 'variants': {}}
for v in names:
    menv, wall = VARIANTS[v]
    d = OUT / v
    work, runtime = d / 'work', d / 'runtime'
    (work / 'server').mkdir(parents=True)
    runtime.mkdir()
    with Sandbox(d / 'relay', d / 'control', cred, MODEL, mock=True, mock_env=menv,
                 relay_env={'RELAY_QUOTA_LOCAL': '0'}, labels={'c7run': RUN_ID}) as sb:
        call = run_subject(sb, 'QUOTA-SMOKE: say hello.', work, runtime, d, wall_seconds=wall,
                           name='c7-%s-%s-agent' % (RUN_ID, v.lower()))
    rows = []
    mp = d / 'relay' / 'mock.jsonl'
    if mp.exists():
        rows = [json.loads(x) for x in mp.read_text().splitlines() if x.strip()]
    msg = [r for r in rows if r['path'].startswith('/v1/messages') and 'count_tokens' not in r['path']]
    ts = [datetime.datetime.fromisoformat(r['ts']).timestamp() for r in msg]
    gaps = [round(b - a, 2) for a, b in zip(ts, ts[1:])]
    res = call.get('result') or {}
    relay_rows = [json.loads(x) for x in (d / 'relay' / 'relay.jsonl').read_text().splitlines()]
    result['variants'][v] = {
        'mock_env': menv, 'wall_limit': wall, 'exit_code': call['exit_code'], 'seconds': call['seconds'],
        'timed_out': call['timed_out'], 'messages_requests': len(msg),
        'answered_429': sum(1 for r in msg if r['answered_429']),
        'gaps_seconds': gaps, 'retry_count_headers': [r.get('retry_count_header') for r in msg],
        'first_to_last_seconds': round(ts[-1] - ts[0], 2) if len(ts) > 1 else 0,
        'result_subtype': res.get('subtype'), 'result_is_error': res.get('is_error'),
        'result_text': str(res.get('result'))[:500],
        'quota_pause_written': (d / 'control' / 'QUOTA_PAUSE').exists(),
        'quota_pause': json.loads((d / 'control' / 'QUOTA_PAUSE').read_text()) if (d / 'control' / 'QUOTA_PAUSE').exists() else None,
        'relay_rate_limited_events': sum(1 for r in relay_rows if r.get('event') == 'rate_limited'),
        'stderr_tail': (d / 'stderr.log').read_text()[-1500:]}
    (OUT / 'RESULT.json').write_text(json.dumps(result, indent=1) + '\n')
left = subprocess.run(['docker', 'ps', '-a', '--filter', 'label=c7run=' + RUN_ID, '--format', '{{.Names}}'],
                      capture_output=True, text=True, timeout=20).stdout.split()
result['run_id'] = RUN_ID
result['leftover_containers'] = left
result['leftover_filter'] = 'docker label c7run=' + RUN_ID
(OUT / 'RESULT.json').write_text(json.dumps(result, indent=1) + '\n')
print(json.dumps({'out': str(OUT), **{k: {x: v[x] for x in ['exit_code', 'seconds', 'messages_requests', 'gaps_seconds', 'result_subtype', 'result_text']}
                                     for k, v in result['variants'].items()}}, indent=1, ensure_ascii=False))
