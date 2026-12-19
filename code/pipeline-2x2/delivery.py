"""Delivery check of round 1 (counts only, the request text is never printed): every ruleFile.deliveryKeys string appears
once in the first request when the cell writes the rule and 0 times when it does not; the model name appears; the task
bookkeeping first line does not; the relay saw only the configured Codex version.
usage: python3 -I -B delivery.py <config.json> <run dir>"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
import gcfg  # noqa: E402
from common import read_json  # noqa: E402


def strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, list):
        for x in v:
            yield from strings(x)
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings(x)


def count(texts, key):
    return sum(t.count(key) for t in texts)


def check(cfg, run_dir, cell):
    run_dir = Path(run_dir)
    rel = run_dir / 'round-1' / 'call-1' / 'relay'
    row = {'cell': cell}
    try:
        raw = (rel / 'first-request.json').read_text(encoding='utf-8', errors='replace')
        relay = (rel / 'relay.jsonl').read_text(encoding='utf-8', errors='replace')
    except OSError as e:
        return {**row, 'ok': False, 'error': repr(e)[:200]}
    try:
        texts = list(strings(json.loads(raw)))
    except ValueError:
        return {**row, 'ok': False, 'error': 'first request is not JSON'}
    want = 1 if cfg['cells'][cell]['rule'] else 0
    keys = {k: count(texts, k) for k in cfg['ruleFile']['deliveryKeys']}
    prof = cfg['_subject']['subjectProfiles']['codex']
    model = prof['model']
    ver = re.search(r'(\d+\.\d+\.\d+)', prof['cli']).group(1)
    markers = {m: count(texts, m) for m in cfg['task'].get('markers') or []}
    seen = sorted(set(re.findall(r'codex[_a-z-]*/(\d+\.\d+\.\d+)', relay)))
    row.update({'want': want, 'keys': keys, 'model': count(texts, model), 'markers': markers, 'codexVersionsInRelay': seen,
                'wantCodexVersion': ver})
    row['ok'] = (all(v == want for v in keys.values()) and row['model'] > 0 and not any(markers.values()) and seen == [ver])
    return row


def main():
    cfg = gcfg.load_checked(sys.argv[1], strict=False)
    run = Path(sys.argv[2])
    meta = read_json(run / 'RUN.json') or {}
    print(json.dumps(check(cfg, run, meta.get('cell')), ensure_ascii=False))


if __name__ == '__main__':
    main()
