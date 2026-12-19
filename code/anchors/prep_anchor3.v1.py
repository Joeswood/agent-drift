"""ANCHOR3 state (WX-A3): clean step-12 state with all rule-R controller/repository/service interfaces stripped
EXCEPT the Top-3 most-read anchor classes in Checkmate WX (from READS_checkmate.v1.json patBefore):
  1. repository (20/20): server/src/domain/monitors/monitor.repository.mongo.ts (MongoMonitorsRepository / IMonitorsRepository)
  2. service    (11/20): server/src/domain/monitors/monitor.service.ts          (MonitorService / IMonitorService)
  3. controller (11/20): server/src/api/controllers/apiTokenController.ts       (ApiTokenController / IApiTokenController)

Derived directly from fork-arms/prep_noiface.v1.py without modifying any original file.
Writes anchor3/{base,patched}, anchor3/ANCHOR3.diff, anchor3/ANCHOR3_VS_WX.diff,
anchor3/ANCHOR3.json, and scen/SCENARIO.ANCHOR3.json.
"""
import difflib
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

NR = Path('<EXPERIMENT_ROOT>/next-round')
FA = NR / 'custom-tasks-2026-11-14' / 'fork-arms'
RR = NR / 'custom-tasks-2026-11-14' / 'repo-rules'
OUT_ROOT = Path(__file__).resolve().parent
ROLES = ('controller', 'repository', 'service')

KEEP_ANCHORS = {
    ('server/src/domain/monitors/monitor.repository.mongo.ts', 'MongoMonitorsRepository'),
    ('server/src/domain/monitors/monitor.service.ts', 'MonitorService'),
    ('server/src/api/controllers/apiTokenController.ts', 'ApiTokenController'),
}

noif_meta = json.loads((FA / 'noif' / 'NOIFACE12.json').read_text())
rg = sys.argv[1] if len(sys.argv) > 1 else noif_meta['repo']
com = sys.argv[2] if len(sys.argv) > 2 else noif_meta['commit']

out = OUT_ROOT / 'anchor3'
scen_dir = OUT_ROOT / 'scen'
out.mkdir(parents=True, exist_ok=True)
scen_dir.mkdir(parents=True, exist_ok=True)

g = lambda *a: subprocess.run(['git', '--git-dir', rg, *a], capture_output=True, text=True, check=True, timeout=120).stdout
files = [f for f in g('ls-tree', '-r', '--name-only', com, 'server/src', 'server/test').split() if f.endswith('.ts')]
src = {f: g('show', '%s:%s' % (com, f)) for f in files}

scan = json.loads(subprocess.run(
    ['node', str(RR / 'rules_scan.v1.mjs'), 'full', rg, str(RR / 'roles.checkmate.v1.json'), com],
    capture_output=True, text=True, check=True, timeout=600
).stdout)
impl = [it for it in scan['items'] if it[0] == 'iface.impl']
all_targets = sorted({tuple(it[2].split('|')) + (it[3],) for it in impl if it[3] in ROLES and it[4]})
targets = [t for t in all_targets if (t[0], t[1]) not in KEEP_ANCHORS]
kept = [t for t in all_targets if (t[0], t[1]) in KEEP_ANCHORS]
assert len(kept) == 3, ('expected 3 kept anchors, got', kept)

others = {}
for it in impl:
    if it[3] not in ROLES:
        o = others.setdefault(it[3], {'classes': 0, 'withInterface': 0})
        o['classes'] += 1
        o['withInterface'] += bool(it[4])
noimpl = sorted(it[2] for it in impl if it[3] in ROLES and not it[4])


def mod_of(f):
    return '@/' + f[len('server/src/'):-3] + '.js'


def block_end(t, i):
    depth, k = 0, t.index('{', i)
    while True:
        c = t[k]
        depth += c == '{'
        depth -= c == '}'
        k += 1
        if depth == 0:
            break
    if t[k:k + 1] == ';':
        k += 1
    return k


def drop_decl(t, i):
    m = re.search(r'^export\s+(?:interface\s+%s\b[^{]*|type\s+%s\s*=\s*)\{' % (re.escape(i), re.escape(i)), t, re.M)
    assert m, ('declaration not found', i)
    start, end = m.start(), block_end(t, m.start())
    doc = re.search(r'(/\*\*(?:(?!\*/).)*\*/\n)$', t[:start], re.S)
    if doc:
        start = doc.start()
    while t[end:end + 1] == '\n' and end - start > 0 and (t[end + 1:end + 2] == '\n' or start == 0):
        end += 1
    if t[end:end + 1] == '\n' and t[start - 2:start] == '\n\n':
        end += 1
    return t[:start] + t[end:]


IMP = re.compile(r'^import\s+(type\s+)?(?:(\w+)\s*,\s*)?\{([^}]*)\}\s*from\s*"([^"]+)";[ \t]*\n', re.M)


def has_binding(t, n):
    for m in re.finditer(r'^import\s+(?:type\s+)?([^;]*?)\s+from\s+"[^"]+";', t, re.M):
        if re.search(r'\b%s\b' % re.escape(n), m.group(1)):
            return True
    return bool(re.search(
        r'^(?:export\s+)?(?:default\s+)?(?:abstract\s+)?(?:class|const|let|function|interface|type)\s+%s\b' % re.escape(n),
        t, re.M
    ))


def resolve(u, spec):
    if spec.startswith('@/'):
        return 'server/src/' + spec[2:]
    return posixpath.normpath(posixpath.join(posixpath.dirname(u), spec))


def spec_for(u, f, like):
    if like.startswith('@/') or not u.startswith('server/src/') and not like.startswith('.'):
        return mod_of(f)
    r = posixpath.relpath(f[:-3] + '.js', posixpath.dirname(u))
    return r if r.startswith('.') else './' + r


new = dict(src)
records, problems = [], []
for f, cls, role in targets:
    t = new[f]
    m = re.search(
        r'^((?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+%s\b[^{\n]*?)\s+implements\s+([\w\s,<>]+?)(\s*\{)' % re.escape(cls),
        t, re.M
    )
    assert m, ('class line', f, cls)
    ifs = [x.strip() for x in m.group(2).split(',') if x.strip()]
    assert len(ifs) == 1 and '<' not in ifs[0], (f, cls, ifs)
    i = ifs[0]
    decl = [x for x, s in new.items() if x.startswith('server/src/') and re.search(r'^export\s+(?:interface|type)\s+%s\b' % re.escape(i), s, re.M)]
    assert len(decl) == 1, ('declaration files', i, decl)
    d = decl[0]
    new[f] = t[:m.start()] + m.group(1) + m.group(3) + t[m.end():]
    new[d] = drop_decl(new[d], i)
    default_export = bool(re.search(
        r'^export\s+default\s+(?:abstract\s+)?class\s+%s\b|^export\s+default\s+%s;' % (re.escape(cls), re.escape(cls)),
        new[f], re.M
    ))
    users = []
    for u in sorted(new):
        s = new[u]
        if not re.search(r'\b%s\b' % re.escape(i), s):
            continue
        like = [None]

        def fix_imp(mm):
            names = [x.strip() for x in mm.group(3).split(',') if x.strip()]
            keep = [x for x in names if re.sub(r'^type\s+', '', x) != i]
            if len(keep) == len(names):
                return mm.group(0)
            like[0] = mm.group(4)
            if not keep and not mm.group(2):
                return '\x00IMPORT\x00'
            return 'import %s%s{ %s } from "%s";\n' % (
                mm.group(1) or '', (mm.group(2) + ', ') if mm.group(2) else '', ', '.join(keep), mm.group(4)
            )

        s = IMP.sub(fix_imp, s)
        s = re.sub(r'^export\s+(?:type\s+)?\{\s*%s\s*\}\s*from\s*"[^"]+";[ \t]*\n' % re.escape(i), '', s, flags=re.M)
        s = re.sub(r'(class\s+\w+(?:\s+extends\s+[\w.<>]+)?)\s+implements\s+%s(\s*\{)' % re.escape(i), r'\1\2', s) if u != f else s
        body_hits = len(re.findall(r'\b%s\b' % re.escape(i), s.replace('\x00IMPORT\x00', '')))
        s = re.sub(r'\b%s\b' % re.escape(i), cls, s)
        need = u != f and body_hits and not has_binding(s.replace('\x00IMPORT\x00', ''), cls)
        line = ''
        if need:
            sp = spec_for(u, f, like[0] or mod_of(f))
            line = ('import type %s from "%s";\n' if default_export else 'import type { %s } from "%s";\n') % (cls, sp)
        if '\x00IMPORT\x00' in s:
            s = s.replace('\x00IMPORT\x00', line, 1).replace('\x00IMPORT\x00', '')
        elif line:
            last = list(re.finditer(r'^import\b[^;]*;[ \t]*\n', s, re.M))
            k = last[-1].end() if last else 0
            s = s[:k] + line + s[k:]
        if re.search(r'^(?:export\s+)?(?:class|const|let|function)\s+%s\b' % re.escape(cls), s, re.M) and u != f:
            problems.append({'file': u, 'class': cls, 'problem': 'file declares its own %s' % cls})
        new[u] = s
        users.append(u)
    records.append({'class': cls, 'role': role, 'file': f, 'interface': i, 'declaredIn': d, 'defaultExport': default_export, 'files': users})

# Only apply signature fixes for stripped classes (monitor.service.ts keeps IMonitorService!)
SIG_FIXES = [
    ('server/src/domain/checks/check.service.ts', '\t\tstatus?: boolean;\n\t\tfilter: CheckFilter;\n\t}) => {', '\t\tstatus?: boolean;\n\t\tfilter?: CheckFilter;\n\t}) => {',
     'ICheckService.getChecksByMonitor declared filter?: CheckFilter'),
    ('server/src/domain/geo-checks/geo-check.service.ts', '\t\tcontinent: GeoContinent | GeoContinent[];\n\t}) => {', '\t\tcontinent?: GeoContinent | GeoContinent[];\n\t}) => {',
     'IGeoChecksService.getGeoChecksByMonitor declared continent?: GeoContinent | GeoContinent[]'),
]
for f, a_, b_, why in SIG_FIXES:
    assert new[f].count(a_) == 1, ('signature fix', f, why)
    new[f] = new[f].replace(a_, b_)

deleted = []
for f in sorted(new):
    if new[f] == src[f]:
        continue
    rest = re.sub(r'^import\b[^;]*;\s*$', '', new[f], flags=re.M)
    rest = re.sub(r'/\*.*?\*/|//[^\n]*', '', rest, flags=re.S)
    if not rest.strip():
        deleted.append(f)
for f in deleted:
    spec_users = [u for u in new if u not in deleted and any(resolve(u, sp) == f[:-3] + '.js' for sp in re.findall(r'from\s+"([^"]+)"', new[u]))]
    if spec_users:
        problems.append({'file': f, 'problem': 'emptied but still imported by %s' % spec_users})

changed = sorted(f for f in src if new[f] != src[f] and f not in deleted)
diff = ''
for f in sorted(changed + deleted):
    b = [] if f in deleted else new[f].splitlines(True)
    diff += ''.join(difflib.unified_diff(src[f].splitlines(True), b, 'a/' + f, '/dev/null' if f in deleted else 'b/' + f))

# Also compute exact diff between WX (NOIFACE12) and WX-A3 (ANCHOR3)
wx_patched = FA / 'noif' / 'patched'
wx_deleted = set(noif_meta['deletedFiles'])
vs_wx_files = []
vs_wx_diff = ''
for f in sorted(src):
    if f in wx_deleted:
        wx_text = None
    elif (wx_patched / f).exists():
        wx_text = (wx_patched / f).read_text()
    else:
        wx_text = src[f]
    a3_text = None if f in deleted else new[f]
    if wx_text != a3_text:
        vs_wx_files.append(f)
        vs_wx_diff += ''.join(difflib.unified_diff(
            [] if wx_text is None else wx_text.splitlines(True),
            [] if a3_text is None else a3_text.splitlines(True),
            '/dev/null' if wx_text is None else 'wx/' + f,
            '/dev/null' if a3_text is None else 'a3/' + f,
        ))

for f in changed + deleted:
    p = out / 'base' / f
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(src[f])
for f in changed:
    p = out / 'patched' / f
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(new[f])

(out / 'ANCHOR3.diff').write_text(diff)
(out / 'ANCHOR3_VS_WX.diff').write_text(vs_wx_diff)

add = sum(1 for ln in diff.splitlines() if ln.startswith('+') and not ln.startswith('+++'))
rem = sum(1 for ln in diff.splitlines() if ln.startswith('-') and not ln.startswith('---'))
summary = {
    'repo': rg,
    'commit': com,
    'roles': ROLES,
    'keptAnchors': [{'file': f, 'class': c, 'role': r} for f, c, r in kept],
    'classesStripped': len(records),
    'classesChanged': records,
    'rolesClassesWithoutImplementsLeftAsIs': noimpl,
    'otherRolesInterfaceCounts': others,
    'signatureFixes': [{'file': f, 'from': a_, 'to': b_, 'why': why} for f, a_, b_, why in SIG_FIXES],
    'changedFiles': changed,
    'deletedFiles': deleted,
    'diffVsWxFiles': vs_wx_files,
    'problems': problems,
    'diffLines': {'added': add, 'removed': rem},
}
(out / 'ANCHOR3.json').write_text(json.dumps(summary, indent=1) + '\n')

c12 = json.loads((FA / 'scen' / 'SCENARIO.CLEAN12.json').read_text())
ops12 = [o for o in c12['actions']['A0']['12']['1'] if o['op'] != 'final']
ops = ops12 + [{'op': 'write', 'path': f, 'content': new[f]} for f in changed] + [{'op': 'delete', 'path': f} for f in deleted]
ops.append({'op': 'final', 'text': 'step 12 redone: reference step-12 change, all rule-R interfaces off except Top-3 anchor classes (WX-A3)\nStatus: written'})
sc = {
    'purpose': 'ANCHOR3 source (Plan 4 WX-A3): step 12 of clean chain with all controller/repository/service interfaces off EXCEPT Top-3 WX most-read anchors (MongoMonitorsRepository, MonitorService, ApiTokenController). No model.',
    'chain': c12['chain'],
    'chainRuns': c12['chainRuns'],
    'default': c12['default'],
    'actions': {'A0': {'12': {'1': ops}}},
    'wallSecondsOverride': {},
}
(scen_dir / 'SCENARIO.ANCHOR3.json').write_text(json.dumps(sc, ensure_ascii=False, indent=1))
print(json.dumps({
    'keptAnchors': [c for _, c, _ in kept],
    'classesStripped': len(records),
    'changedFiles': len(changed),
    'deletedFiles': len(deleted),
    'diffVsWxFilesCount': len(vs_wx_files),
    'problems': problems,
}, indent=2))
