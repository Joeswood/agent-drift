"""Builds model-catalog.gpt-6-luna.json from the Codex CLI's own built-in catalog.

Codex 0.156.1 ships gpt-6-luna with multi_agent_version "v2"; with that, the collaboration
tools (spawn_agent, send_message, wait_agent, ...) are offered to the model even with
features.multi_agent=false and features.multi_agent_v2=false (measured 2026-10-25 with the mock
upstream). The owner disabled sub-agents (OWNER_DECISIONS item 5: Agent), so the catalog the
subject uses is the built-in gpt-6-luna entry with exactly one change: multi_agent_version = null.

Usage (host): python3 -I make_catalog.py <image>
  runs `codex debug models` in the image (--network none), writes
  models.builtin-0.156.1.json (raw) and model-catalog.gpt-6-luna.json (one entry, one change).
"""
# v3-13 startup guard: under next-round/pipeline-v3 only workflow.py runs (5.5); this formal script
# would write to old locations (EXP/runs, formal/, freeze, image tags) or is not part of 5.5.
import pathlib as _v3g_pl  # noqa: E402
if any(_p.name in ('pipeline-v3', 'pipeline-v4', 'pipeline-v6', 'pipeline-v8') and _p.parent.name == 'next-round' for _p in _v3g_pl.Path(__file__).resolve().parents):
    raise SystemExit('refused: %s is disabled under next-round/pipeline-v3, pipeline-v4, pipeline-v6 and pipeline-v8 (use workflow.py only)' % _v3g_pl.Path(__file__).name)
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHANGES = {'multi_agent_version': None}


def main():
    image = sys.argv[1]
    sh = 'export HOME=/tmp/h CODEX_HOME=/tmp/ch; mkdir -p $HOME $CODEX_HOME; codex --version 1>&2; codex debug models'
    r = subprocess.run(['docker', 'run', '--rm', '--name', 'c7-codex-catalog', '--network', 'none', '--memory', '512m',
                        image, 'bash', '-c', sh], capture_output=True, text=True, timeout=120, check=True)
    raw = json.loads(r.stdout)
    (HERE / 'models.builtin-0.156.1.json').write_text(json.dumps(raw, indent=1) + '\n')
    luna = [m for m in raw['models'] if m.get('slug') == 'gpt-6-luna']
    if len(luna) != 1:
        raise SystemExit('gpt-6-luna not in the built-in catalog')
    entry = dict(luna[0])
    entry.update(CHANGES)
    (HERE / 'model-catalog.gpt-6-luna.json').write_text(json.dumps({'models': [entry]}, indent=1) + '\n')
    print(json.dumps({'cli': [l for l in r.stderr.splitlines() if l.startswith('codex-cli')], 'changes': CHANGES}))


if __name__ == '__main__':
    main()
