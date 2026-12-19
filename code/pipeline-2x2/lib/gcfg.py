import json
import re
from pathlib import Path

from common import PENDING, PIPE

SCHEMA = 'generic-2x2-config/1'
CELL_KEYS = ('rule', 'follow', 'label', 'source')
SOURCE_KINDS = ('git', 'bundle', 'overlay', 'dir')
CHECKER_FORMATS = ('json_fields', 'json_list', 'jsonl_items', 'json_items')
HIDDEN_PARSERS = ('go_test_json', 'vitest_json')
REQUIRED = [
    'repo', 'paths.materials', 'paths.runsRoot', 'paths.stateCache', 'paths.work', 'subjectConfig', 'cells',
    'ruleFile.name', 'ruleFile.deliveryKeys', 'task.file', 'materials.names',
    'subject.image', 'floor.image', 'floor.build', 'floor.hidden.command', 'floor.hidden.parser',
    'floor.hidden.expectedTests', 'checker.command', 'checker.output', 'checker.format',
    'limits.maxRounds', 'limits.concurrency', 'limits.diskStopGiB', 'runIds.prefix', 'runIds.start',
    'plan.rounds', 'plan.perms', 'marker', 'nas.root', 'nas.dest', 'mini.host', 'mini.key', 'host.path',
]
VAR_RE = re.compile(r'\$\{([A-Za-z]+)\}')


def get(d, dotted, default=None):
    cur = d
    for part in dotted.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def is_pending(v):
    return isinstance(v, str) and v.startswith(PENDING)


def pending_items(d, prefix=''):
    out = []
    if isinstance(d, dict):
        for k, v in d.items():
            if k.startswith('_'):
                continue
            out += pending_items(v, prefix + k + '.')
    elif isinstance(d, list):
        for i, v in enumerate(d):
            out += pending_items(v, prefix + str(i) + '.')
    elif is_pending(d):
        out.append((prefix.rstrip('.'), d))
    return out


def _resolve(v, vars_):
    if isinstance(v, str):
        def sub(m):
            if m.group(1) not in vars_:
                raise ValueError('unknown variable ${%s}' % m.group(1))
            return vars_[m.group(1)]
        return VAR_RE.sub(sub, v)
    if isinstance(v, list):
        return [_resolve(x, vars_) for x in v]
    if isinstance(v, dict):
        return {k: _resolve(x, vars_) for k, x in v.items()}
    return v


def load(path):
    path = Path(path).resolve()
    raw = json.loads(path.read_text(encoding='utf-8'))
    vars_ = {'pipeline': str(PIPE), 'configDir': str(path.parent)}
    for k, v in (raw.get('paths') or {}).items():
        vars_[k] = _resolve(v, vars_)
    cfg = _resolve(raw, vars_)
    cfg['_path'] = str(path)
    cfg['_vars'] = vars_
    sp = Path(cfg['subjectConfig'])
    if not sp.is_absolute():
        sp = PIPE / sp
    cfg['_subject'] = json.loads(sp.read_text(encoding='utf-8'))
    cfg['_subjectPath'] = str(sp)
    return cfg


def problems(cfg, strict):
    out = []
    if cfg.get('schema') != SCHEMA:
        out.append('schema is %r, want %r' % (cfg.get('schema'), SCHEMA))
    for k in REQUIRED:
        if get(cfg, k) is None:
            out.append('missing %s' % k)
    cells = cfg.get('cells') or {}
    levels = sorted((c.get('rule'), c.get('follow')) for c in cells.values())
    if levels != [(0, 0), (0, 1), (1, 0), (1, 1)]:
        out.append('cells must be the four (rule, follow) pairs, got %s' % levels)
    for name, c in cells.items():
        for k in CELL_KEYS:
            if k not in c:
                out.append('cell %s missing %s' % (name, k))
        src = c.get('source') or {}
        if not is_pending(src) and src.get('kind') not in SOURCE_KINDS:
            out.append('cell %s source kind %r' % (name, src.get('kind')))
    fmt = get(cfg, 'checker.format.kind')
    if fmt not in CHECKER_FORMATS and not is_pending(fmt):
        out.append('checker.format.kind %r not in %s' % (fmt, CHECKER_FORMATS))
    hp = get(cfg, 'floor.hidden.parser')
    if hp not in HIDDEN_PARSERS and not is_pending(hp):
        out.append('floor.hidden.parser %r not in %s' % (hp, HIDDEN_PARSERS))
    sub = cfg['_subject']
    if get(cfg, 'limits.maxRounds') != get(sub, 'rounds.max'):
        out.append('limits.maxRounds %s differs from subject rounds.max %s' % (get(cfg, 'limits.maxRounds'), get(sub, 'rounds.max')))
    rf = get(cfg, 'ruleFile.name')
    fb = [c for c in get(sub, 'drivers.codex.cliConfig', []) if c.startswith('project_doc_fallback_filenames=')]
    if rf not in ('AGENTS.md', 'CLAUDE.md'):
        out.append('ruleFile.name %r: Codex loads AGENTS.md, or CLAUDE.md through the fallback' % rf)
    if rf == 'CLAUDE.md' and fb != ['project_doc_fallback_filenames=["CLAUDE.md"]']:
        out.append('rule file CLAUDE.md needs project_doc_fallback_filenames=["CLAUDE.md"] in the subject cliConfig')
    names = get(cfg, 'materials.names') or []
    if 'TASK.md' not in names:
        out.append('materials.names must hold TASK.md')
    if strict:
        for k, v in pending_items({k: v for k, v in cfg.items() if not k.startswith('_')}):
            out.append('pending %s: %s' % (k, v))
    return out


def load_checked(path, strict=True):
    cfg = load(path)
    p = problems(cfg, strict)
    if p:
        raise SystemExit('config %s:\n  ' % path + '\n  '.join(p))
    return cfg


def cell_names(cfg):
    return sorted(cfg['cells'], key=lambda c: (-cfg['cells'][c]['rule'], -cfg['cells'][c]['follow']))


def run_dir(cfg, run_id):
    return Path(cfg['paths']['runsRoot']) / run_id


def subject_protocol(cfg):
    s = cfg['_subject']
    return {'drivers': s['drivers'], 'subjectProfiles': s['subjectProfiles']}
