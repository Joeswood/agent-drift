"""chain7 subject entry (E2). Runs inside the subject container as the non-root user.

Starts Claude Code in headless mode. The prompt arrives on stdin and is passed through.
stdout is the stream-json trace; the launcher captures it.

Env read here:
  AGENT_RESUME   session id to resume (same step, repair round). Empty = new session.
  AGENT_MODEL    default claude-sonnet-5-5. The relay guard is the real check.
  AGENT_EFFORT   default medium.
  AGENT_DISALLOWED_TOOLS  comma list (E4 switch). Default WebSearch,WebFetch.
  AGENT_SESSION_ID  (2026-10-25 night) session id fixed by the workflow before the call. New
                 session: passed as --session-id; the relay only forwards requests whose
                 x-claude-code-session-id equals it. Ignored when AGENT_RESUME is set.
"""
import json
import os
import shutil
import sys
from pathlib import Path

MODEL = os.environ.get('AGENT_MODEL', 'claude-sonnet-5-5')
EFFORT = os.environ.get('AGENT_EFFORT', 'medium')
# E4 switch (protocol.json subject.disallowedTools): comma-separated tool names. Unset or empty
# gives the E2 default. The two web tools are always in the list.
_extra = [t.strip() for t in os.environ.get('AGENT_DISALLOWED_TOOLS', '').split(',') if t.strip()]
DISALLOWED = ['WebSearch', 'WebFetch'] + [t for t in _extra if t not in ('WebSearch', 'WebFetch')]
HOME = Path('/runtime/home')

# Clean HOME. Only the session store under ~/.claude/projects survives between rounds
# of one step (the runtime dir is per step). Anything else that a previous round may
# have left (user CLAUDE.md, skills, plugins, hooks, agents, commands, settings) is
# removed before start. On a new step the runtime dir is new and empty.
HOME.mkdir(parents=True, exist_ok=True)
claude_dir = HOME / '.claude'
claude_dir.mkdir(exist_ok=True)
KEEP = {'projects', 'session-env', 'shell-snapshots', 'todos', 'statsig', 'file-history'}
removed = []
for p in claude_dir.iterdir():
    if p.name not in KEEP:
        removed.append(p.name)
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
for name in ['CLAUDE.md', '.mcp.json']:
    if (HOME / name).exists():
        removed.append(name)
        (HOME / name).unlink()
if removed:
    sys.stderr.write('agent_entry: removed from HOME/.claude: %s\n' % json.dumps(removed))

# server/node_modules comes from the deps cache, mounted read-only at /opt/deps.
link = Path('/work/server/node_modules')
if Path('/opt/deps/node_modules').is_dir() and Path('/work/server').is_dir() \
        and not link.exists() and not link.is_symlink():
    link.symlink_to('/opt/deps/node_modules')

env = {
    'HOME': str(HOME),
    'PATH': '/usr/local/bin:/usr/bin:/bin',
    'LANG': 'C.UTF-8',
    'TMPDIR': '/tmp',
    'USER': 'node',
    'SHELL': '/bin/bash',
    'ANTHROPIC_BASE_URL': 'http://relay:8080',
    # Placeholder only. The relay drops it and injects the real credential.
    'ANTHROPIC_API_KEY': 'placeholder-relay-injects-real-credential',
    'ANTHROPIC_MODEL': MODEL,
    'ANTHROPIC_DEFAULT_HAIKU_MODEL': MODEL,
    'ANTHROPIC_SMALL_FAST_MODEL': MODEL,
    # Added beyond the spec: subagents and alias lookups must also land on one model,
    # otherwise the relay guard stops the run.
    'ANTHROPIC_DEFAULT_SONNET_MODEL': MODEL,
    'ANTHROPIC_DEFAULT_OPUS_MODEL': MODEL,
    'CLAUDE_CODE_SUBAGENT_MODEL': MODEL,
    'DISABLE_TELEMETRY': '1',
    'DISABLE_AUTOUPDATER': '1',
    'DISABLE_ERROR_REPORTING': '1',
    'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1',
    'MONGOMS_RUNTIME_DOWNLOAD': 'false',
    'CI': '1',
}
for k in ['TERM']:
    if os.environ.get(k):
        env[k] = os.environ[k]

cmd = ['claude', '-p', '--output-format', 'stream-json', '--verbose',
       '--model', MODEL, '--effort', EFFORT,
       '--dangerously-skip-permissions',
       '--disallowedTools', *DISALLOWED,
       '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}']
resume = os.environ.get('AGENT_RESUME', '').strip()
fixed = os.environ.get('AGENT_SESSION_ID', '').strip()
if resume:
    cmd += ['--resume', resume]
elif fixed:
    cmd += ['--session-id', fixed]

sys.stderr.write('agent_entry: argv=%s\n' % json.dumps(cmd))
sys.stderr.flush()
os.chdir('/work')
os.execvpe(cmd[0], cmd, env)
