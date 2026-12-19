"""Writes the warm/ build context for image/build_subject_image.v2.sh (warm.sh, and src.tar from subject.build.warm) and
prints '<repo image> <subject tag> <repo>'. usage: python3 -I -B lib/subject_build_ctx.py <config.json> <ctx/warm dir>"""
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gcfg  # noqa: E402

cfg = gcfg.load(sys.argv[1])
d = Path(sys.argv[2])
B = cfg['subject']['build']
W = B.get('warm') or {}
lines = ['set -euo pipefail']
if W.get('commands'):
    with open(d / 'src.tar', 'wb') as f:
        subprocess.run(['git', '--git-dir', W['gitDir'], 'archive', '--format=tar', W['ref']], stdout=f, check=True, timeout=1800)
    env = {k: v for k, v in (W.get('env') or {}).items() if not k.startswith('_')}
    lines += ['export %s=%s' % (k, shlex.quote(str(v))) for k, v in env.items()]
    lines += ['export HOME=/tmp/warm-home', 'mkdir -p /tmp/warm-home /tmp/warm-src', 'tar -xf /opt/warm/src.tar -C /tmp/warm-src', 'cd /tmp/warm-src']
    lines += W['commands']
    lines += ['cd /', 'rm -rf /tmp/warm-src /tmp/warm-home']
(d / 'warm.sh').write_text('\n'.join(lines) + '\n')
print(B['repoImage'], cfg['subject']['image'], cfg['repo'])
