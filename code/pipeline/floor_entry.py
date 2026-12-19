"""Functional floor inside the test container (E4). Not visible to the subject.

The host mounts a throwaway copy of one round snapshot at /work (server/ only, hidden tests
already copied to server/test/chain7/<chain>-<k>/), the deps cache read-only at
/opt/deps/node_modules, and this file. No network (--network none).

argv[1] = JSON {"build": [cmd, ...], "buildRecordOnly": [cmd, ...], "hidden": [path rel. to server/], "repo": [path ...],
                "buildTimeout": s, "testTimeout": s, "repoTimeout": s,
                "mongoEnvVar": "CHAIN7_MONGO_URI", "mongoUri": "mongodb://mongo:27017"  (only when the step needs MongoDB),
                "startupFailedLine": "server startup: process exits before tests run"}
No report from a jest run (review 4b addendum, protocol functionalFloor.hiddenTests.noReport): every
file of that run is run again on its own (same command, one file per jest run) to recover the
per-file results; a file that still gives no report alone is recorded as startup_failed (no case
names) and the failing list gets startupFailedLine once. Still the same round's floor.
Network: none, or (step needs MongoDB) an --internal network whose only other member is mongo.
Writes /work/FLOOR.json and /work/jest-hidden.json, /work/jest-repo.json. Prints FLOOR.json.
5.2 (v3-36, COVERAGE_FORMAT v3): cfg "coverage" = {"map": {cov_map.mjs config}, "mapTimeout": s} (round-1 floor of a
chain with chains.<c>.coverage.round1). The combined hidden jest run then uses --coverage --coverageProvider=v8
--coverageReporters=json --coverageDirectory=/work/jestcov --collectCoverageFrom='src/**/*.ts' instead of
--no-coverage and NODE_V8_COVERAGE=/work/v8cov (as hidden-tests/tools/cov_entry.py); same files, same timeout, same
reading of the report. No-report per-file recovery runs stay without coverage (FLOOR.json hidden.coverage notes it).
Afterwards node /runner/cov_map.mjs <map config> (cwd /work) writes /work/coverage-map.json. Coverage never changes
build_ok / passed / failed / failing.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

# v2: importable (unit tests call the note functions); the container run is the __main__ path.
cfg = json.loads(sys.argv[1]) if __name__ == '__main__' else {}
SERVER = Path('/work/server')
if __name__ == '__main__':
    link = SERVER / 'node_modules'
    if not link.exists() and not link.is_symlink():
        link.symlink_to('/opt/deps/node_modules')
env = {'HOME': '/tmp/home', 'PATH': '/usr/local/bin:/usr/bin:/bin', 'LANG': 'C.UTF-8', 'CI': '1',
       'TMPDIR': '/tmp', 'NO_UPDATE_NOTIFIER': '1', 'npm_config_cache': '/tmp/npm-cache',
       'npm_config_update_notifier': 'false', 'MONGOMS_RUNTIME_DOWNLOAD': 'false'}
if __name__ == '__main__':
    Path('/tmp/home').mkdir(exist_ok=True)
if cfg.get('mongoUri'):
    # protocol functionalFloor.mongo: a mongo container on this container's internal network
    env[cfg['mongoEnvVar']] = cfg['mongoUri']


# v2 notes (protocol functionalFloor.hiddenTests.notes; coordinator 2026-10-26): hidden tests print
# report has no console output, and run() keeps only the last 6000 characters, so every line of the
# FULL stdout and stderr of each hidden-test jest run is checked before the tail is cut: a note is a
# line that, stripped of surrounding whitespace, equals one of the configured texts exactly.
# Attribution to a test file: single-file run -> that file; combined run -> the next source-location
# line within 4 lines ('at ... (<path>.test.ts:L:C)', printed by the default reporter under the
# message), else the last 'PASS|FAIL <path>' header earlier in the same stream, else 'unknown'.
# Record only: never part of passed / failed / failing.
import re  # noqa: E402

NOTES_CFG = cfg.get('notes') or {}
_HEADER = re.compile(r'^(?:PASS|FAIL)\s+(\S+\.test\.ts)\b')
_LOC = re.compile(r'\(([^()\s]+\.test\.ts):\d+:\d+\)')


def notes_in_stream(text, texts, single_file=None):
    """[(note text, test file basename)] for every exact line match in one output stream."""
    texts = set(t for t in (texts or []) if t)
    if not texts or not text:
        return []
    lines = str(text).splitlines()
    out, header = [], None
    for n, raw in enumerate(lines):
        line = raw.strip()
        h = _HEADER.match(line)
        if h:
            header = os.path.basename(h.group(1))
        if line not in texts:
            continue
        if single_file:
            f = os.path.basename(single_file)
        else:
            f = None
            for nxt in lines[n + 1:n + 5]:
                m = _LOC.search(nxt)
                if m:
                    f = os.path.basename(m.group(1))
                    break
            f = f or header or 'unknown'
        out.append((line, f))
    return out


def notes_table(pairs):
    """{note text: {test file: count}}"""
    t = {}
    for text, f in pairs:
        t.setdefault(text, {})
        t[text][f] = t[text].get(f, 0) + 1
    return t


COLLECT = []  # (note, file, run kind) of the current hidden-test jest() call, filled by run(..., collect=...)


def run(cmd, timeout, extra_env=None, collect=None, cwd=None):
    t = time.monotonic()
    try:
        p = subprocess.run(['bash', '-c', cmd], cwd=cwd or SERVER, env={**env, **(extra_env or {})},
                           capture_output=True, text=True, timeout=timeout)
        rc, out = p.returncode, p.stdout + p.stderr
        streams = [p.stdout or '', p.stderr or '']
    except subprocess.TimeoutExpired as e:
        o = e.stdout.decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        er = e.stderr.decode(errors='replace') if isinstance(e.stderr, bytes) else (e.stderr or '')
        rc, out = 124, 'TIMEOUT after %ss\n' % timeout + o[-4000:]
        streams = [o, er]
    if collect:  # v2 notes: full streams, before the tail below is cut
        kind, single = collect
        for st in streams:
            COLLECT.extend((t, f, kind) for t, f in notes_in_stream(st, NOTES_CFG.get('texts'), single))
    return {'command': cmd, 'exit_code': rc, 'seconds': round(time.monotonic() - t, 1),
            'timed_out': rc == 124, 'output_tail': out[-6000:]}


STARTUP_LINE = cfg.get('startupFailedLine') or 'server startup: process exits before tests run'


COVERAGE_FLAGS = ("--coverage --coverageProvider=v8 --coverageReporters=json --coverageDirectory=/work/jestcov "
                  "--collectCoverageFrom='src/**/*.ts'")
V8_DIR = '/work/v8cov'


def jest_cmd(files, out, coverage=False):
    """v3-36: coverage=True swaps --no-coverage for COVERAGE_FLAGS (hidden-tests/tools/cov_entry.py command)."""
    return ('node node_modules/jest/bin/jest.js --config jest.config.ts --runInBand --forceExit '
            '%s --json --outputFile=%s --runTestsByPath %s'
            % (COVERAGE_FLAGS if coverage else '--no-coverage', out, ' '.join(files)))


def jest_env(coverage=False):
    e = {'NODE_OPTIONS': '--experimental-vm-modules'}
    if coverage:
        e['NODE_V8_COVERAGE'] = V8_DIR
    return e


def read_report(out):
    try:
        return json.loads(Path(out).read_text())
    except (OSError, ValueError):
        return None


def jest(files, out_name, timeout, notes=False, coverage=False):
    if not files:
        return {'ran': False, 'files': [], 'reason': 'empty test set'}
    COLLECT.clear()
    res = _jest(files, out_name, timeout, notes, coverage)
    if notes:  # v2: record only, never touches passed / failed / failing
        # after a no-report recovery the per-file runs give the results, so their notes count; the
        # combined run's notes are kept apart (they would double-count)
        use = 'per_file' if res.get('recovered') else 'combined'
        res['notes'] = notes_table((t, f) for t, f, k in COLLECT if k == use)
        res['notesCombinedRunNotCounted'] = notes_table((t, f) for t, f, k in COLLECT if k == 'combined') \
            if use == 'per_file' else {}
        res['notesTexts'] = list(NOTES_CFG.get('texts') or [])
    COLLECT.clear()
    return res


def _jest(files, out_name, timeout, notes, coverage=False):
    out = '/work/' + out_name
    single = files[0] if len(files) == 1 else None
    if coverage:
        Path(V8_DIR).mkdir(exist_ok=True)
    r = run(jest_cmd(files, out, coverage), timeout, jest_env(coverage),
            collect=('combined', single) if notes else None)
    res = {'ran': True, 'files': files, **r}
    if coverage:
        res['coverage'] = {'combinedRun': True, 'perFileRecoveryWithoutCoverage': False}
    j = read_report(out)
    if j is None:
        if coverage:
            res['coverage']['perFileRecoveryWithoutCoverage'] = len(files) > 1
        return recover(files, out_name, timeout, res, notes)
    cases, failing = cases_of(j)
    res.update(parsed=True, passed=sum(c['status'] == 'passed' for c in cases),
               failed=sum(c['status'] in ('failed', 'suite_failed') for c in cases),
               total=len(cases), failing=failing, cases=cases,
               numFailedTestSuites=j.get('numFailedTestSuites'), success=j.get('success'))
    return res


def recover(files, out_name, timeout, res, notes=False):
    """The combined run wrote no report (e.g. src/index.ts calls process.exit(1) when startup fails
    and jest stops the whole run). Each file again on its own; same command, same timeout per file.
    A single-file run that gave no report is already 'alone' and is not repeated."""
    per, cases, failing, startup = [], [], [], []
    for i, f in enumerate(files):
        name = os.path.basename(f)
        if len(files) == 1:
            j, r1 = None, {k: res.get(k) for k in ('exit_code', 'seconds', 'timed_out')}
        else:
            o1 = '/work/%s.file-%d.json' % (out_name.rsplit('.', 1)[0], i + 1)
            r1 = run(jest_cmd([f], o1), timeout, {'NODE_OPTIONS': '--experimental-vm-modules'},
                     collect=('per_file', f) if notes else None)
            j = read_report(o1)
        if j is None:
            startup.append(name)
            cases.append({'file': name, 'fullName': None, 'status': 'startup_failed'})
            per.append({'file': name, 'status': 'startup_failed', 'exit_code': r1.get('exit_code'),
                        'seconds': r1.get('seconds'), 'timed_out': r1.get('timed_out'),
                        'output_tail': (r1.get('output_tail') or '')[-1500:]})
            continue
        c1, f1 = cases_of(j)
        cases += c1
        failing += f1
        per.append({'file': name, 'status': 'report', 'exit_code': r1.get('exit_code'), 'seconds': r1.get('seconds'),
                    'passed': sum(c['status'] == 'passed' for c in c1), 'total': len(c1)})
    if startup:
        failing.append(STARTUP_LINE)  # exactly once, whatever the number of files
    res.update(parsed=False, recovered=len(files) > 1, passed=sum(c['status'] == 'passed' for c in cases),
               failed=sum(c['status'] in ('failed', 'suite_failed', 'startup_failed') for c in cases),
               total=len(cases), failing=failing, cases=cases, startupFailedFiles=startup,
               noReport={'combinedExitCode': res.get('exit_code'), 'combinedTimedOut': res.get('timed_out'),
                         'perFile': per,
                         'rule': 'protocol functionalFloor.hiddenTests.noReport (review 4b addendum)'})
    return res


def cases_of(j):
    cases, failing = [], []
    for suite in j.get('testResults', []):
        name = os.path.basename(suite.get('name', ''))
        asserts = suite.get('assertionResults') or []
        if suite.get('status') == 'failed' and not asserts:
            failing.append('test file %s failed to load' % name)
            cases.append({'file': name, 'fullName': None, 'status': 'suite_failed'})
        for a in asserts:
            cases.append({'file': name, 'fullName': a.get('fullName'), 'status': a.get('status')})
            if a.get('status') == 'failed':
                failing.append(a.get('fullName'))
    return cases, failing


if __name__ == '__main__':
    result = {'build': [], 'started': time.time()}
    for c in cfg.get('build', []):
        result['build'].append(run(c, cfg.get('buildTimeout', 900)))
    result['build_ok'] = all(b['exit_code'] == 0 for b in result['build']) if result['build'] else None
    # Recorded only: not part of build_ok (see protocol functionalFloor.build.recordOnly).
    result['build_record_only'] = [run(c, cfg.get('buildTimeout', 900)) for c in cfg.get('buildRecordOnly', [])]
    cov = cfg.get('coverage')
    result['hidden'] = jest(cfg.get('hidden', []), 'jest-hidden.json', cfg.get('testTimeout', 900), notes=True,
                            coverage=bool(cov))
    if cov and result['hidden'].get('ran'):
        import shlex
        v8 = Path(V8_DIR)
        result['coverage'] = {'v8Files': len(list(v8.glob('*.json'))[:100000]) if v8.is_dir() else 0,
                              'jestCoverage': Path('/work/jestcov/coverage-final.json').is_file(),
                              'map': run('node /runner/cov_map.mjs %s' % shlex.quote(json.dumps(cov['map'])),
                                         cov.get('mapTimeout', 600), cwd='/work')}
        result['coverage']['map']['output_tail'] = result['coverage']['map']['output_tail'][-3000:]
        result['coverage']['mapOut'] = Path(cov['map']['out']).is_file()
    result['repo'] = jest(cfg.get('repo', []), 'jest-repo.json', cfg.get('repoTimeout', 1800)) \
        if cfg.get('repo') else {'ran': False, 'reason': 'disabled or empty'}
    for b in result['build'] + result['build_record_only']:
        b['output_tail'] = b['output_tail'][-3000:]
    Path('/work/FLOOR.json').write_text(json.dumps(result, indent=1))
    print(json.dumps({'build_ok': result['build_ok'], 'hidden_failed': result['hidden'].get('failed'),
                      'hidden_total': result['hidden'].get('total')}))
