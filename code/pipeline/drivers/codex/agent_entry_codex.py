"""chain7 subject entry, Codex driver. Runs inside the subject container as the non-root user.

Starts `codex exec` (new session) or `codex exec resume <id>` (same step, next round). The
prompt arrives on stdin and is passed through (`-`). stdout is the --json trace; the launcher
captures it.

Env read here:
  AGENT_CODEX_SPEC  required JSON from driver_codex.codex_spec(): model, globalFlags, execFlags,
                    cliConfig (-c overrides) and codexHomeKeep. Nothing about the model, effort,
                    reasoning summary, provider or features is hard-coded in this file.
  AGENT_RESUME      thread id to resume (same step, repair round). Empty = new session.

Clean state: CODEX_HOME=/runtime/codex, HOME=/runtime/home. Only what `codex exec resume`
needs (sessions, thread databases) survives between rounds of one step; anything a previous
round may have left in CODEX_HOME (config.toml, AGENTS.md, rules, skills, memories, plugins,
prompts, hooks, auth.json) is removed before start. HOME loses .codex and .agents (user skill
locations). On a new step the runtime dir is new and empty.
"""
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

# server/node_modules comes from the deps cache, mounted read-only at /opt/deps.
link = Path('/work/server/node_modules')
if Path('/opt/deps/node_modules').is_dir() and Path('/work/server').is_dir() \
        and not link.exists() and not link.is_symlink():
    link.symlink_to('/opt/deps/node_modules')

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
