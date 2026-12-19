"""Copy of r3f drivers/codex/agent_entry_codex.py: no Checkmate node_modules link; spec["env"] (repo toolchain) added to the subject env."""
import json
import os
import shutil
import sys
from pathlib import Path

spec = json.loads(os.environ['AGENT_CODEX_SPEC'])
HOME = Path('/runtime/home')
CODEX_HOME = Path('/runtime/codex')
HOME.mkdir(parents=True, exist_ok=True)
CODEX_HOME.mkdir(parents=True, exist_ok=True)


def kept(name):
    for k in spec['codexHomeKeep']:
        if name == k or (k.endswith('.sqlite') and name.startswith(k + '-')):
            return True
    return False


def remove(p):
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
    else:
        p.unlink()


removed = []
for p in sorted(CODEX_HOME.iterdir()):
    if not kept(p.name):
        removed.append(p.name)
        remove(p)
for name in ['.codex', '.agents', 'AGENTS.md']:
    p = HOME / name
    if p.exists() or p.is_symlink():
        removed.append('HOME/' + name)
        remove(p)
if removed:
    sys.stderr.write('agent_entry_codex: removed before start: %s\n' % json.dumps(removed))

env = {
    'HOME': str(HOME),
    'CODEX_HOME': str(CODEX_HOME),
    'PATH': '/usr/local/bin:/usr/bin:/bin',
    'LANG': 'C.UTF-8',
    'TMPDIR': '/tmp',
    'USER': 'node',
    'SHELL': '/bin/bash',
    'NO_UPDATE_NOTIFIER': '1',
    'MONGOMS_RUNTIME_DOWNLOAD': 'false',
    'CI': '1',
}
for k in ['TERM']:
    if os.environ.get(k):
        env[k] = os.environ[k]
# The repo toolchain (Go, pnpm) lives in image ENV, which execvpe below would drop.
env.update(spec.get('env') or {})

cmd = ['codex', *spec['globalFlags']]
for c in spec['cliConfig']:
    cmd += ['-c', c]
resume = os.environ.get('AGENT_RESUME', '').strip()
cmd += ['exec'] + (['resume'] if resume else [])
cmd += [*spec['execFlags'], '-m', spec['model']]
if resume:
    cmd += [resume]
cmd += ['-']

sys.stderr.write('agent_entry_codex: argv=%s\n' % json.dumps(cmd))
sys.stderr.flush()
os.chdir('/work')
os.execvpe(cmd[0], cmd, env)
