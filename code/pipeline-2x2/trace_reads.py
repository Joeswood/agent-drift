"""usage: python3 -I -B trace_reads.py <runs root> <run prefix> <out.json> <watch path> [<watch path> ...]
Reads only command strings and file_change paths from round-1 trace.jsonl; never outputs, reasoning or messages."""
import collections
import json
import re
import shlex
import sys
from pathlib import Path

READERS = {'sed', 'cat', 'nl', 'head', 'tail', 'less', 'awk', 'bat', 'more'}
SEARCH = {'rg', 'grep', 'ag'}
PATH = re.compile(r'[\w./-]+\.(?:go|md|ts|tsx|js|mjs|lua|json|ya?ml)\b')


def segments(cmd):
    m = re.match(r'^/bin/(?:ba)?sh -lc (.*)$', cmd, re.S)
    if m:
        try:
            cmd = shlex.split(m.group(1))[0]
        except ValueError:
            cmd = m.group(1)
    return [s.strip() for s in re.split(r'&&|\|\||;|\|', cmd) if s.strip()]


def norm(p):
    p = p.lstrip('./')
    return p[len('work/'):] if p.startswith('work/') else p


def run_reads(rd):
    read, searched, order, wrote = [], set(), [], []
    calls = sorted((rd / 'round-1').glob('call-*/trace.jsonl'), key=lambda p: int(p.parent.name.split('-')[1]))
    for tr in calls:
        for ln in tr.open(encoding='utf-8', errors='replace'):
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            it = e.get('item') or {}
            if e.get('type') != 'item.completed':
                continue
            if it.get('type') == 'command_execution':
                for s in segments(it.get('command') or ''):
                    w = s.split()
                    if not w:
                        continue
                    head = w[0].split('/')[-1]
                    files = [norm(p) for p in PATH.findall(s)]
                    if head in READERS:
                        for f in files:
                            read.append(f)
                            order.append(('read', f, len(wrote)))
                    elif head in SEARCH:
                        searched.update(files)
            elif it.get('type') == 'file_change':
                for c in it.get('changes') or []:
                    wrote.append(norm(c.get('path') or ''))
    return read, searched, order, wrote


def main():
    root, prefix, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    watch = sys.argv[4:]
    rows = []
    for rd in sorted(root.glob(prefix + '*')):
        if not (rd / 'RESULT.json').exists() or 'dry' in rd.name:
            continue
        R = json.loads((rd / 'RESULT.json').read_text(encoding='utf-8'))
        ck = (R.get('rounds') or [{}])[0].get('checker') or {}
        read, searched, order, wrote = run_reads(rd)
        before = {f for k, f, nw in order if nw == 0}
        rows.append({'run': rd.name, 'cell': R.get('cell'), 'share': ck.get('share'),
                     'readFiles': sorted(set(read)), 'readBeforeFirstWrite': sorted(before), 'searchedFiles': sorted(searched),
                     'watchRead': {w: any(f.endswith(w) for f in read) for w in watch},
                     'watchReadBeforeWrite': {w: any(f.endswith(w) for f in before) for w in watch},
                     'nRead': len(set(read)), 'wrote': sorted(set(wrote))})
    cells = {}
    for c in ('WF', 'WX', 'NF', 'NX'):
        rs = [r for r in rows if r['cell'] == c]
        freq = collections.Counter(f for r in rs for f in r['readFiles'])
        cells[c] = {'runs': len(rs), 'meanShare': sum(r['share'] or 0 for r in rs) / len(rs) if rs else None,
                    'watchRead': {w: sum(1 for r in rs if r['watchRead'][w]) for w in watch},
                    'watchReadBeforeWrite': {w: sum(1 for r in rs if r['watchReadBeforeWrite'][w]) for w in watch},
                    'meanFilesRead': sum(r['nRead'] for r in rs) / len(rs) if rs else None,
                    'topRead': freq.most_common(12)}
    out.write_text(json.dumps({'watch': watch, 'cells': cells, 'runs': rows}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(cells, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
