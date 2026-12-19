"""Build server/node_modules for one Checkmate commit (E1). Cached by lockfile sha256.

Usage:
  python3 -I deps.py <commit> [<commit> ...]     build (or reuse) and print the cache path
  python3 -I deps.py --check <commit>             print the cache path if built, else exit 1
  python3 -I deps.py --backfill-native-meta        add META.json native_artifacts to existing caches

How:
  - Reads server/package.json and server/package-lock.json at <commit> from the bare repo.
  - Key = sha256 of package-lock.json. Cache = pipeline/cache/deps/<key>/node_modules.
  - Builds inside the subject image (linux/arm64, same node and npm as the subject) with
    `npm ci --ignore-scripts`. This build container has network; the subject never does.
  - Then runs the install script of the packages in NATIVE only (`npm rebuild <pkg>`). re2 is
    loaded when the server starts, so tests and builds fail without its compiled module. The
    image has no compiler; re2's script downloads its prebuilt module from the re2 GitHub release.
  - A cache whose META.json lists a different NATIVE set is stale and is rebuilt.
  - Writes META.json next to node_modules. A directory without META.json is not trusted.

The subject container mounts <cache>/node_modules read-only at /opt/deps/node_modules;
agent_entry.py links /work/server/node_modules to it.
"""
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

PIPE = Path(__file__).resolve().parent
sys.path.insert(0, str(PIPE))
from paths import EXP, CACHE_ROOT, CACHE_READ_ONLY  # noqa: E402  (v2: works from pipeline/ and from v2-drafts/pipeline/)
REPO = EXP / 'repo' / 'checkmate.git'
CACHE = CACHE_ROOT / 'deps'
IMAGE_JSON = PIPE / 'image' / 'IMAGE.json'
NATIVE = ['re2']


def git_show(commit, path):
    return subprocess.run(['git', '--git-dir', str(REPO), 'show', f'{commit}:{path}'],
                          check=True, capture_output=True, timeout=60).stdout


def image_id():
    return json.loads(IMAGE_JSON.read_text())['image_id']


def key_for(commit):
    lock = git_show(commit, 'server/package-lock.json')
    return hashlib.sha256(lock).hexdigest(), lock


def usable(d):
    if not ((d / 'META.json').exists() and (d / 'node_modules').is_dir()):
        return False
    return json.loads((d / 'META.json').read_text()).get('native_rebuilt') == NATIVE


def native_artifacts(dest):
    """Per NATIVE package: version, the prebuilt URL its install script fetched (from
    npm-ci.log, 'Trying <url> ...' followed by 'Writing to'), sha256 of the installed .node
    (review 3.5: record URL and sha256). The .br download itself is not kept, so its hash is not
    known; the .node hash is what is loaded."""
    import re
    log = (dest / 'npm-ci.log').read_text(errors='replace') if (dest / 'npm-ci.log').exists() else ''
    out = {}
    for n in NATIVE:
        pkg = dest / 'node_modules' / n
        e = {'version': json.loads((pkg / 'package.json').read_text()).get('version') if (pkg / 'package.json').exists() else None}
        urls = re.findall(r'Trying (https?://\S+%s\S*) \.\.\.' % re.escape(n), log) or \
            re.findall(r'Trying (https?://\S+) \.\.\.', log)
        e['downloadUrls'] = sorted(set(urls))
        e['prebuiltUsed'] = 'Writing to build/Release/' in log
        nodes = sorted((pkg / 'build' / 'Release').glob('*.node')) if (pkg / 'build' / 'Release').is_dir() else []
        e['nodeFiles'] = {str(f.relative_to(pkg)): hashlib.sha256(f.read_bytes()).hexdigest() for f in nodes}
        out[n] = e
    return out


def backfill():
    _refuse_write('--backfill-native-meta')
    for d in sorted(CACHE.iterdir()):
        if not usable(d):
            continue
        meta = json.loads((d / 'META.json').read_text())
        meta['native_artifacts'] = native_artifacts(d)
        meta['native_artifacts_recorded_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        (d / 'META.json').write_text(json.dumps(meta, indent=2) + '\n')
        print(d.name[:16], json.dumps(meta['native_artifacts']))


def check(commit):
    key, _ = key_for(commit)
    d = CACHE / key
    return d if usable(d) else None


def _refuse_write(what):
    # v3 (v3-02, from v2 c02): the cache under the frozen tree is read only
    if CACHE_READ_ONLY:
        raise SystemExit('pipeline-v3 reads the frozen dependency cache read-only (%s); %s would write it. '
                         'Only --check is allowed.' % (CACHE, what))


def build(commit):
    _refuse_write('build')
    key, lock = key_for(commit)
    pkg = git_show(commit, 'server/package.json')
    dest = CACHE / key
    if usable(dest):
        meta = json.loads((dest / 'META.json').read_text())
        meta.setdefault('commits_seen', [])
        if commit not in meta['commits_seen']:
            meta['commits_seen'].append(commit)
            pkg_sha = hashlib.sha256(pkg).hexdigest()
            if pkg_sha != meta['package_json_sha256']:
                meta.setdefault('package_json_mismatch', []).append({'commit': commit, 'sha256': pkg_sha})
            (dest / 'META.json').write_text(json.dumps(meta, indent=2) + '\n')
        return dest
    CACHE.mkdir(parents=True, exist_ok=True)
    img = image_id()
    stage = Path(tempfile.mkdtemp(prefix='build-' + key[:12] + '-', dir=CACHE))
    (stage / 'package.json').write_bytes(pkg)
    (stage / 'package-lock.json').write_bytes(lock)
    name = 'c7-deps-' + uuid.uuid4().hex[:10]
    script = ('set -e; export HOME=/tmp/h npm_config_cache=/tmp/npmcache; mkdir -p $HOME; '
              'cd /build && npm --version > .npm-version && '
              'npm ci --ignore-scripts --no-audit --no-fund --loglevel=warn && '
              'npm rebuild ' + ' '.join(NATIVE) + ' --foreground-scripts --loglevel=warn && '
              + ' && '.join('node -e "require(\'%s\')"' % n for n in NATIVE))
    try:
        proc = subprocess.run(['docker', 'run', '--rm', '--name', name, '--platform', 'linux/arm64',
                               '--memory', '4g', '--memory-swap', '4g', '--cpus', '4',
                               '--pids-limit', '512', '--cap-drop', 'ALL',
                               '--security-opt', 'no-new-privileges',
                               '--tmpfs', '/tmp:rw,exec,size=4g',
                               '--mount', f'type=bind,src={stage},dst=/build',
                               img, 'bash', '-c', script],
                              capture_output=True, text=True, timeout=1800)
    finally:
        subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=30)
    (stage / 'npm-ci.log').write_text(proc.stdout + '\n--- stderr ---\n' + proc.stderr)
    if proc.returncode != 0:
        raise SystemExit(f'npm ci failed for {commit} (exit {proc.returncode}); log: {stage}/npm-ci.log')
    n_pkgs = sum(1 for _ in (stage / 'node_modules').glob('*')) + \
        sum(1 for _ in (stage / 'node_modules').glob('@*/*'))
    meta = {'lockfile_sha256': key, 'package_json_sha256': hashlib.sha256(pkg).hexdigest(),
            'commit': commit, 'commits_seen': [commit], 'image_id': img,
            'npm_version': (stage / '.npm-version').read_text().strip(),
            'command': 'npm ci --ignore-scripts; npm rebuild ' + ' '.join(NATIVE),
            'native_rebuilt': NATIVE, 'top_level_entries': n_pkgs,
            'built_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir()
    (stage / 'node_modules').rename(dest / 'node_modules')
    for f in ['package.json', 'package-lock.json', 'npm-ci.log']:
        (stage / f).rename(dest / f)
    shutil.rmtree(stage)
    meta['native_artifacts'] = native_artifacts(dest)
    (dest / 'META.json').write_text(json.dumps(meta, indent=2) + '\n')
    return dest


if __name__ == '__main__':
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    if args[0] == '--backfill-native-meta':
        backfill()
        sys.exit(0)
    if args[0] == '--check':
        d = check(args[1])
        print(d or '')
        sys.exit(0 if d else 1)
    for c in args:
        print(build(c))
