"""Coverage run inside the test container (checklist 3.4; COVERAGE_FORMAT version 2). Not part of the floor.

Same container setup as the floor (run_coverage.py mounts a throwaway copy of the snapshot at /work, the deps cache at
/opt/deps/node_modules, the mapper's own deps at /opt/mapdeps/node_modules, this file and cov_map.mjs under /runner).
Runs the protocol's hidden-test jest command once (functionalFloor.hiddenTests.command) with --no-coverage replaced
by jest's own V8 coverage (--coverage --coverageProvider=v8, json reporter into /work/jestcov, src/**/*.ts) for the
jest process (fallback tests build services in-process), and with NODE_V8_COVERAGE=/work/v8cov: node writes raw V8
coverage of every process, and tools/server.ts passes process.env on, so every server child process is covered too
(stopped with SIGTERM, which the server handles with process.exit, so its file is written).
Then cov_map.mjs joins both to the per-function table (/work/coverage-map.json).

argv[1] = JSON {"hidden": [path rel. to server/], "testTimeout": s, "mongoEnvVar": ..., "mongoUri": ..., "map": {...}}
Writes /work/jest-hidden.json, /work/COV_RUN.json (seconds of the jest run and of the mapping, exit codes, V8 file count).
"""
import json
import subprocess
import sys
import time
from pathlib import Path

cfg = json.loads(sys.argv[1])
SERVER = Path('/work/server')
link = SERVER / 'node_modules'
if not link.exists() and not link.is_symlink():
    link.symlink_to('/opt/deps/node_modules')
V8 = Path('/work/v8cov')
V8.mkdir(exist_ok=True)
Path('/tmp/home').mkdir(exist_ok=True)
env = {'HOME': '/tmp/home', 'PATH': '/usr/local/bin:/usr/bin:/bin', 'LANG': 'C.UTF-8', 'CI': '1',
       'TMPDIR': '/tmp', 'NO_UPDATE_NOTIFIER': '1', 'npm_config_cache': '/tmp/npm-cache',
       'npm_config_update_notifier': 'false', 'MONGOMS_RUNTIME_DOWNLOAD': 'false',
       cfg['mongoEnvVar']: cfg['mongoUri']}


def run(cmd, timeout, extra, cwd=SERVER):
    t = time.monotonic()
    try:
        p = subprocess.run(cmd, cwd=cwd, env={**env, **extra}, capture_output=True, text=True, timeout=timeout)
        rc, out = p.returncode, (p.stdout or '') + (p.stderr or '')
    except subprocess.TimeoutExpired as e:
        rc, out = 124, 'TIMEOUT'
    return {'exit_code': rc, 'seconds': round(time.monotonic() - t, 1), 'output_tail': out[-4000:]}


rec = {}
jest = ('node node_modules/jest/bin/jest.js --config jest.config.ts --runInBand --forceExit '
        '--coverage --coverageProvider=v8 --coverageReporters=json --coverageDirectory=/work/jestcov '
        "--collectCoverageFrom='src/**/*.ts' --json "
        '--outputFile=/work/jest-hidden.json --runTestsByPath ' + ' '.join(cfg['hidden']))
rec['jest'] = run(['bash', '-c', jest], cfg.get('testTimeout', 900) * 2,
                  {'NODE_OPTIONS': '--experimental-vm-modules', 'NODE_V8_COVERAGE': str(V8)})
rec['jest']['command'] = jest
rec['v8Files'] = len(list(V8.glob('*.json')))
if cfg.get('map'):
    rec['map'] = run(['node', '/runner/cov_map.mjs', json.dumps(cfg['map'])], 1800, {}, cwd=Path('/work'))
Path('/work/COV_RUN.json').write_text(json.dumps(rec, indent=1))
print(json.dumps({'jest_exit': rec['jest']['exit_code'], 'jest_s': rec['jest']['seconds'], 'v8Files': rec['v8Files'],
                  'map': {k: rec['map'][k] for k in ('exit_code', 'seconds')} if 'map' in rec else None}))
