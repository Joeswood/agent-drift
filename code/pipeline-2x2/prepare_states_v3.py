"""prepare_states_v2.py fetching only the start commit (--depth=1) for git sources and overlay bases, so partial or
shallow clones work (go-zero clone is blob:none, element-web clone is shallow). prepare_states.py with lib/export_v2.export_tree (no tar). Build <paths.stateCache>/states.git with one commit per cell (refs/cells/<cell>) from the config sources, and STATES.json.
Runs on the mini (git and file copies only). usage: python3 -I -B prepare_states.py <config.json>"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
import gcfg  # noqa: E402
from export_v2 import export_tree  # noqa: E402,F811
from common import git, read_json, utcnow, write_json  # noqa: E402


def fetch(sg, src_git, ref, dst_ref, depth=None):
    git(sg, 'fetch', '--no-tags', '--force', *(['--depth=%d' % depth] if depth else []), str(src_git), '%s:%s' % (ref, dst_ref), timeout=3600)


def commit_dir(sg, d, parent, message):
    idx = Path(tempfile.mkdtemp(prefix='idx-', dir=str(sg))) / 'index'
    try:
        git(sg, 'add', '-A', '-f', '--', '.', work_tree=d, index=idx, timeout=3600)
        tree = git(sg, 'write-tree', work_tree=d, index=idx).stdout.strip()
    finally:
        shutil.rmtree(idx.parent, ignore_errors=True)
    args = ['commit-tree', tree, '-m', message] + (['-p', parent] if parent else [])
    return git(sg, *args).stdout.strip()


def build(cfg, sg, cell, src, scratch):
    kind = src['kind']
    ref = 'refs/cells/' + cell
    if kind == 'git':
        fetch(sg, src['gitDir'], src['ref'], ref, depth=1)
    elif kind == 'bundle':
        fetch(sg, src['baseGitDir'], src['baseRef'], 'refs/base/' + cell)
        fetch(sg, src['bundle'], src['ref'], ref)
    elif kind in ('overlay', 'dir'):
        parent = None
        d = scratch / cell
        if kind == 'overlay':
            fetch(sg, src['baseGitDir'], src['baseRef'], 'refs/base/' + cell, depth=1)
            parent = git(sg, 'rev-parse', 'refs/base/%s^{commit}' % cell).stdout.strip()
            export_tree(sg, parent, d)
            ov = Path(src['overlayDir'])
            if any(ov.iterdir()):
                shutil.copytree(ov, d, dirs_exist_ok=True, symlinks=True)
        else:
            shutil.copytree(src['dir'], d, symlinks=True)
        c = commit_dir(sg, d, parent, 'cell %s (%s)' % (cell, kind))
        git(sg, 'update-ref', ref, c)
        shutil.rmtree(d)
    commit = git(sg, 'rev-parse', ref + '^{commit}').stdout.strip()
    tree = git(sg, 'rev-parse', ref + '^{tree}').stdout.strip()
    if src.get('expectCommit') and src['expectCommit'] != commit:
        raise SystemExit('cell %s: commit %s, config expects %s' % (cell, commit, src['expectCommit']))
    return {'ref': ref, 'commit': commit, 'tree': tree, 'source': src}


def main():
    cfg = gcfg.load_checked(sys.argv[1])
    cache = Path(cfg['paths']['stateCache'])
    sg = cache / 'states.git'
    out = cache / 'STATES.json'
    if read_json(out):
        raise SystemExit('exists %s (states are built once; remove the cache folder to rebuild)' % out)
    cache.mkdir(parents=True, exist_ok=True)
    if not sg.exists():
        subprocess.run(['git', 'init', '--bare', '-q', str(sg)], check=True, timeout=60)
    scratch = Path(tempfile.mkdtemp(prefix='scratch-', dir=str(cache)))
    try:
        cells = {c: build(cfg, sg, c, cfg['cells'][c]['source'], scratch) for c in gcfg.cell_names(cfg)}
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    names = {}
    for c, v in cells.items():
        names[c] = git(sg, 'ls-tree', '--name-only', v['commit']).stdout.split('\n')
        v['rootRuleFiles'] = [n for n in ('AGENTS.override.md', 'AGENTS.md', 'CLAUDE.md') if n in names[c]]
        v['materialNameClash'] = [n for n in cfg['materials']['names'] if n in names[c]]
    write_json(out, {'schema': 'generic-2x2-states/1', 'config': cfg['_path'], 'repo': cfg['repo'], 'builtAt': utcnow(),
                     'gitDir': str(sg), 'cells': cells}, exclusive=True)
    for c, v in cells.items():
        print(c, v['commit'][:12], v['rootRuleFiles'], v['materialNameClash'] or '')


if __name__ == '__main__':
    main()
