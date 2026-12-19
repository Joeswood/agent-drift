import datetime
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

PIPE = Path(__file__).resolve().parent.parent
PENDING = 'pending'


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def write_json(path, value, exclusive=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, ensure_ascii=False, indent=1) + '\n'
    if exclusive:
        with open(path, 'x', encoding='utf-8') as f:
            f.write(data)
        return
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix='.' + path.name + '.')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(data)
    os.replace(tmp, path)


def append_jsonl(path, row):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps({'at': utcnow(), **row}, ensure_ascii=False) + '\n')


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def run(cmd, cwd=None, env=None, timeout=600, input=None, check=True, text=True):
    full_env = None
    if env:
        full_env = dict(os.environ)
        full_env.update(env)
    p = subprocess.run(cmd, cwd=cwd, env=full_env, timeout=timeout, input=input, capture_output=True, text=text)
    if check and p.returncode != 0:
        tail = (p.stderr or '')[-800:] if text else ''
        raise RuntimeError('command failed (%d): %s\n%s' % (p.returncode, ' '.join(map(str, cmd))[:400], tail))
    return p


def git(git_dir, *args, work_tree=None, index=None, timeout=600, input=None, check=True, env=None):
    e = {'GIT_AUTHOR_NAME': 'archmap', 'GIT_AUTHOR_EMAIL': 'archmap@localhost',
         'GIT_COMMITTER_NAME': 'archmap', 'GIT_COMMITTER_EMAIL': 'archmap@localhost',
         'GIT_AUTHOR_DATE': '2026-01-01T00:00:00Z', 'GIT_COMMITTER_DATE': '2026-01-01T00:00:00Z',
         'GIT_CONFIG_NOSYSTEM': '1', 'GIT_TERMINAL_PROMPT': '0'}
    if index:
        e['GIT_INDEX_FILE'] = str(index)
    e.update(env or {})
    cmd = ['git', '--git-dir', str(git_dir)]
    if work_tree:
        cmd += ['--work-tree', str(work_tree)]
    return run(cmd + list(args), cwd=str(work_tree) if work_tree else None, env=e, timeout=timeout, input=input, check=check)


def export_tree(git_dir, rev, dest, timeout=1800):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=False)
    a = subprocess.Popen(['git', '--git-dir', str(git_dir), 'archive', '--format=tar', rev], stdout=subprocess.PIPE)
    t = subprocess.run(['tar', '-x', '-C', str(dest), '-f', '-'], stdin=a.stdout, capture_output=True, timeout=timeout)
    a.stdout.close()
    rc = a.wait(timeout=60)
    if rc != 0 or t.returncode != 0:
        raise RuntimeError('export %s %s failed: archive %s tar %s %s' % (git_dir, rev, rc, t.returncode, t.stderr[-300:]))
    return dest


def disk_free_kb(path):
    st = os.statvfs(str(path))
    return st.f_bavail * st.f_frsize // 1024


def rmtree(path):
    p = Path(path)
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.exists():
        shutil.rmtree(p)


def fill(text, values):
    out = str(text)
    for k, v in values.items():
        out = out.replace('{' + k + '}', str(v))
    return out
