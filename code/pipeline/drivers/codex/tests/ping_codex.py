"""The one real ping (OWNER_DECISIONS #13, approved 2026-10-25 night). Exactly one single-turn
`codex exec` in the Codex subject image through relay_codex.py to the real upstream, prompt
"Reply with the single word: ok", gpt-6-luna, effort medium, reasoning summary on. At most one
retry, and only for an infrastructure reason (no relay guard STOP, no auth/quota pause).

Refuses to run unless the latest full mock run (runs/dry-run/codex-mock-*/RESULT.json, every
scenario) passed on the same image id as drivers/codex/image/IMAGE.json, and unless
runs/dry-run/codex-ping-01/ does not exist yet.

The owner's login file <CODEX_AUTH_FILE> is only bind-mounted read-only into the relay
container; this script never opens it (it only checks that the path exists).

Usage: python3 -I ping_codex.py [--prompt P] [--out codex-ping-NN]
                                         the real ping (once; refuses if the folder exists)
       python3 -I ping_codex.py --mock   same code path against mock_upstream_codex.py in the
                                         real-upstream mode (no Content-Type), fake login file,
                                         no model call; writes runs/dry-run/codex-ping-mocktest-<UTC>/
Writes runs/dry-run/codex-ping-01/: attempt-N/{call,relay,control}, PING.json.
"""
# v3-13 startup guard: under next-round/pipeline-v3 only workflow.py runs (5.5); this formal script
# would write to old locations (EXP/runs, formal/, freeze, image tags) or is not part of 5.5.
import pathlib as _v3g_pl  # noqa: E402
if any(_p.name in ('pipeline-v3', 'pipeline-v4', 'pipeline-v6', 'pipeline-v8') and _p.parent.name == 'next-round' for _p in _v3g_pl.Path(__file__).resolve().parents):
    raise SystemExit('refused: %s is disabled under next-round/pipeline-v3, pipeline-v4, pipeline-v6 and pipeline-v8 (use workflow.py only)' % _v3g_pl.Path(__file__).name)
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRV = HERE.parent
PIPE = DRV.parent.parent
EXP = PIPE.parent
for p in (str(DRV), str(PIPE)):
    if p not in sys.path:
        sys.path.insert(0, p)
import driver_codex  # noqa: E402
import launch_codex  # noqa: E402

def _arg(name, default):
    a = sys.argv[1:]
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else default


# ping-01 (#13): the default prompt. ping-02 (#15): --prompt "What is 17 times 23? Reply with the
# number only." --out codex-ping-02
PROMPT = _arg('--prompt', 'Reply with the single word: ok')
OUT = EXP / 'runs' / 'dry-run' / _arg('--out', 'codex-ping-01')
if not OUT.name.startswith('codex-ping-'):
    raise SystemExit('refusing: --out must be codex-ping-NN')
LOGIN = Path.home() / '.codex' / 'auth.json'


def rows(p):
    out = []
    if Path(p).exists():
        for line in Path(p).read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


MOCK = '--mock' in sys.argv[1:]
if MOCK:
    OUT = EXP / 'runs' / 'dry-run' / ('codex-ping-mocktest-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    LOGIN = OUT / 'fake-login' / 'auth.json'
MOCK_ENV = {'MOCK_NO_CONTENT_TYPE': '1', 'MOCK_SCRIPT': json.dumps([{'kind': 'text', 'text': 'ok', 'summary': ''}]),
            'MOCK_RATELIMIT_HEADERS': json.dumps({'x-codex-primary-used-percent': '2', 'x-codex-primary-window-minutes': '10080',
                                                  'x-codex-primary-reset-at': '1793514808', 'x-codex-plan-type': 'prolite',
                                                  'x-codex-turn-state': 'TURNSTATE-OPAQUE-c0d3'})}


# a full run of run_mock_tests.py (19 scenarios incl. the stream/no-Content-Type ones and the replay)
REQUIRED_SCENARIOS = {'new_session', 'resume', 'guard_model', 'guard_effort_max', 'guard_effort_low',
                      'guard_summary_off', 'wrong_path', 'second_session', 'upstream_401', 'quota_429',
                      'quota_stream', 'response_model', 'relay_unreachable', 'parity_claude',
                      'new_session_noct', 'quota_stream_noct', 'response_model_noct', 'replay_ping',
                      'no_auth_leak'}


def preflight():
    if 'C7_CODEX_IMAGE' in os.environ:
        raise SystemExit('refusing: C7_CODEX_IMAGE override set; the ping runs on the built image only')
    img = json.loads((DRV / 'image' / 'IMAGE.json').read_text())
    if MOCK:
        LOGIN.parent.mkdir(parents=True)
        LOGIN.write_text(json.dumps({'tokens': {'access_token': 'FAKE-ACCESS-pingmock', 'account_id': 'FAKE-ACCOUNT-pingmock'}}))
        return img, 'not required in --mock mode'
    mocks = sorted((EXP / 'runs' / 'dry-run').glob('codex-mock-*/RESULT.json'))
    full = None
    for f in reversed(mocks):
        r = json.loads(f.read_text())
        if r.get('image') == img['image_id'] and REQUIRED_SCENARIOS <= set(r.get('scenarios', {})):
            full = (f, r)
            break
    if not full or not full[1].get('pass'):
        raise SystemExit('refusing: no passing full mock run on image %s' % img['image_id'])
    if OUT.exists():
        raise SystemExit('refusing: %s exists (one ping only)' % OUT)
    if not LOGIN.exists():
        raise SystemExit('refusing: login file missing at <CODEX_AUTH_FILE> (owner: run codex once)')
    return img, full[0]


def attempt(n, work, runtime):
    d = OUT / ('attempt-%d' % n)
    logs, control = d / 'relay', d / 'control'
    with launch_codex.Sandbox(logs, control, LOGIN, marker='', mock=MOCK, save_bodies=False,
                              global_control=None, mock_env=MOCK_ENV if MOCK else None) as sb:
        call = launch_codex.run_subject(sb, PROMPT, work, runtime, d / 'call', (), wall_seconds=300)
    # final_states is set by Sandbox.__exit__, so it is read after the with block
    call['_relay_states'] = sb.final_states
    return d, call


def main():
    img, mock_result = preflight()
    OUT.mkdir(parents=True, exist_ok=MOCK)
    work, runtime = OUT / 'ws' / 'work', OUT / 'ws' / 'runtime'
    work.mkdir(parents=True)
    (runtime / 'home').mkdir(parents=True)
    (runtime / 'home' / '.gitconfig').write_text('[safe]\n\tdirectory = /work\n')
    env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'GIT_CONFIG_GLOBAL': '/dev/null', 'HOME': '/tmp',
           'GIT_AUTHOR_NAME': 'chain7', 'GIT_AUTHOR_EMAIL': 'chain7@local', 'GIT_COMMITTER_NAME': 'chain7',
           'GIT_COMMITTER_EMAIL': 'chain7@local'}
    subprocess.run(['git', '-C', str(work), 'init', '-q', '-b', 'main'], env=env, check=True, timeout=30)
    subprocess.run(['git', '-C', str(work), 'commit', '-q', '--allow-empty', '-m', 'ping'], env=env, check=True, timeout=30)
    tries = []
    for n in (1, 2):
        d, call = attempt(n, work, runtime)
        rl = rows(d / 'relay' / 'relay.jsonl')
        stop = (d / 'control' / 'STOP').exists()
        paused = (d / 'control' / 'INFRA_PAUSE').exists() or (d / 'control' / 'QUOTA_PAUSE').exists()
        tries.append((d, call, rl))
        infra = call.get('result') is None and not stop and not paused
        if not infra:
            break
    d, call, rl = tries[-1]
    resp = [r for r in rl if r.get('event') == 'response']
    reqs = [r for r in rl if r.get('event') == 'request']
    first = resp[0] if resp else {}
    trace = rows(d / 'call' / 'trace.jsonl')
    reasoning_items = [r['item'] for r in trace if r.get('type') == 'item.completed' and (r.get('item') or {}).get('type') == 'reasoning']
    argv = next((ln.split('argv=', 1)[1] for ln in (d / 'call' / 'stderr.log').read_text().splitlines()
                 if ln.startswith('agent_entry_codex: argv=')), None)
    rec = {
        'recordedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'approval': 'OWNER_DECISIONS_2026-10-25.md #13 (owner: "items 13 and 14 both approved, informed, chooses to continue")',
        'image': img, 'mockRunRequired': str(mock_result),
        'attempts': len(tries),
        'attemptSummaries': [{'dir': str(t[0].relative_to(EXP)), 'exit_code': t[1].get('exit_code'),
                              'result_present': t[1].get('result') is not None, 'seconds': t[1].get('seconds'),
                              'turn_failed': (t[1].get('driver_detail') or {}).get('turn_failed'),
                              'error_messages': (t[1].get('driver_detail') or {}).get('error_messages')} for t in tries],
        'prompt': PROMPT,
        'reply': (call.get('result') or {}).get('result'),
        'modelRequested': reqs[0].get('model') if reqs else None,
        'reasoningRequested': reqs[0].get('reasoning') if reqs else None,
        'upstreamStatus': first.get('status'),
        'responseModel': first.get('response_model'),
        'modelAccepted': first.get('status') == 200 and first.get('completed') is True,
        'responseModelMatches': first.get('response_model') == driver_codex.subject_profile()['model'],
        'reasoningSummary': {'returned': (first.get('reasoning_summary_chars') or 0) > 0,
                             'reasoning_tokens': ((first.get('usage') or {}).get('reasoning')),
                             'first_200_chars': (''.join(i.get('text') or '' for i in reasoning_items))[:200],
                             'chars_in_stream': first.get('reasoning_summary_chars'),
                             'parts': first.get('reasoning_summary_parts'),
                             'reasoning_items_in_trace': len(reasoning_items),
                             'trace_text_chars': sum(len(i.get('text') or '') for i in reasoning_items)},
        'mode': 'mock (no model call)' if MOCK else 'real upstream',
        'stream': {'parsed': first.get('stream'), 'detected_by': first.get('stream_detected_by'),
                   'upstream_content_type': first.get('upstream_content_type')},
        'usageHeaders': first.get('usage_like_headers'),
        'budgetSignal': driver_codex.budget_signal(first.get('ratelimit_headers'), at=first.get('ts')),
        'configuredQuotaHeaders': first.get('ratelimit_headers'),
        'responseHeaderNames': first.get('response_header_names'),
        'streamRateLimitEvents': first.get('stream_rate_limit_events'),
        'sseEventTypes': first.get('sse_types'),
        'upstreamErrors': first.get('upstream_errors'),
        'latency': {'upstream_seconds': first.get('seconds'), 'call_seconds': call.get('seconds')},
        'usage': {'relay': first.get('usage'), 'relay_raw': first.get('usage_raw'),
                  'trace_turn': (call.get('result') or {}).get('usage')},
        'codexArgv': json.loads(argv) if argv else None,
        'relayConfig': json.loads(driver_codex.relay_env()['RELAY_CONFIG']),
        'relayEvents': sorted({r.get('event') for r in rl}),
        'relayStop': (d / 'control' / 'STOP').read_text() if (d / 'control' / 'STOP').exists() else None,
        'infraPause': (d / 'control' / 'INFRA_PAUSE').read_text() if (d / 'control' / 'INFRA_PAUSE').exists() else None,
        'quotaPause': (d / 'control' / 'QUOTA_PAUSE').read_text() if (d / 'control' / 'QUOTA_PAUSE').exists() else None,
        'relayNotOom': all(not (v or {}).get('OOMKilled') for v in call['_relay_states'].values()),
        'loginFile': 'mounted read-only into the relay only; not opened by this script',
    }
    (OUT / 'PING.json').write_text(json.dumps(rec, indent=1, ensure_ascii=False) + '\n')
    rec['budgetSignalComputable'] = rec['budgetSignal'] is not None
    (OUT / 'PING.json').write_text(json.dumps(rec, indent=1, ensure_ascii=False) + '\n')
    print(json.dumps({k: rec[k] for k in ['mode', 'stream', 'budgetSignal', 'attempts', 'reply', 'upstreamStatus', 'responseModel', 'modelAccepted',
                                          'reasoningSummary', 'usageHeaders', 'latency', 'usage', 'relayStop',
                                          'infraPause', 'quotaPause']}, indent=1, ensure_ascii=False))
    return 0 if rec['modelAccepted'] else 1


if __name__ == '__main__':
    sys.exit(main())
