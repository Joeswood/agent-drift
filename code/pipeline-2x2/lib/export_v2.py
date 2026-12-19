"""export_tree without tar: macOS bsdtar swallows members named ._* (AppleDouble) on extract, even with
--no-mac-metadata, so a tree like navidrome's tests/fixtures/._02 Invisible.mp3 lost a file. Uses read-tree into a
throwaway index and checkout-index, then checks the written tree equals the source tree."""
import os
import subprocess
import tempfile
from pathlib import Path

ENV = {'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_TERMINAL_PROMPT': '0'}
CFG = ['-c', 'core.autocrlf=false', '-c', 'core.symlinks=true', '-c', 'core.filemode=true', '-c', 'core.precomposeunicode=false']


def _git(git_dir, dest, index, args, timeout):
    env = {**os.environ, **ENV, 'GIT_INDEX_FILE': index}
    p = subprocess.run(['git', *CFG, '--git-dir', str(git_dir), '--work-tree', str(dest), *args], cwd=dest, env=env,
                       capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError('export %s: git %s failed (%d): %s' % (git_dir, ' '.join(args), p.returncode, p.stderr[-500:]))
    return p.stdout


def export_tree(git_dir, rev, dest, timeout=1800):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='g2x2-export-') as td:
        idx = str(Path(td) / 'index')
        _git(git_dir, dest, idx, ['read-tree', rev], timeout)
        _git(git_dir, dest, idx, ['checkout-index', '-a', '-f'], timeout)
        want = _git(git_dir, dest, idx, ['rev-parse', '%s^{tree}' % rev], 60).strip()
        _git(git_dir, dest, idx, ['add', '-A', '-f', '--', '.'], timeout)
        got = _git(git_dir, dest, idx, ['write-tree'], timeout).strip()
    if got != want:
        raise RuntimeError('export %s %s: written tree %s != %s' % (git_dir, rev, got, want))
    return dest
