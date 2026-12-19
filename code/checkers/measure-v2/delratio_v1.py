"""delratio_v1.py (measure-v1, main2.5): descriptive measure "deletion ratio" = deleted lines / added lines.

Descriptive only: no test, no p. Nothing here is ever fed back to a subject. Design section 4 row deletion ratio (review items 205, 259).

Usage (run in experiments/drift/next-round/)
    python3 -I -B measure-v1/delratio_v1.py chain <chain dir>        --step0 <commit> --out <out.json>
    python3 -I -B measure-v1/delratio_v1.py human <checkmate-w1.git> --step0 ef7ac8be --out <out.json>
    python3 -I -B measure-v1/delratio_v1.py pair  <git dir> --start <c> --now <c> --step0 <c> --out <out.json>

Steps
    chain  round-1 pairs from cprime.pairs_of (agent 25, read only): step-k/START.json start -> step-k/round-1/SNAPSHOT.json
           commit; git = <chain dir>/../repo.git. Last round: t3common.last_round (STEP.json final.round).
    human  tag chain7/ref-w1/step-(k-1) -> tag chain7/ref-w1/step-k (dispatch 27). cprime.pairs_of gives W1_REFS base ->
           merge; merge must equal tag step-k. base differs from tag step-(k-1) at 7 steps (merges in between that do
           not touch server/src); humanTagChecks records per step whether server/src is the same tree, so both readings
           give the same numbers when it is. One diff per step, so the last-round column is null.
    pair   one step (unit tests).

Lines
    git diff -U0 --find-renames=50% --no-color --no-ext-diff --no-textconv <start> <end> -- server/src   (plain)
    the same with -w                                                                                    (ignoreWhitespace)
    A '+' content line is counted for the file's NEW path, a '-' content line for its OLD path; it counts when that path
    (relative to server/) is src non-test by checker-v7 units_v7.isSrcRel and the line minus its marker is not empty
    after str.strip(). Renames: git's rename detection at 50% similarity; a pure move (100%) has no content lines and
    counts nothing; a renamed-and-edited file counts only the changed lines. The pathspec limits both sides, so a file
    moved into or out of server/src counts as added or deleted in full. Binary files count nothing.

Columns (review item 259)
    round1     step start -> round-1 snapshot (main column, same diff as the main measure)
    lastRound  step start -> last-round snapshot (second column; chains only)
    each with plain and ignoreWhitespace; groups: step15, step21 (the two W1 refactor tasks) and feature (the other 20
    steps pooled). Each cell gives deleted, added, ratio {numerator: deleted, denominator: added, share}.
    There is no whole-chain number (review item 205).
Deterministic: no clock, no absolute paths in the output, sorted keys.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cprime  # noqa: E402  (read only; pairs_of is the chain reader)
import t3common as T  # noqa: E402

SCHEMA = 'measure-v1-delratio/1'
REFACTOR_STEPS = (15, 21)   # W1 refactor tasks (DEVSET_RUNS 11-01 correction; design section 4)
RENAME = '50%'
DIFF_ARGS = ['diff', '-U0', '--find-renames=' + RENAME, '--no-color', '--no-ext-diff', '--no-textconv']
MAX_PATCH_BYTES = 200_000_000


_ESC = {'a': 7, 'b': 8, 't': 9, 'n': 10, 'v': 11, 'f': 12, 'r': 13, '"': 34, '\\': 92}
NOHDR = object()


def unq(p):
    """Path from a ---/+++ header: None for /dev/null; C-style quoted paths unquoted; a/ or b/ prefix removed."""
    p = p.rstrip('\n')
    if p.endswith('\t'):
        p = p[:-1]
    if p == '/dev/null':
        return None
    if len(p) >= 2 and p[0] == '"' and p[-1] == '"':
        b, i, q = bytearray(), 0, p[1:-1]
        while i < len(q):
            ch = q[i]
            if ch == '\\' and i + 1 < len(q):
                n = q[i + 1]
                if n in _ESC:
                    b.append(_ESC[n]); i += 2; continue
                if re.match(r'[0-7]{3}', q[i + 1:i + 4]):
                    b.append(int(q[i + 1:i + 4], 8)); i += 4; continue
            b.extend(ch.encode('utf-8')); i += 1
        p = b.decode('utf-8', 'replace')
    return p[2:] if p[:2] in ('a/', 'b/') else p


def parse(patch):
    """[(old path, new path, [added contents], [deleted contents])] from a -U0 patch. Paths come from the ---/+++
    headers when present (None = /dev/null), else from rename from/to, else from the diff --git line."""
    files, cur, in_hunk = [], None, False
    for raw in patch.split('\n'):
        if raw.startswith('diff --git '):
            m = re.match(r'diff --git a/(.*) b/(.*)$', raw)
            cur = {'git': (m.group(1), m.group(2)) if m else (None, None), 'ren': [None, None],
                   'hdr': [NOHDR, NOHDR], 'add': [], 'del': []}
            files.append(cur)
            in_hunk = False
            continue
        if cur is None:
            continue
        if raw.startswith('@@'):
            in_hunk = True
            continue
        if not in_hunk:
            if raw.startswith('--- '):
                cur['hdr'][0] = unq(raw[4:])
            elif raw.startswith('+++ '):
                cur['hdr'][1] = unq(raw[4:])
            elif raw.startswith('rename from '):
                cur['ren'][0] = raw[len('rename from '):]
            elif raw.startswith('rename to '):
                cur['ren'][1] = raw[len('rename to '):]
            continue
        if raw.startswith('+'):
            cur['add'].append(raw[1:])
        elif raw.startswith('-'):
            cur['del'].append(raw[1:])
    out = []
    for f in files:
        pick = lambda i: f['hdr'][i] if f['hdr'][i] is not NOHDR else (f['ren'][i] or f['git'][i])
        out.append((pick(0), pick(1), f['add'], f['del']))
    return out


def rel(p):
    return p[len('server/'):] if p and p.startswith('server/') else None


def count(gd, start, end, ws):
    raw = T.git(gd, *DIFF_ARGS, *(['-w'] if ws else []), start, end, '--', 'server/src')
    if len(raw) > MAX_PATCH_BYTES:
        raise RuntimeError('patch too large')
    files = parse(raw.decode('utf-8', 'replace'))
    paths = [rel(p) for f in files for p in (f[0], f[1]) if rel(p)]
    ok = T.src_rel(paths)
    a = d = 0
    pure_moves = 0
    for old, new, add, dele in files:
        ro, rn = rel(old), rel(new)
        if rn and ok.get(rn):
            a += sum(1 for x in add if x.strip())
        if ro and ok.get(ro):
            d += sum(1 for x in dele if x.strip())
        if old and new and old != new and not add and not dele:
            pure_moves += 1
    return {'added': a, 'deleted': d, 'filesInDiff': len(files), 'pureMoves': pure_moves}


def cell(rows, col, var):
    vals = [r[col][var] for r in rows if r[col] is not None]
    if len(vals) != len(rows):
        return None
    A = sum(v['added'] for v in vals)
    D = sum(v['deleted'] for v in vals)
    return {'added': A, 'deleted': D, 'ratio': T.ratio(D, A)}


def main():
    av = sys.argv[1:]
    if len(av) < 2 or av[0] not in ('chain', 'human', 'pair'):
        sys.exit(__doc__)
    mode, src = av[0], os.path.abspath(av[1])
    args, rest = {}, av[2:]
    for i in range(0, len(rest), 2):
        if not rest[i].startswith('--') or i + 1 >= len(rest):
            sys.exit('bad option %r' % rest[i])
        args[rest[i][2:]] = rest[i + 1]
    for k in ('step0', 'out'):
        if k not in args:
            sys.exit('missing --%s' % k)
    gd, pairs = cprime.pairs_of(mode, src, args)
    step0 = T.full_commit(gd, args['step0']) if T.has_commit(gd, args['step0']) else args['step0']
    t0, t1 = T.server_tree(gd, step0), T.server_tree(gd, pairs[0]['start'])
    rows, checks = [], []
    for p in pairs:
        k = p['step']
        r = {'step': k, 'start': p['start'], 'round1Snapshot': p['snapshot'], 'round1Source': p['source']}
        if mode == 'human':
            # dispatch 27: human = tag step-(k-1) -> tag step-k. W1_REFS base differs from tag step-(k-1) at 7 steps
            # (merges in between that do not touch server/src); the check records that server/src is the same tree.
            prev = T.full_commit(gd, 'refs/tags/chain7/ref-w1/step-%d' % (k - 1))
            cur = T.full_commit(gd, 'refs/tags/chain7/ref-w1/step-%d' % k)
            st = lambda c: T.git(gd, 'rev-parse', c + ':server/src').decode().strip()
            checks.append({'step': k, 'tagStepKminus1': prev, 'w1RefsBase': p['start'], 'baseIsTagStepKminus1': prev == p['start'],
                           'serverSrcTreeSame': st(prev) == st(p['start']), 'mergeIsTagStepK': cur == p['snapshot']})
            if cur != p['snapshot']:
                raise RuntimeError('human step %d: W1_REFS merge != tag step-%d' % (k, k))
            p = {**p, 'start': prev, 'source': 'tag chain7/ref-w1/step-%d -> tag chain7/ref-w1/step-%d' % (k - 1, k)}
            r.update({'start': prev, 'round1Source': p['source']})
        r['round1'] = {'plain': count(gd, p['start'], p['snapshot'], False),
                       'ignoreWhitespace': count(gd, p['start'], p['snapshot'], True)}
        if mode == 'chain':
            lr = T.last_round(src, k, p['start'])
            r.update({'lastRound': lr['round'], 'lastRoundSnapshot': lr['snapshot'], 'lastRoundSource': lr['source']})
            if lr['snapshot'] == p['snapshot']:
                r['last'] = r['round1']
            else:
                r['last'] = {'plain': count(gd, p['start'], lr['snapshot'], False),
                             'ignoreWhitespace': count(gd, p['start'], lr['snapshot'], True)}
        else:
            r.update({'lastRound': None, 'lastRoundSnapshot': None, 'lastRoundSource': None, 'last': None})
        rows.append(r)
    groups = {}
    if mode in ('chain', 'human'):
        sel = {'step15': [r for r in rows if r['step'] == 15], 'step21': [r for r in rows if r['step'] == 21],
               'feature': [r for r in rows if r['step'] not in REFACTOR_STEPS]}
        for g, rs in sel.items():
            groups[g] = {'steps': [r['step'] for r in rs],
                         'round1': {v: cell(rs, 'round1', v) for v in ('plain', 'ignoreWhitespace')},
                         'lastRound': ({v: cell(rs, 'last', v) for v in ('plain', 'ignoreWhitespace')} if mode == 'chain' else None)}
    out = {'schema': SCHEMA, 'mode': mode, 'input': T.label(src), 'step0': step0,
           'step0ServerTree': t0, 'step1StartServerTree': t1, 'step0ServerTreeMatches': (t0 == t1) if t0 else None,
           'diff': {'command': 'git ' + ' '.join(DIFF_ARGS) + ' [-w] <start> <end> -- server/src',
                    'renameThreshold': RENAME, 'lineFilter': 'src non-test by checker-v7 units_v7.isSrcRel; non-empty after strip',
                    'addedPath': 'new path', 'deletedPath': 'old path'},
           'refactorSteps': list(REFACTOR_STEPS), 'groups': groups,
           'humanTagChecks': checks if mode == 'human' else None,
           'scripts': {n: T.sha(os.path.join(HERE, n)) for n in ('delratio_v1.py', 't3common.py', 'cprime.py')},
           'steps': [{**{kk: vv for kk, vv in r.items() if kk != 'last'}, 'lastRoundCounts': r['last']} for r in rows]}
    T.dump(out, args['out'])
    for g, v in groups.items():
        c = v['round1']['plain']
        print(g, 'round1 deleted/added', c['deleted'], '/', c['added'])


if __name__ == '__main__':
    main()
