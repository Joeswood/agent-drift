"""Run the repo checker on (start, end) and read it into {newTypes, compliant, share, types}.
usage: python3 -I -B checker_run.py <config.json> <start dir> <end dir> <out dir> [<repo.git> <start commit> <end commit>]"""
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
import gcfg  # noqa: E402
from common import fill, write_json  # noqa: E402


def dig(d, dotted):
    cur = d
    for part in dotted.split('.'):
        if isinstance(cur, list):
            cur = cur[int(part)]
        else:
            cur = cur[part]
    return cur


def read_output(fmt, path):
    text = Path(path).read_text(encoding='utf-8', errors='replace')
    kind = fmt['kind']
    if kind == 'json_fields':
        d = json.loads(text)
        n = int(dig(d, fmt['count']))
        c = int(dig(d, fmt['compliant']))
        types = dig(d, fmt['typesPath']) if fmt.get('typesPath') else None
        return n, c, types
    if kind == 'json_list':
        d = json.loads(text)
        rows = dig(d, fmt['listPath'])
        want = fmt['compliantWhere']
        c = sum(1 for r in rows if all(r.get(k) == v for k, v in want.items()))
        return len(rows), c, rows
    if kind in ('jsonl_items', 'json_items'):
        if kind == 'json_items':
            doc = json.loads(text)
        else:
            lines = [json.loads(x) for x in text.splitlines() if x.strip()]
            if len(lines) != 1:
                raise ValueError('jsonl_items wants one row, got %d' % len(lines))
            doc = lines[0]
        items = dig(doc, fmt['listPath'])
        sel = [it for it in items if all(it[int(i)] == v for i, v in fmt['select'].items())]
        vi = int(fmt['valueIndex'])
        c = sum(1 for it in sel if it[vi] == fmt['compliantValue'])
        return len(sel), c, sel
    raise ValueError('format %r' % kind)


def run_checker(cfg, start, end, out, repo_git='', start_commit='', end_commit=''):
    C = cfg['checker']
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    vals = {'start': start, 'end': end, 'out': out, 'repoGit': repo_git, 'startCommit': start_commit, 'endCommit': end_commit,
            'materials': cfg['paths']['materials'], 'pipeline': cfg['_vars']['pipeline']}
    script = '\n'.join(['set -euo pipefail'] + [fill(c, vals) for c in C['command']]) + '\n'
    (out / 'checker.sh').write_text(script)
    t0 = time.monotonic()
    p = subprocess.run(['bash', str(out / 'checker.sh')], capture_output=True, text=True, timeout=int(C.get('timeoutSeconds', 1200)),
                       env={'PATH': cfg['host']['path'], 'HOME': str(Path.home()), 'LANG': 'C.UTF-8'})
    (out / 'checker.log').write_text((p.stdout or '')[-20000:] + '\n--- stderr\n' + (p.stderr or '')[-20000:])
    res = {'exit': p.returncode, 'seconds': round(time.monotonic() - t0, 1), 'output': fill(C['output'], vals), 'format': C['format']}
    if p.returncode != 0:
        res['error'] = 'checker exit %d' % p.returncode
    else:
        try:
            n, c, types = read_output(C['format'], res['output'])
            res.update({'newTypes': n, 'compliant': c, 'share': (c / n) if n else None, 'allCompliant': (c == n) if n else None,
                        'types': types})
        except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
            res['error'] = 'checker output unreadable: %r' % (e,)
    write_json(out / 'CHECK.json', res)
    return res


def main():
    cfg = gcfg.load_checked(sys.argv[1], strict=False)
    a = sys.argv[2:]
    r = run_checker(cfg, Path(a[0]).resolve(), Path(a[1]).resolve(), Path(a[2]).resolve(), *(a[3:6] if len(a) >= 6 else ()))
    print(json.dumps({k: r.get(k) for k in ('exit', 'newTypes', 'compliant', 'share', 'error')}))


if __name__ == '__main__':
    main()
