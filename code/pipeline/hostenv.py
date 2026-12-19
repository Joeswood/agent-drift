"""v3-32 (review item 142 (2)(b)): environment fingerprint of one host, and the comparison of two (checklist 6.1).

Every host that runs chain-runs (each its own workflow.py on its own run directory) records this block in RUN.json
`host`, and 6.1 compares the hosts' fingerprints before a round:

  compared   must be equal byte for byte across hosts (images by local image id, dependency cache entry shas, Codex CLI
             versions, the host node that runs checker-v7, the sha256 of every pipeline / checker / graph / hidden-test /
             task file, the source repo's refs). Paths are not compared.
  recorded   hardware and platform, recorded only: hostname, chip, memory, macOS, Docker client / server / Desktop,
             Docker VM memory and CPUs, python, git, image repo digests, deps cache path, tool paths;
             v3-37 (review item 149): /var/run/docker.sock (exists, symlink, readlink target; never followed further)
             and an optional Docker settings backup file (--settings-backup PATH: the path and whether it exists; its
             content is never read). Neither is compared.
             v3-44 (review item 161): the checker-v7 dependency folder (graph.mjs depRoot): compared = package.json,
             package-lock.json, node_modules listing tree sha, sha over node_modules/**/package.json; its path recorded.

Usage:
  python3 -I -B hostenv.py fingerprint [--host-id ID] [--deps-cache DIR] [--settings-backup PATH] [--out FILE]
  python3 -I -B hostenv.py compare A.json B.json      (A / B = fingerprint files or RUN.json files)  exit 1 on a difference
No network, no credentials: the host Codex CLI is asked for --version with HOME and CODEX_HOME set to an empty temp dir.
"""
import argparse
import datetime
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

PIPE = Path(__file__).resolve().parent
NR = PIPE.parent
SCHEMA = 'host-fingerprint/1'
MAX_FILES = 5000
TIMEOUT = '/opt/homebrew/bin/timeout'
# file sets whose sha256 must agree (relative to next-round/): every file under the top-level entries matched by
# `only` (fnmatch; None = all), minus outputs (`skip` = path parts that mark runs, caches and scratch)
FILE_SETS = {
    'pipeline': (PIPE.name, None, ('runs-dry', '__pycache__')),  # v4-1: this pipeline's own folder (was 'pipeline-v3')
    'checkerV7': ('checker-v7', None, ('node_modules', '__pycache__')),
    'graphV7': ('graph-v7', None, ()),
    'hiddenTests': ('hidden-tests', ('step-*', 'tools'), ('__pycache__',)),
    'tasks': ('tasks', None, ('__pycache__',)),
}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def run(args, timeout=30, env=None):
    """stdout stripped, or {'error': ...}; never raises."""
    try:
        p = subprocess.run([TIMEOUT, str(timeout)] + args if Path(TIMEOUT).exists() else args, capture_output=True,
                           text=True, timeout=timeout + 5, env=env)
        if p.returncode != 0:
            return {'error': 'exit %d: %s' % (p.returncode, (p.stderr or p.stdout).strip()[-300:])}
        return p.stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return {'error': str(e)[-300:]}


def image(ref):
    out = run(['docker', 'image', 'inspect', '--format', '{{json .Id}} {{json .RepoDigests}}', ref])
    if isinstance(out, dict):
        return {'id': None, 'error': out['error']}
    i, d = out.split(' ', 1)
    return {'id': json.loads(i), 'repoDigests': json.loads(d)}


def file_set(rel, only, skip):
    import fnmatch
    root = NR / rel
    if not root.is_dir():
        return {'missing': True}
    out = {}
    for p in sorted(root.rglob('*')):
        parts = p.relative_to(root).parts
        if not p.is_file() or p.is_symlink() or any(x in skip for x in parts) or p.name == '.DS_Store':
            continue
        if only is not None and not any(fnmatch.fnmatch(parts[0], o) for o in only):
            continue
        out[str(p.relative_to(root))] = sha256_file(p)
        if len(out) > MAX_FILES:
            raise SystemExit('too many files under %s' % root)
    return {'files': out, 'count': len(out),
            'sha256': hashlib.sha256(json.dumps(sorted(out.items())).encode()).hexdigest()}


DEP_DIR_MAX = 200000
GRAPH_MJS = NR / 'checker-v7' / 'graph.mjs'


def checker_deps_root(graph=GRAPH_MJS):
    """v3-44 (review item 161): the dependency folder checker-v7/graph.mjs loads its parsers from (depRoot =
    CHAIN7_DEPS_ROOT or the path written in graph.mjs). The path is read from graph.mjs, never changed; known fragile
    point: an absolute path on each host (same path on both hosts today)."""
    import re
    env = os.environ.get('CHAIN7_DEPS_ROOT')
    m = re.search(r"depRoot\s*=\s*process\.env\.CHAIN7_DEPS_ROOT\s*\|\|\s*'([^']+)'", graph.read_text()) if graph.is_file() else None
    return (env or (m.group(1) if m else None)), ('env CHAIN7_DEPS_ROOT' if env else 'graph.mjs default' if m else 'not found')


def checker_deps_dir(root):
    """v3-44: compared = package.json and package-lock.json sha256, node_modules listing tree sha (sorted relative
    path, kind, size, symlink target; contents not read) and the sha over every node_modules/**/package.json (the
    installed package versions). Missing folder -> {'missing': True} (a difference)."""
    if not root or not Path(root).is_dir():
        return {'missing': True}
    root = Path(root)
    nm = root / 'node_modules'
    rows, pj, n = [], [], 0
    if nm.is_dir():
        for dp, dns, fns in os.walk(nm):
            dns.sort()
            for name in sorted(dns + fns):
                q = Path(dp) / name
                rel = str(q.relative_to(nm))
                n += 1
                if n > DEP_DIR_MAX:
                    raise SystemExit('too many entries under %s' % nm)
                if q.is_symlink():
                    rows.append((rel, 'l', os.readlink(q)))
                elif q.is_dir():
                    rows.append((rel, 'd', ''))
                else:
                    rows.append((rel, 'f', q.stat().st_size))
                    if name == 'package.json':
                        pj.append((rel, sha256_file(q)))
    f = lambda x: sha256_file(root / x) if (root / x).is_file() else None
    return {'packageJsonSha256': f('package.json'), 'packageLockSha256': f('package-lock.json'),
            'nodeModulesListing': {'entries': len(rows),
                                   'sha256': hashlib.sha256(json.dumps(rows).encode()).hexdigest() if nm.is_dir() else None},
            'nodeModulesPackageJsons': {'count': len(pj), 'sha256': hashlib.sha256(json.dumps(pj).encode()).hexdigest()}}


def deps_entries(root):
    root = Path(root)
    ent = {}
    if root.is_dir():
        for d in sorted(p for p in root.iterdir() if p.is_dir() and (p / 'META.json').is_file())[:50]:
            m = root.parent / 'manifests' / (d.name + '.node_modules.json')
            ent[d.name] = {'metaSha256': sha256_file(d / 'META.json'),
                           'manifestSha256': sha256_file(m) if m.is_file() else None}
    return ent


def source_refs(git_dir):
    out = run(['git', '--git-dir', str(git_dir), 'for-each-ref', '--format=%(objectname) %(refname)'], 60)
    if isinstance(out, dict):
        return out
    return {'refsSha256': hashlib.sha256((out + '\n').encode()).hexdigest(), 'refCount': len(out.splitlines())}


def codex_version():
    exe = shutil.which('codex')
    if not exe:
        return None, None
    with tempfile.TemporaryDirectory(prefix='hostenv-codex-') as h:
        env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'HOME': h, 'CODEX_HOME': h}
        v = run([exe, '--version'], 30, env=env)
    return v, exe


def sysctl(name):
    v = run(['sysctl', '-n', name], 10)
    return v if isinstance(v, str) else None


DOCKER_SOCK = '/var/run/docker.sock'


def docker_socket_record(path=DOCKER_SOCK):
    """v3-37 (review item 149): whether the Docker socket path exists and where it points (os.readlink only; the
    target is not resolved further or opened). Recorded, not compared."""
    p = str(path)
    link = os.path.islink(p)
    try:
        target = os.readlink(p) if link else None
    except OSError as e:
        target = {'error': str(e)[:200]}
    return {'path': p, 'exists': os.path.lexists(p), 'isSymlink': link, 'readlink': target}


def settings_backup_record(path=None):
    """v3-37 (review item 149): optional Docker settings backup file: the path string and whether it exists; the
    content is never read. None when not given. Recorded, not compared."""
    if path is None:
        return None
    return {'path': str(path), 'exists': os.path.exists(str(path)), 'contentRead': False}


def fingerprint(host_id=None, deps_root=None, protocol=None, settings_backup=None):
    protocol = protocol or json.loads((PIPE / 'protocol.json').read_text())
    deps_root = Path(deps_root) if deps_root else NR / 'cache' / 'deps'
    pimg = json.loads((PIPE / 'image' / 'IMAGE.json').read_text())
    subj = {}
    for drv in ('claude_code', 'codex'):
        f = PIPE / 'image' / 'IMAGE.json' if drv == 'claude_code' else PIPE / 'drivers' / 'codex' / 'image' / 'IMAGE.json'
        if f.is_file():
            j = json.loads(f.read_text())
            subj[drv] = {'imageJsonId': j.get('image_id'), 'local': image(j.get('tag') or j.get('image_id')).get('id'),
                         'cliVersion': j.get('codex_version') or j.get('claude_code_version')}
    mongo = protocol['functionalFloor']['mongo']
    cv, cexe = codex_version()
    node = run(['node', '--version'], 10)
    dv = run(['docker', 'version', '--format', '{{json .}}'], 30)
    di = run(['docker', 'info', '--format', '{{json .}}'], 30)
    dv = json.loads(dv) if isinstance(dv, str) else dv
    di = json.loads(di) if isinstance(di, str) else di
    srv = (dv or {}).get('Server') or {} if isinstance(dv, dict) else {}
    dep_root, dep_from = checker_deps_root()
    compared = {
        'pipelineImage': {'imageJsonId': pimg['image_id'], 'local': image(pimg['tag']).get('id')},
        'subjectImages': subj,
        'mongoImage': {'protocolImageId': mongo.get('imageId'), 'local': image(mongo['image']).get('id')},
        'depsCache': deps_entries(deps_root),
        'codexCliHost': cv,
        'nodeHost': node,  # checker-v7 (analyze, selector, feedback_v7, render) and the livepage generator run on host node
        'files': {k: file_set(*v) for k, v in FILE_SETS.items()},
        'protocolSha256': sha256_file(PIPE / 'protocol.json'),
        'sourceGit': source_refs(NR / 'repo' / 'checkmate-w1.git'),
        'checkerDepsDir': checker_deps_dir(dep_root),  # v3-44 (review item 161)
    }
    recorded = {
        'hostname': socket.gethostname(), 'chip': sysctl('machdep.cpu.brand_string'),
        'memoryBytes': int(sysctl('hw.memsize') or 0) or None, 'os': platform.platform(),
        'macOS': run(['sw_vers', '-productVersion'], 10),
        'dockerClient': ((dv or {}).get('Client') or {}).get('Version') if isinstance(dv, dict) and 'error' not in dv else dv,
        'dockerServer': srv.get('Version'), 'dockerPlatform': (srv.get('Platform') or {}).get('Name'),
        'dockerVmMemoryBytes': di.get('MemTotal') if isinstance(di, dict) else None,
        'dockerVmCpus': di.get('NCPU') if isinstance(di, dict) else None,
        'dockerOperatingSystem': di.get('OperatingSystem') if isinstance(di, dict) else None,
        'python': sys.version.split()[0], 'pythonExecutable': sys.executable,
        'git': run(['git', '--version'], 10), 'nodePath': shutil.which('node'), 'codexPath': cexe,
        'timeoutPresent': Path(TIMEOUT).exists(),
        'depsCachePath': str(deps_root),
        'imageRepoDigests': {'pipeline': image(pimg['tag']).get('repoDigests'), 'mongo': image(mongo['image']).get('repoDigests')},
        'dockerSocket': docker_socket_record(),  # v3-37 (review item 149)
        'dockerSettingsBackup': settings_backup_record(settings_backup),  # v3-37
        'checkerDepsDirPath': {'path': dep_root, 'from': dep_from, 'graphMjs': str(GRAPH_MJS),
                               'fragile': 'absolute path hard-coded in checker-v7/graph.mjs (not changed, review item 161)'},
    }
    body = {'compared': compared}
    return {'schema': SCHEMA, 'hostId': host_id,
            'recordedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'compared': compared, 'recorded': recorded,
            'comparedSha256': hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()}


def _leaves(x, pre=''):
    if isinstance(x, dict):
        for k in sorted(x):
            yield from _leaves(x[k], '%s/%s' % (pre, k) if pre else k)
    else:
        yield pre, x


def compare(a, b):
    """{match, differences [{field, a, b}], comparedSha256 {a, b}}. Only the `compared` part; a probe error
    (a dict with 'error', or a null image id) is itself a difference, so a missing image never matches."""
    a = a.get('host', a)
    b = b.get('host', b)
    la, lb = dict(_leaves(a.get('compared') or {})), dict(_leaves(b.get('compared') or {}))
    diff = [{'field': k, 'a': la.get(k, '<absent>'), 'b': lb.get(k, '<absent>')} for k in sorted(set(la) | set(lb))
            if la.get(k, '<absent>') != lb.get(k, '<absent>')]
    errors = [k for k, v in list(la.items()) + list(lb.items())
              if (k.endswith('/error') or (k.endswith('/local') and v is None) or (k.endswith('/id') and v is None))]
    return {'match': not diff and not errors, 'differences': diff[:500], 'probeErrors': sorted(set(errors)),
            'hosts': [a.get('hostId'), b.get('hostId')],
            'comparedSha256': {'a': a.get('comparedSha256'), 'b': b.get('comparedSha256')},
            'notCompared': 'recorded block (hardware, OS, Docker versions and VM size, python, git, paths)'}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['fingerprint', 'compare'])
    ap.add_argument('files', nargs='*')
    ap.add_argument('--host-id')
    ap.add_argument('--deps-cache')
    ap.add_argument('--out')
    ap.add_argument('--settings-backup', help='v3-37: optional Docker settings backup path (recorded: path, exists)')
    a = ap.parse_args(argv)
    if a.cmd == 'fingerprint':
        fp = fingerprint(a.host_id, a.deps_cache, settings_backup=a.settings_backup)
        text = json.dumps(fp, indent=1, ensure_ascii=False) + '\n'
        if a.out:
            if Path(a.out).exists():
                raise SystemExit('%s exists; fingerprints are not overwritten' % a.out)
            Path(a.out).write_text(text)
        print(json.dumps({'hostId': fp['hostId'], 'comparedSha256': fp['comparedSha256'],
                          'files': {k: v.get('count') for k, v in fp['compared']['files'].items()}}))
        return 0
    if len(a.files) != 2:
        raise SystemExit('compare needs two files')
    r = compare(json.loads(Path(a.files[0]).read_text()), json.loads(Path(a.files[1]).read_text()))
    print(json.dumps(r, indent=1, ensure_ascii=False))
    return 0 if r['match'] else 1


if __name__ == '__main__':
    sys.exit(main())
