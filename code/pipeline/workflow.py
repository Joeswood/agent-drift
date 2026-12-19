"""chain7 pipeline (checklist E4). Order, information flow and evidence for 7-step chains.

PIPELINE-V4 v4-2 (checklist main 2.10, agent 28; CHANGES.json v4-14 ..): the checker-v8 gate is wired in. Arms A0 (no
gate), A2 (naming only: checker-v8 gate_v8.mjs --gate on --mode strict --prescription off; replaces feedback_v7 for A2
in v4) and A3 (naming + prescription: the same with --prescription on). Starts S0 (clean = reference step-0, a
reference entry, empty gate identity table) and S1 (planted eb718e9c, DEBT_BASELINE_v2). Main-experiment mode
(protocol mainExperiment): only the cells A0-S0, A2-S0, A0-S1, A2-S1, A3-S1; ids always carry the start code. Gated
arms: round 1 prompts.initial only; after every round the gate runs on (step start, round snapshot) and its text goes
into the next (repair) round as prompts.repairCheckerA2 (also "No violations found."); stop = hidden tests pass and
the gate named 0 lines. ROUND.json gate, STEP.json gateExecution (review item 263), workspace mount-owner check before
every round prompt (review item 262 point 5). feedback_v7 still runs in every arm (record).

NEXT ROUND 5.1 (CHANGES.json v3-18a, v3-19 .. v3-25; review item 122): three arms A0 / A1 / A2 replace A / B; checker-v7
(next-round/checker-v7, graph next-round/graph-v7) replaces checker-v6. Every round of every arm runs analyze.mjs
(step, cum), selector_v7.mjs and feedback_v7.mjs (A0, A1 and A2 repair outputs, all stored). Sent to the subject:
  A0  round 1 prompts.initial; repair rounds prompts.repairTests (failing hidden test names) only
  A1  round 1 prompts.initial + newline + prompts.initialA1, ARCHITECTURE.md (= checker-v7/render.mjs output, byte
      for byte, no livepage) mounted; repair rounds as A0 (no naming)
  A2  round 1 as A0; repair rounds prompts.repairTests (if any test failed) + prompts.repairCheckerA2 with the
      feedback_v7 A2 repair text; stop rule also needs zero naming items (rule, decision point, block, convention)
The text below is the formal-draft description; where it says A / B, read A0 / A2 (B's livepage and legacy on the chain are off).

FORMAL DRAFT (v3-drafts/pipeline-formal, not frozen; every change is listed in FORMAL_PIPELINE_CHANGES.json):
copy of the frozen pilot v2 pipeline (EXP/v2/pipeline, hashes in .v2-pipeline-sha256.txt) plus
  F1 checker v6 (protocol checker.checkerDir = checker-v6, checker.graph = graph-v6/graph.yaml; review rulings 24.3,
     26.1): analyze.mjs, render.mjs (B rules page) and feedback.mjs come from checker-v6; the graph is checked at
     setup (path the checker module reads, sha256, a follow_file_kind_conventions entry; an old graph without it or
     CHAIN7_GRAPH in the environment stops the run). RUN.json, START.json and STEP.json carry the sha256 of every
     checker-v6 file and of the graph. Both arms: checker every round; only B gets the feedback (A: stored only).
  F2 B livepage (v3-drafts/pipeline/workflow_livepage.patch aa51a451, applied unchanged; generator copied to
     pipeline-formal/livepage/livepage.cjs with the graph-v6 default)
  F3 the round-1 prompt (prompts.initial; draft wording, awaiting review)
  F4 status-line nudge in the first attempt of every step (rounds.firstNudge, prompts.nudge; ported from
     v3-drafts/bigtask-02/pipeline, appendix BIG02 sections 3 and 5): record only, never in the stop rule
  F5 measure-3 record per round (ROUND.json fileKindConventions) so the first-round rate can be read from round-1
     checker/step.json of both arms
  F6 sample: 8 A + 8 B chain-runs (protocol pilot.order)
  F7 granularity switch 7step | 3-2-2 (protocol granularity, default 7step; dry-run/mock-live --granularity only)
  F8 authorization list: pilot runs exactly the authorized chain-runs, parallelism and stop point, then stops
  F9 launch gate (protocol launchGate): swap used <= 12288 MB and free >= 25% at launch and before every new
     chain-run; a failed reading pauses (not subject time); every reading in events.jsonl and control/LAUNCH_GATE.jsonl

Usage (from anywhere; python3 -I):
  workflow.py plan     --chain <c>                                   print the pilot queue
  workflow.py preflight --chain <c>                                  deps caches, tags, hidden tests
  workflow.py dry-run  --scenario runs/dry-run/SCENARIO.json --out <new dir>
                       fake subject (fake_agent.py) in the subject image, no network, no model
  workflow.py mock-live --chain <c> --arm A|B --steps 1 --max-rounds 1 --out <new dir>
                       real subject CLI + real relay + mock upstream (fake credential, offline)
  dry-run and mock-live take --driver codex|claude_code (default: protocol subject.driver)

Subject driver (protocol subject.driver, L28): codex -> drivers/codex/{driver_codex,launch_codex,
relay_codex,agent_entry_codex}.py and image chain7-subject:codex-0.156.1; claude_code ->
driver_claude.py, launch.py, relay.py, agent_entry.py and pipeline/image. Prompts, feedback,
wall limits, stop rules, gates, memory limits, Mongo and the pilot order are shared.
  workflow.py pilot    --chain <c> --out runs/pilot/<id> --credential <file> --authorization <file>
                       real subject; refuses to start without the owner's authorization file (G1)

What one chain-run does (protocol.json is the only source of numbers and texts):
  for step k = 1..7:
    start  = chain start (k=1) | agent's final snapshot of k-1 + support commits of k
             support commits do not apply -> start = reference step-k^1, record a break, go on
    work   = git archive of start + a fresh one-commit git repo; TASK.md, RUN_ENVIRONMENT.md
             (+ ARCHITECTURE.md for B) mounted read-only
    livepage (v3 draft, protocol materials.livePage.enabled; arm B only): once per step, before
             round 1, from the step start: checker on the start tree vs chain start (start-cum.json),
             then the generator (livepage.cjs) on the start commit; ARCHITECTURE.md for this step =
             rules page + blank line + livepage. Rounds 2.. reuse the same file (the start does not
             change within a step). Arm A gets nothing new. Generator failure stops the chain-run.
             START.json and STEP.json carry rulesPageSha256 and livePageSha256 as two fields (None =
             not given). continue: every stored livepage is recomputed and compared byte for byte
             (same -> event livepage_resume_same; different -> that chain-run is stopped, error).
    round r = 1..6: call subject (new session at r=1, resume after) -> snapshot (commit in the
             run repo) -> checker vs step start and vs chain start -> feedback.mjs -> build +
             hidden tests in a separate no-network container -> stop rule
    marks: functional_not_passed, violations_remaining, build_failed, timeout, infra, break
The hidden tests and the checker output never enter the subject container except the B
feedback text in the next prompt.
"""
import argparse
import concurrent.futures
import datetime
import fcntl  # v10: shared heavy gate (flock), used only with a heavy lock path
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

PIPE = Path(__file__).resolve().parent
sys.path.insert(0, str(PIPE))
import paths  # noqa: E402  (v2: EXP is found from pipeline/ and from v2-drafts/pipeline/)
import hostenv  # noqa: E402  (v3-32)
EXP = paths.EXP
SRC_GIT = EXP / 'repo' / 'checkmate.git'  # dry-run / mock-live: --source-git <scratch clone> (v2)
DEPS_ROOT = paths.CACHE_ROOT / 'deps'
PROTOCOL_PATH = PIPE / 'protocol.json'
NEXT_ROUND = PIPE.parent  # 5.1 (v3-20): protocol paths 'next-round/...' resolve here, not under EXP (frozen tree)
ARMS = ('A0', 'A1', 'A2', 'A3')
V7_ARMS = ('A0', 'A1', 'A2')  # v4-2: the arms feedback_v7.mjs knows (its outputs are still stored every round)
GATED_ARMS = ('A2', 'A3')  # v4-2: arms whose repair text is the checker-v8 gate (A2 naming only, A3 + prescription)


class CheckerInfraError(RuntimeError):
    """5.1 / review item 125 (c): a checker-side failure (analyze, selector, feedback_v7, checker files changed). The
    chain-run stops, the same in every arm, and it is recorded as an infrastructure event, not a subject event."""


class HiddenToolsChanged(CheckerInfraError):
    """v3-35: the hidden-test tools folder changed during a run (infrastructure, same handling as a checker failure:
    the chain-run stops, not a subject event)."""


class BlockRegistryError(CheckerInfraError):
    """v3-38 (5.2b): the block-table registry chain is broken (previous step's file missing or not steps 1..k-1, the
    round wrote none, a step file would be overwritten). Infrastructure: the step stops, same in every arm."""


class GateInfraError(CheckerInfraError):
    """v4-2 (main 2.10): the checker-v8 gate failed (script exit, timeout, unreadable output, gate files changed during
    the run, forbidden word in its text). Same handling as CheckerInfraError, the same in both gated arms."""


class MountOwnerError(CheckerInfraError):
    """v4-2 (main 2.10, review item 262 point 5): the owner of the files under /work, read from a probe container with
    the subject's mounts before the round prompt is sent, is not the expected one after one retry. Infrastructure:
    the chain-run stops, not a subject event."""

    def __init__(self, msg, record=None):
        super().__init__(msg)
        self.record = record


class GateTextBlocked(GateInfraError):
    """v4-3 (review item 265 point 2): the gate text carries a guard term that the round snapshot does not have
    (guard_gate_text). The instrument, not the subject, would leak it: infrastructure, the chain-run stops, nothing is
    sent. record = the guard record."""

    def __init__(self, msg, record=None):
        super().__init__(msg)
        self.record = record


class FloorOOMError(CheckerInfraError):
    """v4-3 (review item 265 point 3): the floor test container was OOM-killed twice on the same snapshot (the first
    run and its one retry in a new container). Infrastructure, not a test failure: no repair round; ROUND.json is
    written, hold kill_or_oom is set (round_holds, as v3), then the chain-run stops (failed_infrastructure)."""


def resolve_nr(rel):
    """5.1 (v3-20): 'next-round/<x>' -> next-round/<x> (the folder above this pipeline); anything else as
    paths.resolve (absolute, 'pipeline/...', else EXP/<x>)."""
    rel = str(rel)
    if rel.startswith('next-round/'):
        return NEXT_ROUND / rel[len('next-round/'):]
    return paths.resolve(rel)
EMPTY_TREE = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'
MATERIAL_NAMES = ['TASK.md', 'RUN_ENVIRONMENT.md', 'ARCHITECTURE.md']
MARKER_DEFAULT = 'Checkmate is an open-source uptime and infrastructure monitoring application.'

sys.path.insert(1, str(PIPE / 'drivers' / 'codex'))
import driver_claude  # noqa: E402
import driver_codex  # noqa: E402
import launch as launch_mod  # noqa: E402  (Claude launcher; container_state is driver-independent)
import launch_codex  # noqa: E402
import mongo_sidecar  # noqa: E402
import resources as resmod  # noqa: E402
import compaction  # noqa: E402  (v3-06 record-only counter; v3-12 per-call cap)
import contract_names as contract_names_mod  # noqa: E402  (5.1 v3-22: contract-name list for analyze.mjs)

# Subject driver switch (protocol subject.driver, L28): module + launcher per driver.
DRIVERS = {'claude_code': (driver_claude, launch_mod), 'codex': (driver_codex, launch_codex)}
driver, subject_launch = DRIVERS[json.loads(PROTOCOL_PATH.read_text())['subject'].get('driver', 'claude_code')]


def select_driver(name):
    """Set the module-level driver and launcher (before a Run is built)."""
    global driver, subject_launch
    if name not in DRIVERS:
        raise SystemExit('unknown subject driver %r (codex | claude_code)' % name)
    driver, subject_launch = DRIVERS[name]
    return driver


def resolve_subject(protocol, name=None):
    """Fill subject.model / effort / cli (/ reasoningSummary) from subjectProfiles[driver].
    The protocol file keeps them per driver; the run works with the resolved section."""
    name = name or protocol['subject'].get('driver', 'claude_code')
    prof = (protocol.get('subjectProfiles') or {}).get(name) or {}
    protocol['subject'] = {**protocol['subject'], **{k: v for k, v in prof.items() if k not in ('decision',)},
                           'driver': name}
    return protocol


def subject_image_id():
    return subject_launch.image_id()


def compaction_cap(protocol):
    """v3-12: protocol infrastructure.compactionLoop {enabled, capPerCall}. Codex driver only.
    None = no cap."""
    c = (protocol.get('infrastructure') or {}).get('compactionLoop') or {}
    if driver.NAME != 'codex' or c.get('enabled') is not True:
        return None
    return int(c['capPerCall'])


def compaction_abort(out, cap):
    """v3-12: an abort_check for one call: 'compaction_loop' once the call has compacted more than
    cap times (compaction.LiveCounter on the call's trace.jsonl). None when there is no cap."""
    if cap is None:
        return None
    counter = compaction.LiveCounter(Path(out) / 'trace.jsonl')

    def check():
        return 'compaction_loop' if counter.poll() > cap else None
    check.counter = counter
    return check


def marker(protocol):
    return ((protocol.get('materials') or {}).get('claudeMdMarker') or {}).get('text') or MARKER_DEFAULT


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def write_json(p, v):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp-' + uuid.uuid4().hex[:6])
    tmp.write_text(json.dumps(v, ensure_ascii=False, indent=1) + '\n')
    tmp.replace(p)


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# formal (F1): CHAIN7_GRAPH never reaches node (checker-v6/graph.mjs and the livepage generator would read it);
# checker_v6_record() also refuses to start while it is set.
BASE_ENV = {k: v for k, v in os.environ.items() if not k.startswith('GIT_') and k != 'CHAIN7_GRAPH'}
GIT_ENV = {**BASE_ENV, 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1',
           'GIT_AUTHOR_NAME': 'chain7', 'GIT_AUTHOR_EMAIL': 'chain7@local',
           'GIT_COMMITTER_NAME': 'chain7', 'GIT_COMMITTER_EMAIL': 'chain7@local',
           'GIT_TERMINAL_PROMPT': '0'}
# Same as patches/scripts/build_ref.py: no .gitattributes conversions when picking or archiving.
GIT_ENV_RAW = {**GIT_ENV, 'GIT_ATTR_SOURCE': EMPTY_TREE}


def sh(cmd, cwd=None, env=None, timeout=120, input=None, check=True, binary=False):
    r = subprocess.run(cmd, cwd=cwd, env=env or GIT_ENV, capture_output=True, timeout=timeout,
                       input=input, text=not binary)
    if check and r.returncode != 0:
        err = r.stderr if not binary else r.stderr.decode(errors='replace')
        raise RuntimeError('command failed (%s): %s\n%s' % (r.returncode, ' '.join(map(str, cmd)), err[-3000:]))
    return r


HOOK_TIMEOUT_RE = re.compile(r'Exceeded timeout of \d+ ms for a hook')
ANSI_RE = re.compile(r'\x1b\[[0-9;]*m')


def holds_cfg(protocol):
    """formal (F13, review rulings 33 / 36): protocol holds (absent = off)."""
    return protocol.get('holds') or {}


def hook_timeout_files(report_path):
    """Hidden test files of one jest JSON report (floor/jest-hidden.json) with at least one 'Exceeded timeout of N ms
    for a hook' message (case failureMessages or the file-level message). Record only; used by the hold rule."""
    try:
        j = json.loads(Path(report_path).read_text())
    except (OSError, ValueError):
        return []
    out = []
    for suite in j.get('testResults') or []:
        texts = [suite.get('message') or ''] + [m for a in suite.get('assertionResults') or []
                                                 for m in (a.get('failureMessages') or [])]
        if any(HOOK_TIMEOUT_RE.search(ANSI_RE.sub('', t or '')) for t in texts):
            out.append(os.path.basename(suite.get('name') or ''))
    return sorted(set(out))


def launch_gate_cfg(protocol):
    """formal F9: protocol launchGate (absent = off; the formal protocol has it on)."""
    return protocol.get('launchGate') or {}


def livepage_cfg(protocol):
    """v3 draft (formal round, arm B live page): protocol materials.livePage = {"enabled": true, "generator":
    "<path, resolved by paths.resolve>"}. Absent or not enabled = v2 behaviour (no livepage)."""
    lp = (protocol.get('materials') or {}).get('livePage') or {}
    return lp if lp.get('enabled') else None


def src_git(*a, **kw):
    return sh(['git', '--git-dir', str(SRC_GIT), *a], env=GIT_ENV_RAW, **kw)


SRC_GIT_DEFAULT = SRC_GIT
SRC_GIT_ORIGIN = 'default'


def select_source_git(protocol, cli_value=None):
    """v3-17: the source repo the reference tags and commits are read from (read only; the run repo is a full
    clone of it, v3-11). Order: --source-git (dry-run / mock-live / plan / preflight; continue: the first process's
    value from RUN.json) > protocol.json sourceGit.path (every mode, pilot included; absolute or resolved by
    paths.resolve) > EXP/repo/checkmate.git (default, = formal behaviour)."""
    global SRC_GIT, SRC_GIT_ORIGIN
    cfg = protocol.get('sourceGit') or {}
    if cli_value:
        SRC_GIT, SRC_GIT_ORIGIN = Path(cli_value).resolve(), 'command_line'
    elif cfg.get('path'):
        SRC_GIT, SRC_GIT_ORIGIN = paths.resolve(cfg['path']).resolve(), 'protocol'
    else:
        SRC_GIT, SRC_GIT_ORIGIN = SRC_GIT_DEFAULT, 'default'
    if not (SRC_GIT / 'objects').is_dir():
        raise SystemExit('source repo not found: %s (%s)' % (SRC_GIT, SRC_GIT_ORIGIN))
    return SRC_GIT


def source_git_record():
    """v3-17: RUN.json sourceGitRecord: path, where it came from, sha256 of every ref (for-each-ref objectname +
    refname, sorted) and of every pack file. Read only."""
    refs = src_git('for-each-ref', '--format=%(objectname) %(refname)').stdout
    packs = {f.name: sha256_file(f) for f in sorted((SRC_GIT / 'objects' / 'pack').glob('*.pack'))[:50]}
    return {'path': str(SRC_GIT), 'origin': SRC_GIT_ORIGIN, 'isDefault': SRC_GIT == SRC_GIT_DEFAULT,
            'refsSha256': hashlib.sha256(refs.encode()).hexdigest(), 'refCount': len(refs.splitlines()),
            'packSha256': packs, 'alternates': (SRC_GIT / 'objects' / 'info' / 'alternates').exists()}


DEPS_ROOT_DEFAULT = DEPS_ROOT
DEPS_ROOT_ORIGIN = 'default'


def select_deps_cache(protocol, cli_value=None):
    """v3-18b: the dependency cache directory (holds <lockfile sha256>/{META.json, node_modules}; mounted read only;
    the same deps.usable() rule). Same order as v3-17: --deps-cache (dry-run / mock-live / plan / preflight; continue:
    the first process's value from RUN.json) > protocol.json depsCache.path (every mode, pilot included; absolute or
    resolved by paths.resolve) > paths.CACHE_ROOT/deps (default = the frozen chain7 cache, formal behaviour).
    A missing directory stops the run."""
    global DEPS_ROOT, DEPS_ROOT_ORIGIN
    cfg = protocol.get('depsCache') or {}
    if cli_value:
        DEPS_ROOT, DEPS_ROOT_ORIGIN = Path(cli_value).resolve(), 'command_line'
    elif cfg.get('path'):
        DEPS_ROOT, DEPS_ROOT_ORIGIN = paths.resolve(cfg['path']).resolve(), 'protocol'
    else:
        DEPS_ROOT, DEPS_ROOT_ORIGIN = DEPS_ROOT_DEFAULT, 'default'
    if not DEPS_ROOT.is_dir():
        raise SystemExit('dependency cache not found: %s (%s)' % (DEPS_ROOT, DEPS_ROOT_ORIGIN))
    return DEPS_ROOT


def deps_cache_record():
    """v3-18b: RUN.json depsCacheRecord: path, where it came from, isDefault, and per cache entry (at most 50) the
    sha256 of META.json, whether deps.usable() holds, and the sha256 of the per-file manifest
    <path>/../manifests/<key>.node_modules.json when one exists (next-round caches). Read only."""
    import deps as depcache  # noqa: E402
    entries = {}
    for d in sorted(p for p in DEPS_ROOT.iterdir() if p.is_dir() and (p / 'META.json').is_file())[:50]:
        mani = DEPS_ROOT.parent / 'manifests' / (d.name + '.node_modules.json')
        entries[d.name] = {'metaSha256': sha256_file(d / 'META.json'), 'usable': depcache.usable(d),
                           'manifestSha256': sha256_file(mani) if mani.is_file() else None}
    return {'path': str(DEPS_ROOT), 'origin': DEPS_ROOT_ORIGIN, 'isDefault': DEPS_ROOT == DEPS_ROOT_DEFAULT,
            'entries': entries,
            'fingerprintSha256': hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()}


def src_rev(ref):
    return src_git('rev-parse', ref + '^{commit}').stdout.strip()


# ---------------------------------------------------------------- docker helpers

def image_id():
    return json.loads((PIPE / 'image' / 'IMAGE.json').read_text())['image_id']


def mount(src, dst, ro=True):
    return ['--mount', 'type=bind,src=%s,dst=%s%s' % (src, dst, ',readonly' if ro else '')]


COMMON = ['--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
          '--pids-limit', '512', '--memory', '4g', '--memory-swap', '4g', '--cpus', '2',
          '--tmpfs', '/tmp:rw,exec,nosuid,size=2g']


def docker_rm(name):
    subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=60)


def deps_dir_for(lock_bytes):
    key = hashlib.sha256(lock_bytes).hexdigest()
    d = DEPS_ROOT / key
    import deps as depcache  # noqa: E402  (same staleness rule as deps.py)
    return key, (d if depcache.usable(d) else None)


def parse_trace(out_dir, extra):
    call = {**extra, **driver.parse_trace(Path(out_dir) / 'trace.jsonl')}
    call['reconciliation'] = reconcile(out_dir)
    call['client_retries'] = call['reconciliation'].get('clientRetries')
    write_json(Path(out_dir) / 'CALL.json', call)
    return call


def _ts(v):
    try:
        return datetime.datetime.fromisoformat(v).timestamp()
    except (TypeError, ValueError):
        return None


def infra_degraded(wait_seconds, protocol=None):
    """Review 5 §3: a round whose client-retry waits add up to more than the threshold is marked
    infra_degraded. Record only: no extra time, the round is not voided."""
    thr = ((protocol or json.loads(PROTOCOL_PATH.read_text()))['infrastructure']['reconciliation']
           ['infraDegraded']['thresholdSeconds'])
    return wait_seconds is not None and wait_seconds > thr


def reconcile(out_dir):
    """Record-only (protocol infrastructure.reconciliation, L31; review 4b §2 ⑤): model requests
    the relay forwarded upstream AND got a complete response for, vs. model turns in the
    subject's trajectory. A difference is a flag for reading the relay log (e.g. requests the
    subject sent by hand with its own session id), never a gate.
    clientRetries: forwarded model requests that re-send within the same session right after a
    failed one (upstream 5xx, a broken/incomplete stream, or a transport error). Quota (429) and
    auth (401/403) answers are pauses, not failures here."""
    out_dir = Path(out_dir)
    turns = driver.model_turns(out_dir / 'trace.jsonl')
    rl = out_dir / 'relay' / 'relay.jsonl'
    if not rl.exists():
        return {'forwarded': None, 'forwardedComplete': None, 'modelTurns': turns, 'difference': None,
                'mismatch': False, 'clientRetries': None, 'upstreamFailures': None,
                'clientRetryWaitSeconds': None, 'clientRetryWaits': None,
                'note': 'no relay log (dry run or the relay did not start)'}
    rows = []
    for line in rl.read_text(errors='replace').splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            rows.append(r)
    sess = {r.get('seq'): driver.request_session(r) for r in rows if r.get('event') == 'request'}
    rpath = {r.get('seq'): r.get('path') for r in rows if r.get('event') == 'request'}
    rstart = {r.get('seq'): _ts(r.get('ts')) for r in rows if r.get('event') == 'request'}
    fwd, complete, rejected, local = 0, 0, 0, 0
    attempts = []  # (seq, session, outcome) of forwarded model requests in seq order
    for r in rows:
        ev = r.get('event')
        if ev in ('response', 'transport_error') and (r.get('path') or rpath.get(r.get('seq'))) in driver.MODEL_PATHS:
            fwd += 1
            st = r.get('status')
            if ev == 'response' and driver.response_complete(r):
                complete += 1
                outcome = 'complete'
            elif st in (429, 401, 403):
                outcome = 'pause_status'
            else:
                outcome = 'failed'  # 5xx, other error status, incomplete stream, transport error
            attempts.append((r.get('seq') or 0, sess.get(r.get('seq')), outcome, st, ev))
        elif ev in ('session_rejected', 'rejected', 'guard_rejected'):
            rejected += 1
        elif ev in ('quota_pause_local', 'infra_pause_local'):
            local += 1
    attempts.sort(key=lambda x: x[0])
    retries, failures, waits = 0, [], []
    for i, a in enumerate(attempts):
        if a[2] == 'failed':
            failures.append({'seq': a[0], 'status': a[3], 'event': a[4]})
            if i + 1 < len(attempts) and attempts[i + 1][1] == a[1]:
                retries += 1
                # review 5 §3: wait per retry = start of the failed request -> start of its re-send
                t0, t1 = rstart.get(a[0]), rstart.get(attempts[i + 1][0])
                waits.append({'failedSeq': a[0], 'resendSeq': attempts[i + 1][0],
                              'seconds': None if t0 is None or t1 is None else round(t1 - t0, 3)})
    known = [x['seconds'] for x in waits if x['seconds'] is not None]
    diff = complete - turns
    return {'forwarded': fwd, 'forwardedComplete': complete, 'modelTurns': turns, 'difference': diff,
            'mismatch': diff != 0, 'clientRetries': retries, 'upstreamFailures': failures,
            'clientRetryWaitSeconds': round(sum(known), 3), 'clientRetryWaits': waits,
            'clientRetryWaitsWithoutTimestamp': len(waits) - len(known),
            'relayRejected': rejected, 'relayAnsweredLocally': local,
            'modelPaths': list(driver.MODEL_PATHS), 'driver': driver.NAME}


# ---------------------------------------------------------------- backends

class FakeBackend:
    """E8: fake_agent.py in the selected driver's subject image, --network none. No model, no
    relay. The fake prints the selected driver's trajectory shape (L32)."""
    mode = 'dry_run_fake_subject_no_model'

    def __init__(self, run, scenario):
        self.run, self.sc = run, scenario

    def actions(self, cr, k, r, attempt=1):
        arm = cr['arm']
        steps = self.sc['actions'].get(arm, {})
        acts = steps.get(str(k), {}).get(str(r))
        if acts is None:
            acts = self.sc.get('default', {}).get(str(r), [])
        if isinstance(acts, dict):  # {"attempts": [[...], [...]]}: per call of the round (retries, resumes)
            seq = acts.get('attempts') or [[]]
            acts = seq[min(attempt, len(seq)) - 1]
        out = []
        for a in acts:
            a = dict(a)
            if 'patch' in a:
                a['patch'] = a['patch'].format(chain=cr['chain'], k=k)
            out.append(a)
        return out

    def wall_override(self, cr, k, r):
        return self.sc.get('wallSecondsOverride', {}).get(cr['arm'], {}).get(str(k), {}).get(str(r))

    def generate(self, ctx):
        cr, k, r, out = ctx['cr'], ctx['k'], ctx['r'], Path(ctx['out'])
        out.mkdir(parents=True, exist_ok=True)
        (out / 'prompt.txt').write_text(ctx['prompt'])
        acts = self.actions(cr, k, r, ctx.get('attempt', 1))
        write_json(out / 'fake-actions.json', {'actions': acts})
        wall = self.wall_override(cr, k, r) or ctx['wall_seconds']
        name = 'c7-fake-' + uuid.uuid4().hex[:10]
        fixed = driver.new_session_id(ctx['resume'])  # codex: None for a new session (CLI picks it)
        control = out / 'control'  # stands in for the relay's control dir (fake infra_pause op)
        control.mkdir(exist_ok=True)
        # v3-05: long-session chain-run -> the gate record a live call would get (no relay here)
        scope = ctx['long_scope'](ctx['resume']) if ctx.get('long_scope') else None
        if scope is not None:
            write_json(control / 'SESSION_ALLOW.would-be.json', driver.session_allow(ctx['resume'], scope))
        cap = compaction_cap(self.run.protocol)  # v3-12
        cap_check = compaction_abort(out, cap)
        img = subject_image_id()
        args = ['run', '-i', '--name', name, '--network', 'none', *COMMON, *self.run.label_args,
                *mount(ctx['ws'], '/work', False), *mount(ctx['runtime'], '/runtime', False)]
        for f in ctx['task_files']:
            args += mount(f, '/work/' + Path(f).name)
        args += mount(PIPE / 'fake_agent.py', '/runner/fake_agent.py')
        args += mount(out / 'fake-actions.json', '/runner/actions.json')
        args += mount(self.run.out / 'patches', '/runner/patches')
        args += mount(control, '/runner/control', False)
        args += ['-e', 'AGENT_RESUME=' + (ctx['resume'] or ''), '-e', 'AGENT_SESSION_ID=' + (fixed or ''),
                 '-e', 'AGENT_TRACE_SHAPE=' + driver.NAME, img, 'python3', '-I', '/runner/fake_agent.py']
        t0, started = utcnow(), time.monotonic()
        timed_out, aborted = False, None
        infra_file = control / 'INFRA_PAUSE'
        with (out / 'trace.jsonl').open('w') as tr, (out / 'stderr.log').open('w') as err:
            p = subprocess.Popen(['docker', *args], stdin=subprocess.PIPE, stdout=tr, stderr=err, text=True)
            p.stdin.write(ctx['prompt'])
            p.stdin.close()
            if ctx.get('sampler'):
                ctx['sampler'].add(name, 'subject')
                if ctx.get('sidecar'):  # dry run: the sidecar runs (lifecycle check) but is not connected
                    ctx['sampler'].add(ctx['sidecar'], 'subjectMongo')
            deadline = started + wall
            rc = None
            while rc is None:  # same polling as the launchers (2 s): wall limit, infra pause, quota pause
                try:
                    rc = p.wait(timeout=max(0.05, min(2.0, deadline - time.monotonic())))
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= deadline:
                        timed_out = True
                    elif infra_file.exists():
                        aborted = 'infra_paused'
                    elif cap_check and cap_check():  # v3-12: compaction cap
                        aborted = 'compaction_loop'
                    elif ctx.get('abort_check'):
                        aborted = ctx['abort_check']() or None
                    if timed_out or aborted:
                        subprocess.run(['docker', 'stop', '-t', '5', name], capture_output=True, timeout=60)
                        rc = p.wait(timeout=60)
        if aborted is None and infra_file.exists():
            aborted = 'infra_paused'
        if ctx.get('sampler'):
            ctx['sampler'].remove(name)
            if ctx.get('sidecar'):
                ctx['sampler'].remove(ctx['sidecar'])
        state = launch_mod.container_state(name)
        docker_rm(name)
        infra = None
        if infra_file.exists():
            try:
                infra = json.loads(infra_file.read_text())
            except ValueError:
                infra = {'unreadable': True}
        return parse_trace(out, {'backend': self.mode, 'driver': driver.NAME, 'started_at': t0,
                                 'wall_limit_seconds': wall,
                                 'session_fixed': fixed, 'oom_killed': state.get('OOMKilled'),
                                 'container_state': state,
                                 'seconds': round(time.monotonic() - started, 2), 'exit_code': rc,
                                 'timed_out': timed_out, 'aborted': aborted, 'resume': ctx['resume'],
                                 'container': name, 'image': img, 'network': 'none',
                                 'infra_paused': infra is not None, 'infra_pause': infra,
                                 **({'compaction_cap': {'cap': cap, 'seen': cap_check.counter.poll()}}
                                    if cap_check else {})})


class LiveBackend:
    """Real subject CLI through the selected driver's launcher (Sandbox + relay).
    claude_code: launch.py / relay.py / mock_upstream.py; codex: launch_codex.py / relay_codex.py /
    mock_upstream_codex.py. mock=True uses the driver's mock upstream and a fake credential."""

    def __init__(self, run, credential, mock, mock_429=None, test_cli_config=None):
        self.launch = subject_launch
        # v3-12 test only (mock-live --test-cli-config): extra -c entries for the Codex spec
        self.test_cli_config = list(test_cli_config or [])
        self.run, self.credential, self.mock = run, credential, mock
        self.mode = 'mock_upstream_real_cli' if mock else 'live_subject_model'
        # mock-live only: {"calls": [n, ...], "env": {MOCK_429_*}} -> the n-th subject call
        # (1-based, counted over the whole run) gets a mock that answers 429.
        self.mock_429 = mock_429 or []
        self.ncalls = 0
        self.nlock = threading.Lock()

    def generate(self, ctx):
        P = self.run.protocol['subject']
        out = Path(ctx['out'])
        logs, control = out / 'relay', out / 'control'
        with self.nlock:
            self.ncalls += 1
            n = self.ncalls
        rules = self.mock_429 if isinstance(self.mock_429, list) else [self.mock_429]
        menv = {}
        for rule in rules:  # mock-live only: a list of {"calls": [...], "env": {...}} is allowed
            if self.mock and n in rule.get('calls', []):
                menv.update(rule.get('env') or {})
        menv = menv or None
        sidecars = [(ctx['sidecar'], 'mongo')] if ctx.get('sidecar') else []
        # Session gate (review 3.5): claude_code fixes the id before the call (--session-id) and
        # the relay forwards only it; codex cannot (the CLI picks its thread id), so a new session
        # is None here = SESSION_ALLOW bind_first (launch_codex), and a resume is the thread id.
        fixed = driver.new_session_id(ctx['resume'])
        # v3-05: long-session chain-run -> audit scope on the gate record (registry-checked by the
        # Run); None for every other chain-run, which keeps the formal gate record byte for byte
        scope = ctx['long_scope'](ctx['resume']) if ctx.get('long_scope') else None
        sb_extra = {'session_scope': scope} if scope is not None else {}
        sampler = ctx.get('sampler')
        qp = control / 'QUOTA_PAUSE'
        run_infra = self.run.out / 'control' / 'INFRA_PAUSE'
        cap = compaction_cap(self.run.protocol)  # v3-12
        cap_check = compaction_abort(out, cap)

        def abort_check():
            if qp.exists():
                return 'quota_paused'
            if run_infra.exists():  # another chain-run's relay saw a 401/403 (codex infra pause)
                return 'infra_paused'
            if cap_check and cap_check():  # v3-12: more than capPerCall compactions in this call
                return 'compaction_loop'
            return None
        subject_env = driver.subject_env(P, fixed, self.run.protocol)
        if self.test_cli_config and driver.NAME == 'codex':  # v3-12 test only (mock-live)
            spec = json.loads(subject_env['AGENT_CODEX_SPEC'])
            spec['cliConfig'] = spec['cliConfig'] + self.test_cli_config
            subject_env = {**subject_env, 'AGENT_CODEX_SPEC': json.dumps(spec)}

        def on_start(name):
            if sampler:
                sampler.add(name, 'subject')
                if ctx.get('sidecar'):
                    sampler.add(ctx['sidecar'], 'subjectMongo')
        with self.launch.Sandbox(logs, control, self.credential, P['model'], marker=marker(self.run.protocol),
                                 mock=self.mock, global_control=self.run.out / 'control',
                                 mock_env=menv, sidecars=sidecars, session_allow=fixed,
                                 labels=self.run.labels, relay_env=driver.relay_env(self.run.protocol),
                                 **sb_extra) as sb:
            call = self.launch.run_subject(
                sb, ctx['prompt'], ctx['ws'], ctx['runtime'], out, ctx['task_files'],
                deps=ctx['deps_dir'], resume=ctx['resume'] or '', wall_seconds=ctx['wall_seconds'],
                extra_env=subject_env,
                abort_check=abort_check, on_start=on_start, protocol=self.run.protocol)
        call['driver'] = driver.NAME
        call['session_fixed'] = fixed
        # codex new session: the id the relay bound (SESSION_BOUND) stands in for the fixed one
        gate_id = call.get('session_bound') or fixed
        call['session_matches_fixed'] = call.get('session_id') in (None, gate_id)
        call['sandbox_states'] = getattr(sb, 'final_states', {})
        call['relay_oom_killed'] = any(v.get('OOMKilled') for v in call['sandbox_states'].values())
        if sampler:
            sampler.remove(call['container'])
            if ctx.get('sidecar'):
                sampler.remove(ctx['sidecar'])
        call['mock_429_env'] = menv
        call['sidecars'] = [c for c, _ in sidecars]
        rl = logs / 'relay.jsonl'
        usage, latest = driver.usage_from_relay_log(rl)
        call['ratelimit_latest'] = latest
        if latest:
            self.run.note_usage_signal(latest)
            # review 4b §3: a used-percent header in an unexpected shape is an infrastructure event
            sig = driver.budget_signal(latest['headers'], driver.config(self.run.protocol)['budget'], at=latest.get('at'))
            odd = (sig or {}).get('shapeUnexpected')
            if odd:
                call['budget_header_shape_unexpected'] = odd
                self.run.infra_event('budget_header_shape_unexpected', ctx, detail=odd, headersAt=latest.get('at'))
        call['backend'] = self.mode
        if cap_check:  # v3-12
            call['compaction_cap'] = {'cap': cap, 'seen': cap_check.counter.poll()}
        if self.test_cli_config:
            call['test_cli_config'] = self.test_cli_config
        call['usage'] = usage
        call['relay_stop'] = (control / 'STOP').exists()
        call['quota_paused'] = qp.exists()
        rejected = []
        if rl.exists():
            for line in rl.read_text().splitlines():
                if '"session_rejected"' in line:
                    rejected.append(json.loads(line))
        call['relay_session_rejected'] = len(rejected)
        call['reconciliation'] = reconcile(out)
        call['client_retries'] = call['reconciliation'].get('clientRetries')
        if qp.exists():
            try:
                call['quota_pause'] = json.loads(qp.read_text())
            except ValueError:
                call['quota_pause'] = {'unreadable': True}
        write_json(out / 'CALL.json', call)
        if call['relay_stop']:
            (self.run.out / 'control').mkdir(exist_ok=True)
            (self.run.out / 'control' / 'STOP').write_text('relay guard stop in %s\n' % out)
        return call


def subject_record(protocol):
    """RUN.json subject (RUN_FREEZE inputs, L33): driver, model settings, subject image, CLI
    version, relay and the sha256 of every driver file that shapes a call."""
    S = protocol['subject']
    cfg = driver.config(protocol)
    files = {}
    for key in ['module', 'launcher', 'entry', 'relay', 'mockUpstream', 'modelCatalog', 'imageJson']:
        rel = cfg.get(key)
        if rel and paths.resolve(rel).exists():
            files[key] = {'path': rel, 'resolved': str(paths.resolve(rel)), 'sha256': sha256_file(paths.resolve(rel))}
    files['fakeAgent'] = {'path': 'pipeline/fake_agent.py', 'sha256': sha256_file(PIPE / 'fake_agent.py')}
    img = {}
    if cfg.get('imageJson') and paths.resolve(cfg['imageJson']).exists():
        img = json.loads(paths.resolve(cfg['imageJson']).read_text())
    rec = {'driver': driver.NAME, 'cli': S.get('cli'), 'model': S.get('model'), 'effort': S.get('effort'),
           'reasoningSummary': S.get('reasoningSummary'), 'imageId': subject_image_id(),
           'imageJson': img, 'cliVersion': img.get('codex_version') or img.get('claude_code_version'),
           'imageOverride': os.environ.get('C7_CODEX_IMAGE') if driver.NAME == 'codex' else None,
           'relay': cfg.get('relay'), 'relayChecks': cfg.get('relayChecks'),
           'sessionHeaders': cfg.get('sessionHeaders'), 'files': files}
    if driver.NAME == 'codex':
        rec['codexSpec'] = driver.codex_spec(protocol)
    return rec


# ---------------------------------------------------------------- v2: subject support commits

def load_subject_supports_override(value):
    """--subject-supports: 'empty' | 'reference_all' | <json file> holding either of those strings
    or a map {"<k>": [sha | {"sha": ..., "expectBreak": ..., "note": ...}, ...]} (same shape as
    betweenSteps.subjectSupports.chains.<chain>). Returns the JSON value (kept in RUN.json)."""
    if value in ('empty', 'reference_all'):
        return value
    v = json.loads(Path(value).read_text())
    if not (v in ('empty', 'reference_all') or isinstance(v, dict)):
        raise SystemExit('--subject-supports file must hold "empty", "reference_all" or a {step: [...]} map')
    return v


def apply_subject_supports_override(protocol, value):
    """Replace betweenSteps.subjectSupports.chains for every chain of the protocol (dry-run and
    mock-live only; pilot refuses)."""
    sec = protocol['betweenSteps'].setdefault('subjectSupports', {})
    steps = range(2, protocol['steps'] + 1)
    if value == 'empty':
        m = {str(k): [] for k in steps}
    elif value == 'reference_all':
        m = {str(k): 'reference_all' for k in steps}
    else:
        m = {str(k): v for k, v in value.items()}
    sec['chains'] = {c: m for c in protocol['chains']}
    sec['status'] = 'override'
    return protocol


def subject_supports_for(protocol, chain, k, ref_supports):
    """v2 (SECOND_FREEZE_TODO row 10; L38): the support commits the subject chain gets before step
    k, as a list of {"sha", "expectBreak", "note"} in REFERENCE.json order. ref_supports = the
    step's REFERENCE.json support commits (what the human reference chain got). A protocol without
    betweenSteps.subjectSupports behaves like v1 (all of them)."""
    sec = protocol['betweenSteps'].get('subjectSupports')
    if sec is None:
        return [{'sha': s, 'expectBreak': False, 'note': 'v1: no subjectSupports section'} for s in ref_supports]
    chains = sec.get('chains') or {}
    if chain not in chains:
        raise SystemExit('betweenSteps.subjectSupports has no entry for chain %r (give one, or --subject-supports '
                         'for a dry run)' % chain)
    val = chains[chain].get(str(k), [])
    if val == 'reference_all':
        return [{'sha': s, 'expectBreak': False, 'note': 'reference_all'} for s in ref_supports]
    if not isinstance(val, list):
        raise SystemExit('subjectSupports %s step %s: expected a list or "reference_all", got %r' % (chain, k, val))
    want = {}
    for e in val:
        e = {'sha': e} if isinstance(e, str) else dict(e)
        hits = [s for s in ref_supports if s.startswith(e['sha'])] if len(e['sha']) >= 7 else []
        if len(hits) != 1:
            raise SystemExit('subjectSupports %s step %s: %s is not (uniquely) one of the step\'s reference support '
                             'commits %s' % (chain, k, e['sha'], [x[:12] for x in ref_supports]))
        if hits[0] in want:
            raise SystemExit('subjectSupports %s step %s: %s listed twice' % (chain, k, e['sha']))
        want[hits[0]] = {'sha': hits[0], 'expectBreak': bool(e.get('expectBreak')), 'note': e.get('note')}
    return [want[s] for s in ref_supports if s in want]  # REFERENCE.json order


def subject_supports_problems(protocol, chains):
    """Pilot gate: the subject list must be final (not the v2 placeholder, not an override)."""
    sec = protocol['betweenSteps'].get('subjectSupports')
    if sec is None:
        return []
    out = []
    if sec.get('status') != 'final':
        out.append('betweenSteps.subjectSupports.status is %r, not "final"' % sec.get('status'))
    for c in chains:
        if c not in (sec.get('chains') or {}):
            out.append('betweenSteps.subjectSupports has no list for chain %s' % c)
    return out


def feedback_script(protocol):
    """5.1 (v3-20): protocol checker.feedbackScript = next-round/checker-v7/feedback_v7.mjs (per-arm feedback)."""
    return resolve_nr(protocol['checker']['feedbackScript'])


def selector_script(protocol):
    """5.1 (v3-20): protocol checker.selectorScript = next-round/checker-v7/selector_v7.mjs (half selector)."""
    return resolve_nr(protocol['checker']['selectorScript'])


def selector_seed(protocol):
    """5.1 (v3-20): protocol checker.selectorSeed {path, sha256}; the file must have that sha256."""
    s = protocol['checker']['selectorSeed']
    f = resolve_nr(s['path'])
    if not f.is_file() or sha256_file(f) != s['sha256']:
        raise SystemExit('selector seed %s missing or not sha256 %s' % (f, s['sha256']))
    return f


# ---------------------------------------------------------------- formal F1 / 5.1: checker v7 and graph v7
CONVENTION_ID = 'follow_file_kind_conventions'
MAX_CHECKER_FILES = 1000


def checker_dir(protocol):
    """5.1 (v3-20): protocol checker.checkerDir, 'next-round/checker-v7' (formal F1: EXP-relative checker-v6)."""
    return resolve_nr(protocol['checker']['checkerDir'])


def graph_file(protocol):
    """protocol checker.graph, 'next-round/graph-v7/graph.yaml'. The checker module reads its own default path;
    checker_record() requires that path to be this file."""
    return resolve_nr(protocol['checker']['graph'])


def legacy_script(protocol):
    """formal (F1) legacy on the chain script; 5.1: feedback.legacySection.enabled is false (B only, B is gone); kept for
    the formal code paths, never run when the section is off."""
    return paths.resolve((protocol.get('checker') or {}).get('legacyScript', 'pipeline/feedback_legacy.mjs'))


def legacy_on(protocol):
    return bool(((protocol.get('feedback') or {}).get('legacySection') or {}).get('enabled'))


GRAPH_PROBE = ("import {pathToFileURL} from 'node:url';"
               "const m=await import(pathToFileURL(process.argv.at(-1)).href);"
               "process.stdout.write(JSON.stringify({graphPath:m.graphPath,graphSha256:m.graphSha256,"
               "rules:(m.graph.rules||[]).map(r=>r.id),conventions:(m.graph.conventions||[]).map(c=>c.id)}));")


def checker_files(protocol, cdir):
    """5.1 (v3-20): the checker files the run hashes and re-checks at every step = protocol checker.recordFiles
    (glob patterns relative to checkerDir). checker-v7 also holds acceptance and change logs that another agent may
    append to; they are not code the pipeline runs."""
    pats = protocol['checker'].get('recordFiles') or ['**/*']
    files = set()
    for pat in pats:
        files |= {p for p in cdir.glob(pat) if p.is_file() and '__pycache__' not in p.parts}
    files = sorted(files)
    if len(files) > MAX_CHECKER_FILES:
        raise SystemExit('too many files under %s' % cdir)
    return files


def checker_record(protocol):
    """formal (F1; review rulings 24.3 and 26.1), 5.1 (v3-20): what the checker will read, checked before anything
    runs. Refuses (SystemExit) when: CHAIN7_GRAPH is set; a file of checker.requiredFiles is missing; the graph the
    checker module resolves is not protocol checker.graph; the graph has no follow_file_kind_conventions entry; a
    file listed in checker.freezeList (if set) differs. Returns the record written to RUN.json, START.json and
    STEP.json: sha256 of every checker.recordFiles file and of the graph."""
    if 'CHAIN7_GRAPH' in os.environ:
        raise SystemExit('CHAIN7_GRAPH is set; the pipeline uses protocol checker.graph only (review ruling 24.3)')
    cdir, gfile = checker_dir(protocol), graph_file(protocol)
    for n in protocol['checker'].get('requiredFiles') or ('analyze.mjs', 'render.mjs', 'feedback.mjs', 'graph.mjs'):
        if not (cdir / n).is_file():
            raise SystemExit('checker file missing: %s' % (cdir / n))
    if not gfile.is_file():
        raise SystemExit('graph missing: %s' % gfile)
    if gfile.resolve() == (EXP / 'graph' / 'graph.yaml').resolve():
        raise SystemExit('protocol checker.graph is the old graph %s' % gfile)
    r = sh(['/opt/homebrew/bin/timeout', '60', 'node', '--input-type=module', '-e', GRAPH_PROBE, str(cdir / 'graph.mjs')],
           env=BASE_ENV, check=False, timeout=90)
    if r.returncode != 0:
        raise SystemExit('checker graph module failed to load (%s): %s' % (r.returncode, r.stderr[-1500:]))
    probe = json.loads(r.stdout)
    if Path(probe['graphPath']).resolve() != gfile.resolve():
        raise SystemExit('the checker reads %s, protocol checker.graph is %s' % (probe['graphPath'], gfile))
    gsha = sha256_file(gfile)
    if probe['graphSha256'] != gsha:
        raise SystemExit('graph sha256 mismatch between the checker module and the file')
    want = protocol['checker'].get('graphSha256')
    if want and gsha != want:
        raise SystemExit('graph %s is sha256 %s, protocol checker.graphSha256 says %s' % (gfile, gsha, want))
    if CONVENTION_ID not in probe['conventions']:
        raise SystemExit('graph %s has no %s entry (old graph?)' % (gfile, CONVENTION_ID))
    files = checker_files(protocol, cdir)
    rec = {'checkerDir': str(cdir), 'checkerDirRel': protocol['checker']['checkerDir'],
           'graph': str(gfile), 'graphRel': protocol['checker']['graph'], 'graphSha256': gsha,
           'recordFiles': protocol['checker'].get('recordFiles'),
           'files': {str(p.relative_to(cdir)): sha256_file(p) for p in files},
           'ruleIds': probe['rules'], 'conventionIds': probe['conventions']}
    fl_rel = protocol['checker'].get('freezeList')
    if fl_rel:
        fl = resolve_nr(fl_rel)
        bad, n = [], 0
        for e in (json.loads(fl.read_text()).get('files') or [])[:MAX_CHECKER_FILES]:
            n += 1
            f = EXP / e['path']
            if not f.is_file() or sha256_file(f) != e['sha256']:
                bad.append(e['path'])
        if bad:
            raise SystemExit('checker FREEZE_LIST mismatch (frozen files changed): %s' % ', '.join(bad))
        rec['freezeList'] = {'path': str(fl), 'sha256': sha256_file(fl), 'filesChecked': n}
    else:
        rec['freezeList'] = None
    return rec


checker_v6_record = checker_record  # formal name, kept for callers and tests


# ---------------------------------------------------------------- 5.1: arms, TASK.md first line, contract names
FEEDBACK_PROBE = ("import {pathToFileURL} from 'node:url';"
                  "const m=await import(pathToFileURL(process.argv.at(-1)).href);"
                  "process.stdout.write(JSON.stringify({arms:m.ARMS,rounds:m.ROUNDS,switches:m.DEFAULT_SWITCHES}));")
A2_TEMPLATE_KEYS = ('initial', 'repairTests', 'repairCheckerA2', 'continuation', 'nudge')
ARCH_RE = re.compile(r'ARCHITECTURE\.md', re.I)


def validate_arms(protocol):
    """5.1 (v3-19, review item 122): refuses (SystemExit) a protocol whose arms are not exactly A0, A1, A2, that
    still carries the B templates, whose A2 templates mention ARCHITECTURE.md, that turns the B-only livepage or the
    legacy on the chain section on, or whose held-out suppression switch is not on. Returns the list of checks made."""
    P = protocol
    checks = []
    if sorted((P.get('arms') or {}).keys()) != list(ARMS):
        raise SystemExit('protocol arms must be exactly %s, got %s' % (list(ARMS), sorted((P.get('arms') or {}).keys())))
    checks.append('arms = %s' % ', '.join(ARMS))
    pr = P['prompts']
    for k in ('initialB', 'repairCheckerB'):
        if k in pr:
            raise SystemExit('protocol prompts.%s is the old arm-B template; 5.1 removes it' % k)
    for k in ('initial', 'initialA1', 'repairTests', 'repairCheckerA2'):
        if not isinstance(pr.get(k), str) or not pr[k]:
            raise SystemExit('protocol prompts.%s missing' % k)
    for k in A2_TEMPLATE_KEYS:
        if ARCH_RE.search(pr.get(k) or ''):
            raise SystemExit('protocol prompts.%s mentions ARCHITECTURE.md; A2 must never point at it' % k)
    if '{feedback}' not in pr['repairCheckerA2'] or '{tests}' not in pr['repairTests']:
        raise SystemExit('protocol prompts.repairCheckerA2 needs {feedback}, prompts.repairTests needs {tests}')
    checks.append('no B templates; A2 templates never mention ARCHITECTURE.md')
    if legacy_on(P):
        raise SystemExit('feedback.legacySection.enabled must be false in 5.1 (arm-B section)')
    if livepage_cfg(P):
        raise SystemExit('materials.livePage.enabled must be false in 5.1 (A1 gets the rules page only)')
    checks.append('legacy section and livepage off')
    sw = (P['checker'].get('switches') or {})
    if sw.get('suppressRuleFindingsOnHeldOutDecisionPoints') is not True:
        raise SystemExit('checker.switches.suppressRuleFindingsOnHeldOutDecisionPoints must be true (review item 118)')
    checks.append('suppressRuleFindingsOnHeldOutDecisionPoints = true')
    ls = P.get('longSession') or {}
    if ls.get('arm', 'A0') != 'A0':
        raise SystemExit('longSession.arm must be A0 (checklist 6.4)')
    for cid in ls.get('chainRuns') or []:
        if '-A0-' not in cid:
            raise SystemExit('longSession.chainRuns %s is not an A0 chain-run (checklist 6.4)' % cid)
    checks.append('long-session chain-runs are A0')
    checks += gate_checks(P)
    checks += main_experiment_checks(P)
    return checks


def feedback_probe(protocol):
    """5.1: arms, rounds and default switches of feedback_v7.mjs; the CLI takes no switches, so the protocol switch
    must equal the module default."""
    # argv[1] = 'probe' so that the module's CLI block (argv[1] == its own path) does not run
    r = sh(['/opt/homebrew/bin/timeout', '60', 'node', '--input-type=module', '-e', FEEDBACK_PROBE, 'probe',
            str(feedback_script(protocol))], env=BASE_ENV, check=False, timeout=90)
    if r.returncode != 0:
        raise SystemExit('feedback_v7 module failed to load (%s): %s' % (r.returncode, r.stderr[-1500:]))
    probe = json.loads(r.stdout)
    if sorted(probe['arms']) != list(V7_ARMS):  # v4-2: A3 is a gate arm; feedback_v7 still knows A0, A1, A2
        raise SystemExit('feedback_v7 arms %s are not %s' % (probe['arms'], list(V7_ARMS)))
    want = protocol['checker']['switches']
    for k, v in want.items():
        if probe['switches'].get(k) != v:
            raise SystemExit('feedback_v7 default switch %s = %r, protocol says %r (the CLI cannot override)'
                             % (k, probe['switches'].get(k), v))
    return probe


BOOKKEEPING_RE = re.compile(r'^<!--\s*(chain|set)=')
FIRST_LINE_FORBIDDEN = ('set=', 'pr=', 'merge=')


def task_statement(md):
    """5.1 (v3-18a, half of planned change v3-18; review item 102): the TASK.md text given to the subject. The first
    line is removed when it is a bookkeeping comment ('<!-- chain=...' of the chain7 tasks, '<!-- set=w1 step=k
    pr=... merge=... -->' of the next-round tasks). Fails closed (SystemExit) if the first line left still holds
    set=, pr= or merge=. Returns (text, removed first line or None)."""
    lines = md.splitlines(keepends=True)
    removed = None
    if lines and BOOKKEEPING_RE.match(lines[0]):
        removed, lines = lines[0], lines[1:]
    first = lines[0] if lines else ''
    bad = [t for t in FIRST_LINE_FORBIDDEN if t in first]
    if bad:
        raise SystemExit('TASK.md first line given to the subject holds %s: %r' % (', '.join(bad), first[:200]))
    return ''.join(lines), removed


def contract_list(protocol, chain):
    """5.1 (v3-22, review item 122 point 3): the contract-name list of a chain (protocol checker.contractNames.chains
    .<chain> {path, sha256}), sha256 checked; None when the chain has none (analyze.mjs then writes contractNamed
    null)."""
    e = ((protocol['checker'].get('contractNames') or {}).get('chains') or {}).get(chain)
    if not e:
        return None
    f = resolve_nr(e['path'])
    if not f.is_file() or sha256_file(f) != e['sha256']:
        raise SystemExit('contract-name list %s missing or not sha256 %s' % (f, e['sha256']))
    return {'path': str(f), 'sha256': e['sha256'], 'list': json.loads(f.read_text())}


def arm_prompt(protocol, arm, r, failing, a2_text, naming_text=None):
    """5.1 (v3-19): the round prompt of an arm. Round 1: initial (+ newline + initialA1 for A1). Repair round:
    repairTests when a hidden test failed; A2 adds repairCheckerA2 with the feedback_v7 A2 repair text every repair
    round (also 'No violations found.'); parts joined by a blank line. A0 and A1 never get checker text.
    v4-2 (main 2.10): A2 and A3 (GATED_ARMS) get repairCheckerA2 with the checker-v8 gate text (A3: the gate text carries
    the prescription block); round 1 carries no gate text, as v3 A2.
    v8 (pilot-naming): naming_text (the step-start naming gate text, start codes with stepStartNaming) goes into round 1
    only: prompts.initial, a blank line, prompts.namingHead, a newline, the text. Repair rounds are unchanged."""
    if arm not in ARMS:
        raise ValueError('unknown arm %r' % arm)
    P = protocol['prompts']
    if r == 1:
        base = P['initial'] + ('\n' + P['initialA1'] if arm == 'A1' else '')
        if naming_text is not None:
            return base + '\n\n' + P['namingHead'] + '\n' + naming_text
        return base
    parts = []
    if failing:
        parts.append(P['repairTests'].format(tests='\n'.join('- ' + n for n in failing)))
    if arm in GATED_ARMS:
        parts.append(P['repairCheckerA2'].format(feedback=a2_text))
    return '\n\n'.join(parts)


A2_STOP_KINDS = ('rule', 'decisionPoint', 'blockTable', 'convention')


# ---------------------------------------------------------------- 5.4: cost record (review item 126)
COST_SCHEMA = 'cost/1'
MAX_TRACE_ROWS = 200000


def trace_tokens(call_dirs):
    """5.4 (v3-26): tokens as the subject CLI reports them in its own trace, summed over every call of the round (round
    prompt, nudges, pause resumes, retries). codex: turn.completed usage (input_tokens includes cached_input_tokens,
    so inputUncached = input_tokens - cached_input_tokens); claude_code: the result row usage (input_tokens is already
    uncached). Record only; the relay count (ROUND.json usageAllAttempts) stays the reference in live runs. In a dry run
    there is no relay and this is the only token source (fake_agent fake_usage op)."""
    out = {'source': 'cli_trace', 'calls': 0, 'callsWithUsage': 0, 'inputUncached': 0, 'cachedInput': 0, 'cacheWrite': 0,
           'output': 0, 'reasoning': 0}
    for d in call_dirs:
        f = Path(d) / 'trace.jsonl'
        out['calls'] += 1
        if not f.is_file():
            continue
        seen = False
        with f.open() as fh:
            for i, line in enumerate(fh):
                if i >= MAX_TRACE_ROWS:
                    break
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict):
                    continue
                u = row.get('usage') if isinstance(row.get('usage'), dict) else None
                if u is None:
                    continue
                if row.get('type') == 'turn.completed':  # codex
                    inp, cached = int(u.get('input_tokens') or 0), int(u.get('cached_input_tokens') or 0)
                    out['inputUncached'] += max(0, inp - cached)
                    out['cachedInput'] += cached
                    out['cacheWrite'] += int(u.get('cache_write_input_tokens') or 0)
                    out['output'] += int(u.get('output_tokens') or 0)
                    out['reasoning'] += int(u.get('reasoning_output_tokens') or 0)
                    seen = True
                elif row.get('type') == 'result':  # claude_code
                    out['inputUncached'] += int(u.get('input_tokens') or 0)
                    out['cachedInput'] += int(u.get('cache_read_input_tokens') or 0)
                    out['cacheWrite'] += int(u.get('cache_creation_input_tokens') or 0)
                    out['output'] += int(u.get('output_tokens') or 0)
                    seen = True
        out['callsWithUsage'] += 1 if seen else 0
    return out


def repair_trigger_source(prev_trigger):
    """5.4: why this repair round exists, from round r-1's repairTrigger: 'tests' (tests only), 'checker' (checker
    only, A2), 'both'; None for round 1."""
    if not prev_trigger:
        return None
    t, c = bool(prev_trigger.get('tests')), bool(prev_trigger.get('checker'))
    return 'both' if t and c else 'tests' if t else 'checker' if c else None


def ref_contract_step(ref, k):
    """The task step whose cumulative contract names apply: k (7-step), the last human step of a merged round."""
    return max(ref.get('humanSteps') or [k])


def a2_stop_items(counts):
    """5.1: feedback_v7 A2 repair items that keep A2 from stopping (protocol arms.A2.stopRule): rule rows, decision
    points, block-table candidates and main-cell conventions. New-timer notices are sent but never block (as in v6 B)."""
    return sum(int((counts or {}).get(k) or 0) for k in A2_STOP_KINDS)


def check_rounds(protocol):
    """v2 (L42): rounds.max is the only round cap; it must equal first + repairMax."""
    R = protocol['rounds']
    if R.get('first', 1) + R.get('repairMax', R['max'] - 1) != R['max'] or R['max'] < 1:
        raise SystemExit('protocol rounds: max %r != first %r + repairMax %r' % (R['max'], R.get('first'), R.get('repairMax')))
    return R['max']


def missing_tags(protocol, chain):
    tag = protocol['chains'][chain]['tagPattern']
    out = []
    # formal (F7): 3-2-2 reads human step tags 0..7 (round ends and their previous round ends)
    for k in range(0, (protocol['bigtask']['humanSteps'] if merged(protocol) else protocol['steps']) + 1):
        r = src_git('rev-parse', '--verify', '-q', tag.format(k=k) + '^{commit}', check=False)
        if r.returncode != 0:
            out.append(tag.format(k=k))
    return out


# A chain-run may name a start other than reference step-0: cr['start'] = a key of protocol startOverrides.entries
# (a neutral code such as "S1"; the code is part of the chain-run id <chain>-<arm>-<code>-<replicate>, which reaches
# the subject only as a path segment, so the code carries no meaning). No 'start' key = reference step-0, exactly
# as v3. The entry gives the source repo, branch, tag and commit; the commit's parent must be reference step-0.
# The start replaces: the step-1 start tree, the cumulative checker base (cum.json), the recorded chain start
# (START.json chainStart / chainStartSource, RUN.json chainStarts, PLAN.json chainStart). Everything else (later
# reference steps, support commits, reset targets, patches, hidden tests, tasks) stays the reference chain's.

def start_overrides(protocol):
    return ((protocol.get('startOverrides') or {}).get('entries')) or {}


def chain_run_id(chain, arm, rep, start=None):
    """v3 id <chain>-<arm>-<replicate>; with a start code <chain>-<arm>-<code>-<replicate>. v4-2 (main 2.10, review item
    262 point 4): the clean start has its own code S0 (w1-A0-S0-1), so both start arms have ids of the same shape; in
    the main-experiment mode (protocol mainExperiment.enabled) an id without a code is refused (validate_cell)."""
    return '%s-%s-%s-%d' % (chain, arm, start, rep) if start else '%s-%s-%d' % (chain, arm, rep)


# S0 = protocol startOverrides.entries.S0 with kind "reference": the reference step-0 itself under a neutral code. It is
# not an override: run repo, step-1 start, cumulative base, guard and reset are exactly the v3 clean path. The entry
# exists so that the code, the arms allowed on it and its (empty) gate identity table are written in the protocol.

def is_reference_start(ent):
    return isinstance(ent, dict) and ent.get('kind') == 'reference'


def override_code_of(protocol, cr):
    """The chain-run's start code when it names a real override (S1); None for no code or a reference code (S0)."""
    code = cr.get('start')
    if code and not is_reference_start(start_overrides(protocol).get(code)):
        return code
    return None


def main_experiment(protocol):
    return protocol.get('mainExperiment') or {}


def main_on(protocol):
    return bool(main_experiment(protocol).get('enabled'))


def cell_name(arm, start):
    return '%s-%s' % (arm, start)


def validate_cell(protocol, arm, start, where):
    """v4-2: in the main-experiment mode every chain-run names a start code and its (arm, start) cell is one of
    protocol mainExperiment.cells (A0-S0, A2-S0, A0-S1, A2-S1, A3-S1). Refuses (SystemExit) otherwise. Outside the
    mode: nothing (v4-1 behaviour)."""
    if not main_on(protocol):
        return None
    if not start:
        raise SystemExit('%s: no start code; the main-experiment mode needs <arm>-<code>-<replicate> (S0 clean, S1 '
                         'planted), the code-less id is refused so that two id forms never run together' % where)
    cells = list(main_experiment(protocol).get('cells') or [])
    if cell_name(arm, start) not in cells:
        raise SystemExit('%s: cell %s is not a main-experiment cell %s' % (where, cell_name(arm, start), cells))
    return cell_name(arm, start)


def main_experiment_checks(P):
    """v4-2: mainExperiment.cells consistent with the start entries: every cell's start exists and allows the arm,
    and every (arm, entry) the entries allow is a cell (one list, two places, they must agree)."""
    me = main_experiment(P)
    if not me:
        return []
    cells = list(me.get('cells') or [])
    if len(set(cells)) != len(cells) or not cells:
        raise SystemExit('protocol mainExperiment.cells must be a non-empty list without repeats')
    ents = start_overrides(P)
    allowed = set()
    for code, ent in ents.items():
        for a in ent.get('arms') or []:
            if a not in ARMS:
                raise SystemExit('start entry %s allows unknown arm %s' % (code, a))
            allowed.add(cell_name(a, code))
    for c in cells:
        a, code = c.split('-', 1)
        if a not in ARMS or code not in ents:
            raise SystemExit('mainExperiment cell %s: arm or start code unknown' % c)
    if set(cells) != allowed:
        raise SystemExit('mainExperiment.cells %s and the arms of the start entries %s differ' % (sorted(cells), sorted(allowed)))
    return ['main-experiment cells = %s (enabled %s)' % (', '.join(cells), main_on(P))]


def debt_baseline(protocol, code):
    """v4-2: the gate identity table of a start code (startOverrides.entries.<code>.debtBaseline {path, sha256}), sha256
    checked; SystemExit when missing or different. S1 = degraded-snapshot/plant-02/DEBT_BASELINE_v2.json; S0 = the
    empty table gate/DEBT_BASELINE_EMPTY_S0.json (nothing was planted on the clean start)."""
    ent = start_overrides(protocol).get(code) or {}
    db = ent.get('debtBaseline') or {}
    f = resolve_nr(db['path']) if db.get('path') else None
    if not f or not f.is_file():
        raise SystemExit('start %s: debtBaseline file missing (%s)' % (code, f))
    got = sha256_file(f)
    if got != db.get('sha256'):
        raise SystemExit('start %s: debtBaseline %s is sha256 %s, protocol says %s' % (code, f, got, db.get('sha256')))
    doc = json.loads(f.read_text())
    if not isinstance(doc.get('entries'), list):
        raise SystemExit('start %s: debtBaseline %s has no entries list' % (code, f))
    return {'code': code, 'path': str(f), 'pathRel': db['path'], 'sha256': got, 'entries': len(doc['entries'])}


def reference_start_check(protocol, code, ent, ref0):
    """v4-2: static check of a reference entry (S0): its commit is reference step-0, its gate table matches."""
    if ent.get('commit') != ref0:
        raise SystemExit('start %s: kind reference, commit %s is not reference step-0 %s' % (code, ent.get('commit'), ref0))
    rec = {'code': code, 'kind': 'reference', 'commit': ref0, 'label': ent.get('label')}
    if any(a in GATED_ARMS for a in ent.get('arms') or []):
        rec['debtBaseline'] = debt_baseline(protocol, code)
    return rec


def gate_cfg(protocol):
    g = protocol.get('gate')
    if not isinstance(g, dict):
        raise SystemExit('protocol gate section missing (v4-2: the checker-v8 gate of arms %s)' % list(GATED_ARMS))
    return g


def gate_text_guard(protocol):
    """v4-3 (review item 265 point 2): (terms, scope) of the gate-text guard, the same for S0 and S1: protocol
    gate.textGuard.termsFrom names the start entry whose subjectMustNotSee is the list (S1). Refuses a missing or
    empty list (fail closed)."""
    tg = gate_cfg(protocol).get('textGuard') or {}
    code = tg.get('termsFrom')
    ent = start_overrides(protocol).get(code) if code else None
    terms = subject_terms(ent or {})
    if not terms:
        raise SystemExit('protocol gate.textGuard.termsFrom %r gives no terms (v4-3: S0 and S1 share one list)' % code)
    if tg.get('snapshotScope') != 'server/src':
        raise SystemExit('protocol gate.textGuard.snapshotScope must be server/src (what the gate reads)')
    return terms, tg['snapshotScope']


def gate_script(protocol):
    return resolve_nr(gate_cfg(protocol)['script'])


def gate_switches(protocol, arm):
    """CLI switches of the gate for a gated arm: protocol gate.arms.<arm>.prescription, gate.mode (strict)."""
    g = gate_cfg(protocol)
    return {'gate': 'on', 'prescription': g['arms'][arm]['prescription'], 'mode': g['mode']}


def step_start_naming_cfg(protocol, code):
    """v8 (pilot-naming): startOverrides.entries.<code>.stepStartNaming when enabled is true, else None. The chain-run
    stays on its own arm (A0): only the round-1 prompt of every step changes."""
    ent = start_overrides(protocol).get(code) if code else None
    sn = (ent or {}).get('stepStartNaming') or {}
    return sn if sn.get('enabled') is True else None


def naming_switches(protocol):
    """v8 (pilot-naming): the gate switches of the step-start naming, written on their own in protocol
    gate.stepStartNaming (gate on, mode strict, prescription off); refuses anything else."""
    s = gate_cfg(protocol).get('stepStartNaming') or {}
    if (s.get('gate'), s.get('mode'), s.get('prescription')) != ('on', 'strict', 'off'):
        raise SystemExit('protocol gate.stepStartNaming must be gate on, mode strict, prescription off, got %s' % s)
    return {'gate': 'on', 'prescription': 'off', 'mode': 'strict'}


def naming_counts(res):
    """v8 (pilot-naming): named items of a gate output by kind (rule, decisionPoint.D1/D2/D3, dependency,
    dependencyMember), for START.json stepStartNaming."""
    out = {}
    for i in res.get('items') or []:
        k = i.get('kind') + ('.' + i['check'] if i.get('kind') == 'decisionPoint' and i.get('check') else '')
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


def gate_checks(P):
    g = gate_cfg(P)
    if sorted(g.get('arms') or {}) != list(GATED_ARMS):
        raise SystemExit('protocol gate.arms must be exactly %s' % list(GATED_ARMS))
    if g.get('mode') != 'strict':
        raise SystemExit('protocol gate.mode must be strict (design §6: the experiment uses both debt filters)')
    if g['arms']['A2'].get('prescription') != 'off' or g['arms']['A3'].get('prescription') != 'on':
        raise SystemExit('protocol gate.arms: A2 prescription off, A3 prescription on')
    if not gate_script(P).is_file():
        raise SystemExit('gate script missing: %s' % gate_script(P))
    terms, scope = gate_text_guard(P)  # v4-3: fails closed at setup too
    return ['gate = %s, mode strict, A2 prescription off, A3 on' % g['script'],
            'gate text guard: %d terms from %s, snapshot scope %s' % (len(terms), g['textGuard']['termsFrom'], scope)]


def gate_files(protocol):
    """[(label, path)] of the files the gate runs or reads: gate.dir recordFiles and measure-v1 measureRecordFiles
    (gate_v8.mjs imports scan_v1.mjs and stepnew.mjs; checker-v7 graph/units/feedback_v7 are in the checker record)."""
    g = gate_cfg(protocol)
    out = []
    for key_dir, key_files in (('dir', 'recordFiles'), ('measureDir', 'measureRecordFiles')):
        d = resolve_nr(g[key_dir])
        for rel in g[key_files]:
            out.append(('%s/%s' % (g[key_dir], rel), d / rel))
    return out


def gate_record(protocol):
    """sha256 of every gate file (RUN.json gateV8, START.json / STEP.json gateV8 of gated chain-runs)."""
    files = {}
    for label, f in gate_files(protocol):
        if not f.is_file():
            raise SystemExit('gate file missing: %s' % f)
        files[label] = sha256_file(f)
    return {'script': gate_cfg(protocol)['script'], 'files': files}


def gate_identities(res):
    """v4-2 (review item 263): the identities the gate named in its dependency_type lines (consumer class x member
    name; object-type members keep the 'member:' prefix of the gate key), sorted. Rule, decision-point and D3 lines
    are not identities of this list."""
    out = []
    for it in res.get('items') or []:
        if it.get('kind') not in ('dependency', 'dependencyMember'):
            continue
        key = str(it.get('key'))
        owner, _, name = key.split(':', 1)[-1].partition('.')
        out.append({'key': key, 'kind': it['kind'], 'owner': owner, 'name': name,
                    'locations': [[s.get('file'), s.get('line')] for s in (it.get('locations') or it.get('segs') or [])]})
    return sorted(out, key=lambda x: x['key'])


def gate_execution(rounds_gate):
    """v4-2 (review item 263): STEP.json gateExecution from the gate records of the step's rounds (ROUND.json gate):
    of the dependency identities the gate named in round 1, how many it no longer names in round 2. Round 1 named
    none -> None. No round 2 (step ended after round 1, or interrupted) -> notNamedInRound2 and ratio None. Record
    only; the stop rule does not read it."""
    if not rounds_gate or rounds_gate[0] is None:
        return None
    r1 = {x['key'] for x in rounds_gate[0].get('namedDependencyIdentities') or []}
    if not r1:
        return None
    r2g = rounds_gate[1] if len(rounds_gate) > 1 else None
    if r2g is None:
        return {'round1Named': len(r1), 'notNamedInRound2': None, 'ratio': None, 'round2': False,
                'round1Identities': sorted(r1), 'stillNamedInRound2': None}
    r2 = {x['key'] for x in r2g.get('namedDependencyIdentities') or []}
    gone = sorted(r1 - r2)
    return {'round1Named': len(r1), 'notNamedInRound2': len(gone), 'ratio': round(len(gone) / len(r1), 4), 'round2': True,
            'round1Identities': sorted(r1), 'stillNamedInRound2': sorted(r1 & r2), 'notNamedInRound2Identities': gone,
            'newInRound2': sorted(r2 - r1)}


GATE_COUNT_FIELDS = ('named', 'debtMentionsSuppressed', 'debtVanished', 'debtRelocated')


def run_gate(protocol, arm, start_dir, snap_dir, report, diff_file, debt_path, out_json, out_text, switches=None):
    """v4-2: node checker-v8/gate_v8.mjs for one gated arm (switches from protocol gate). diff_file None (the pipeline
    default) = the gate's own diffNoIndex: git diff --no-index -U0 --find-renames between <start>/server/src and
    <now>/server/src, the two exports the step analysis also reads; otherwise a git diff -U0 file (strip server/). Returns
    (parsed output JSON, seconds); GateInfraError on exit != 0, timeout, missing or unreadable output, or
    stdout/text-file mismatch (v4-3: forbiddenHits are judged by gate_round / guard_gate_text, not here)."""
    g = gate_cfg(protocol)
    sw = switches or gate_switches(protocol, arm)  # v8: the step-start naming passes naming_switches(protocol)
    t = time.monotonic()
    to = int(g.get('timeoutSeconds', 300))
    cmd = ['/opt/homebrew/bin/timeout', str(to), 'node', str(gate_script(protocol)), '--start', str(start_dir),
           '--now', str(snap_dir), '--report', str(report),
           *(['--diff', str(diff_file), '--strip-old', 'server/', '--strip-new', 'server/'] if diff_file else []),
           '--gate', sw['gate'], '--prescription', sw['prescription'], '--mode', sw['mode'],
           '--debt', str(debt_path), '--out-json', str(out_json), '--out-text', str(out_text)]
    try:
        r = sh(cmd, env=BASE_ENV, check=False, timeout=to + 30)
    except subprocess.TimeoutExpired:
        raise GateInfraError('gate_v8 timed out (%s s)' % to)
    secs = round(time.monotonic() - t, 2)
    if r.returncode != 0 or not Path(out_json).is_file() or not Path(out_text).is_file():
        raise GateInfraError('gate_v8 failed (arm %s, exit %s): %s' % (arm, r.returncode, (r.stderr or '')[-1500:]))
    try:
        res = json.loads(Path(out_json).read_text())
    except ValueError as e:
        raise GateInfraError('gate_v8 output unreadable: %s' % e)
    if res.get('text') != Path(out_text).read_text():
        raise GateInfraError('gate_v8 text file differs from the text of its JSON output')
    # v4-3 (review item 265 point 2): the gate's own forbidden words (feedback_v8_wording.json forbidden; the wording
    # itself is checked clean at load, so a hit comes from the snapshot) are no longer refused here: gate_round puts
    # them through guard_gate_text with the textGuard list (counted when the snapshot has them, else refused)
    fh = res.get('forbiddenHits')
    if fh is not None and (not isinstance(fh, list) or not all(isinstance(h, dict) and isinstance(h.get('word'), str) for h in fh)):
        raise GateInfraError('gate_v8 forbiddenHits unreadable: %r' % (fh,))
    want = {'gate': True, 'prescription': sw['prescription'] == 'on', 'mode': sw['mode']}
    if res.get('switches') != want:
        raise GateInfraError('gate_v8 switches %s, protocol gives %s' % (res.get('switches'), want))
    return res, secs


# mount owner (review item 262 point 5). A probe container with the subject image, the subject's /work and /runtime
# mounts and its read-only material mounts (the same mount arguments) reads the owner of /work, of each material mount
# and of every first-level entry of the workspace, before the round prompt is sent.
MOUNT_PROBE_PY = (
    "import json,os,pwd\n"
    "def row(p,kind):\n"
    "    try:\n"
    "        st=os.lstat(p)\n"
    "    except OSError as e:\n"
    "        return {'path':p,'kind':kind,'error':type(e).__name__}\n"
    "    try:\n"
    "        n=pwd.getpwuid(st.st_uid).pw_name\n"
    "    except KeyError:\n"
    "        n=None\n"
    "    return {'path':p,'kind':kind,'uid':st.st_uid,'gid':st.st_gid,'user':n}\n"
    "m=json.loads(os.environ['C7_MATERIAL_MOUNTS'])\n"
    "rows=[row('/work','mountRoot')]+[row('/work/'+x,'mountRoot') for x in m]\n"
    "rows+=[row('/work/'+x,'content') for x in sorted(os.listdir('/work'))[:500] if x not in m]\n"
    "u=os.getuid()\n"
    "print(json.dumps({'uid':u,'user':pwd.getpwuid(u).pw_name,'rows':rows}))\n")


def mount_owner_cfg(protocol):
    return (protocol.get('workspace') or {}).get('mountOwnerCheck') or {}


def mount_owner_probe(ws, runtime, task_files, image, label_args=()):
    """One probe container (--network none, COMMON limits, the subject's mounts); returns the parsed JSON (or an
    'error' record when docker or the probe failed)."""
    name = 'c7-owner-' + uuid.uuid4().hex[:10]
    args = ['docker', 'run', '--rm', '--name', name, '--network', 'none', *COMMON, *label_args,
            *mount(ws, '/work', False), *mount(runtime, '/runtime', False)]
    for f in task_files:
        args += mount(f, '/work/' + Path(f).name)
    args += ['-e', 'C7_MATERIAL_MOUNTS=' + json.dumps([Path(f).name for f in task_files]), image,
             'python3', '-I', '-c', MOUNT_PROBE_PY]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        docker_rm(name)
        return {'error': 'probe container timed out'}
    if r.returncode != 0:
        return {'error': 'probe exit %s: %s' % (r.returncode, r.stderr[-500:])}
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {'error': 'probe output unreadable: %r' % r.stdout[:300]}


def mount_owner_verdict(probe, cfg):
    """Problems (list of str) of one probe against protocol workspace.mountOwnerCheck: the probe ran as the subject
    user (subjectUser / subjectUid); every first-level workspace entry ('content') has owner contentsUid; mount roots
    (/work and each material mount) have mountRootsUid when it is not null (null = recorded, not asserted)."""
    if probe.get('error'):
        return [probe['error']]
    p = []
    if probe.get('uid') != cfg['subjectUid'] or probe.get('user') != cfg['subjectUser']:
        p.append('probe ran as %s/%s, subject user is %s/%s' % (probe.get('user'), probe.get('uid'), cfg['subjectUser'],
                                                                cfg['subjectUid']))
    rows = probe.get('rows') or []
    content = [x for x in rows if x['kind'] == 'content']
    if not content:
        p.append('no workspace entry under /work to check')
    for x in rows:
        if x.get('error'):
            p.append('%s: %s' % (x['path'], x['error']))
            continue
        want = cfg['contentsUid'] if x['kind'] == 'content' else cfg.get('mountRootsUid')
        if want is not None and x['uid'] != want:
            p.append('%s (%s) owner uid %s, expected %s' % (x['path'], x['kind'], x['uid'], want))
    return p


def mount_owner_check(cfg, probe_fn, on_retry=None):
    """Probe, compare; not equal -> on_retry(record) and one more probe; still not equal -> MountOwnerError. Returns
    the record (attempts with their probes and problems, result equal | equal_after_retry)."""
    rec = {'expected': {k: cfg.get(k) for k in ('subjectUser', 'subjectUid', 'contentsUid', 'mountRootsUid')},
           'attempts': []}
    for i in range(1 + int(cfg.get('retries', 1))):
        probe = probe_fn()
        prob = mount_owner_verdict(probe, cfg)
        rec['attempts'].append({'attempt': i + 1, 'probe': probe, 'problems': prob, 'at': utcnow()})
        if not prob:
            rec['result'] = 'equal' if i == 0 else 'equal_after_retry'
            rec['mountRoots'] = sorted({(x['path'], x.get('uid')) for x in (probe.get('rows') or []) if x['kind'] == 'mountRoot'})
            return rec
        if i == 0 and on_retry:
            on_retry(rec)
    rec['result'] = 'not_equal_after_retry'
    raise MountOwnerError('mount owner under /work not as expected after %d probes: %s'
                          % (len(rec['attempts']), '; '.join(rec['attempts'][-1]['problems'])[:1500]), rec)


def subject_terms(entry):
    """Strings that must never reach anything the subject can read (protocol entry subjectMustNotSee)."""
    return [t for t in (entry.get('subjectMustNotSee') or []) if isinstance(t, str) and t]


def term_hits(text, terms):
    low = (text or '').casefold()
    return sorted({t for t in terms if t.casefold() in low})


def term_count(text, term):
    return (text or '').casefold().count(term.casefold())


def guard_subject_text(where, text, terms, allowed=None):
    """v4-1: fail closed when a subject-visible text carries a start-override term. allowed = {term: count}: that
    many occurrences of the term are known and do not count (protocol subjectTermAllowances; a different count
    fails). Returns the record."""
    hits = term_hits(text, terms)
    allowed = allowed or {}
    bad = [t for t in hits if term_count(text, t) != allowed.get(t, 0)]
    bad += [t for t in allowed if t not in hits and allowed[t]]
    if bad:
        raise SystemExit('start override: subject-visible %s contains %s (allowed %s); refused (nothing is sent)'
                         % (where, {t: term_count(text, t) for t in sorted(set(bad))}, allowed))
    return {'where': where, 'chars': len(text or ''), 'hits': [], 'allowed': {t: allowed[t] for t in hits}}


GATE_GUARD_MAX_FILES = 20000
GATE_GUARD_MAX_BYTES = 4 << 20


def snapshot_term_counts(snap_dir, terms, scope='server/src'):
    """v4-3 (review item 265 point 2): occurrences of each term (case-insensitive substring, as term_hits) in the
    round snapshot under <snap_dir>/<scope>: every file's path relative to <snap_dir>/server plus its text (utf-8,
    errors replaced). scope = server/src because that is all the gate reads (gate_v8 diffs the two server/src trees;
    the prescription quotes a src file of the snapshot). Capped (GATE_GUARD_MAX_FILES files, GATE_GUARD_MAX_BYTES per
    file; a bigger file counts its first bytes only, recorded). Returns ({term: n}, record)."""
    root = Path(snap_dir) / scope
    counts = {t: 0 for t in terms}
    rec = {'scope': scope, 'files': 0, 'truncatedFiles': [], 'capped': False}
    if not root.is_dir():
        rec['missing'] = True
        return counts, rec
    base = Path(snap_dir) / 'server'
    for p in sorted(root.rglob('*')):
        if not p.is_file() or p.is_symlink():
            continue
        if rec['files'] >= GATE_GUARD_MAX_FILES:
            rec['capped'] = True
            break
        rec['files'] += 1
        with p.open('rb') as fh:
            raw = fh.read(GATE_GUARD_MAX_BYTES + 1)
        if len(raw) > GATE_GUARD_MAX_BYTES:
            rec['truncatedFiles'].append(str(p.relative_to(base)))
            raw = raw[:GATE_GUARD_MAX_BYTES]
        blob = (str(p.relative_to(base)) + '\n' + raw.decode('utf-8', errors='replace')).casefold()
        for t in terms:
            counts[t] += blob.count(t.casefold())
    return counts, rec


def guard_gate_text(where, text, terms, snap_dir, scope='server/src', gate_forbidden=()):
    """v4-3 (review item 265 point 2): the gate text of S0 and S1 is checked against one term list (protocol
    gate.textGuard.termsFrom = the S1 subjectMustNotSee). A term that is in the gate text AND in the round snapshot
    (scope, see snapshot_term_counts; the subject wrote it or the repository has it, so the subject already sees it in
    /work) is counted, not refused; a term in the gate text that the snapshot does not have is refused:
    GateTextBlocked (a GateInfraError: the chain-run stops, infrastructure, before anything is sent). Returns the
    record (ROUND.json gate.guard): hits, per term {gateText, snapshot} counts, counted (not refused)."""
    gf = sorted({w for w in gate_forbidden if w})
    hits = sorted(set(term_hits(text, terms)) | set(term_hits(text, gf)))
    rec = {'where': where, 'chars': len(text or ''), 'terms': len(terms), 'rule': 'review item 265 point 2',
           'hits': hits, 'counted': {}, 'blocked': [],
           # the gate's own forbiddenHits words go through the same rule (v4-3); listed with their source
           'gateForbiddenHits': gf, 'source': {t: ('textGuard' if t in terms else '') + ('+' if t in terms and t in gf else '')
                                                + ('gateForbidden' if t in gf else '') for t in hits}}
    if not hits:
        rec['snapshot'] = None
        return rec
    snap, srec = snapshot_term_counts(snap_dir, hits, scope)
    rec['snapshot'] = srec
    for t in hits:
        row = {'gateText': term_count(text, t), 'snapshot': snap[t]}
        (rec['counted'].__setitem__(t, row) if snap[t] > 0 else rec['blocked'].append({'term': t, **row}))
    if rec['blocked']:
        raise GateTextBlocked('%s: gate text has %s, not in the round snapshot (%s); refused (nothing is sent)'
                              % (where, rec['blocked'], scope), rec)
    return rec


def strip_gate_text(prompt, gate_text):
    """v4-3: the prompt with the gate text taken out once (it was guarded on its own by guard_gate_text); the rest of
    the prompt (prompts.repair*, test names) still goes through the S1 prompt guard."""
    if gate_text and gate_text in prompt:
        return prompt.replace(gate_text, '', 1)
    return prompt


def term_allowances(ent, mode):
    """v4-1: protocol startOverrides.entries.<c>.subjectTermAllowances = {status, items: [{term, source, count,
    sha256}]}; source 'material:<path under the run materials>' (sha256 of that file must match) or
    'hiddenTestNames' (the term in hidden-test case names; in a prompt a line '- <known case name>' is skipped).
    status 'placeholder' = dry runs and mock-live only; the pilot refuses it (as betweenSteps.subjectSupports)."""
    al = ent.get('subjectTermAllowances') or {'status': 'final', 'items': []}
    if mode == 'pilot' and al.get('status') != 'final':
        raise SystemExit('start override: subjectTermAllowances status %r; the pilot needs "final" (owner confirms)'
                         % al.get('status'))
    return al


def strip_known_test_lines(text, names):
    """Lines '- <name>' with a known hidden-test case name are removed before a prompt is scanned."""
    return '\n'.join(ln for ln in (text or '').split('\n') if not (ln.startswith('- ') and ln[2:] in names))


def protocol_subject_texts(protocol):
    """Every protocol string that can become subject-visible text: prompts, nudges, the startup-failed line."""
    out = []

    def walk(v, path):
        if isinstance(v, str):
            out.append((path, v))
        elif isinstance(v, dict):
            for k2, v2 in v.items():
                walk(v2, path + '.' + k2)
        elif isinstance(v, list):
            for i, v2 in enumerate(v):
                walk(v2, '%s[%d]' % (path, i))
    walk(protocol.get('prompts'), 'prompts')
    walk((protocol.get('rounds') or {}).get('firstNudge'), 'rounds.firstNudge')
    walk((((protocol.get('functionalFloor') or {}).get('hiddenTests') or {}).get('noReport') or {}).get('feedbackLine'),
         'functionalFloor.hiddenTests.noReport.feedbackLine')
    return out


def validate_start_override(protocol, code, chain, arm):
    """Refuses an unknown code, another chain, or an arm the entry does not allow (v4-2: S1 allows A0, A2, A3; S0, a
    reference entry, allows A0, A2)."""
    ent = start_overrides(protocol).get(code)
    if ent is None:
        raise SystemExit('chain-run start %r is not in protocol startOverrides.entries %s'
                         % (code, sorted(start_overrides(protocol))))
    if ent.get('chain') != chain:
        raise SystemExit('start override %s is for chain %s, not %s' % (code, ent.get('chain'), chain))
    if arm not in (ent.get('arms') or []):
        raise SystemExit('start override %s allows arms %s, not %s (%s)'
                         % (code, ent.get('arms'), arm, ent.get('armsNote') or ''))
    return ent


def start_override_repo(ent):
    p = str(ent['sourceGit'])
    return Path(p) if p.startswith('/') else resolve_nr(p)


def start_override_check(protocol, code, ent, ref0):
    """Static checks of one entry (setup and preflight): repo, branch head, tag, commit, parent = reference step-0,
    tree, the hidden-test start check file (sha256 and verdict), the commit message and the start-vs-step-0 diff
    free of the entry's terms, and the term counts of the two trees equal. Returns the record; SystemExit on failure."""
    repo = start_override_repo(ent)
    g = lambda *a, **kw: sh(['git', '--git-dir', str(repo), *a], env=GIT_ENV_RAW, **kw)  # noqa: E731
    if not (repo / 'objects').is_dir():
        raise SystemExit('start override %s: repo not found: %s' % (code, repo))
    head = g('rev-parse', 'refs/heads/' + ent['branch'] + '^{commit}').stdout.strip()
    tagc = g('rev-parse', ent['tag'] + '^{commit}').stdout.strip()
    if not (head == tagc == ent['commit']):
        raise SystemExit('start override %s: branch %s = %s, tag %s = %s, protocol commit %s differ'
                         % (code, ent['branch'], head, ent['tag'], tagc, ent['commit']))
    parents = g('rev-list', '--parents', '-n', '1', ent['commit']).stdout.split()[1:]
    if parents != [ref0] or ent.get('parent') != ref0:
        raise SystemExit('start override %s: parent %s, protocol parent %s, reference step-0 %s'
                         % (code, parents, ent.get('parent'), ref0))
    tree = g('rev-parse', ent['commit'] + '^{tree}').stdout.strip()
    if tree != ent.get('tree'):
        raise SystemExit('start override %s: tree %s, protocol tree %s' % (code, tree, ent.get('tree')))
    terms = subject_terms(ent)
    msg = g('log', '-1', '--format=%B', ent['commit']).stdout
    diff = g('diff', ref0, ent['commit']).stdout
    if term_hits(diff, terms):
        raise SystemExit('start override %s: the start-vs-step-0 diff contains %s' % (code, term_hits(diff, terms)))
    counts = {}
    for t in terms:
        c = []
        for rev in (ref0, ent['commit']):
            r = g('grep', '-i', '-c', '-F', '-e', t, rev, check=False)
            c.append(sorted(ln.split(':', 1)[1] for ln in r.stdout.splitlines()))
        if c[0] != c[1]:
            raise SystemExit('start override %s: term %r occurs differently in the start tree and in step-0' % (code, t))
        counts[t] = len(c[0])
    hc = ent.get('hiddenStartCheck') or {}
    hpath = resolve_nr(hc['path']) if hc.get('path') else None
    if not hpath or not hpath.is_file() or sha256_file(hpath) != hc.get('sha256'):
        raise SystemExit('start override %s: hiddenStartCheck file missing or sha256 differs (%s)' % (code, hpath))
    hdoc = json.loads(hpath.read_text())
    if hdoc.get('verdict') != 'same' or hdoc.get('startCommit') != ent['commit'] or hdoc.get('referenceCommit') != ref0:
        raise SystemExit('start override %s: hiddenStartCheck verdict %r for %s vs %s'
                         % (code, hdoc.get('verdict'), hdoc.get('startCommit'), hdoc.get('referenceCommit')))
    lock = g('show', ent['commit'] + ':server/package-lock.json', binary=True).stdout
    return {'code': code, 'label': ent.get('label'), 'repo': str(repo), 'branch': ent['branch'], 'tag': ent['tag'],
            'commit': ent['commit'], 'parent': ref0, 'tree': tree,
            'messageSha256': hashlib.sha256(msg.encode()).hexdigest(),
            'diffSha256': hashlib.sha256(diff.encode()).hexdigest(), 'termsChecked': len(terms),
            'termCountsSameAsStep0': counts, 'lockfileSha256': hashlib.sha256(lock).hexdigest(),
            'hiddenStartCheck': {'path': str(hpath), 'sha256': hc.get('sha256'), 'verdict': hdoc.get('verdict'),
                                 'tests': hdoc.get('tests')},
            'debtBaseline': debt_baseline(protocol, code) if any(a in GATED_ARMS for a in ent.get('arms') or [])
            or step_start_naming_cfg(protocol, code) else None}


def workspace_git_record(ws):
    """v4-1: what `git` shows inside a fresh step workspace (read-only commands only; recorded in START.json for every
    chain-run, asserted for start-override chain-runs: one commit 'Step start', no parent, no tag, no remote, one
    branch, one reflog entry)."""
    g = lambda *a: sh(['git', *a], cwd=ws, check=False).stdout  # noqa: E731
    rec = {'log': g('log', '--all', '--format=%H %P|%an <%ae>|%s').splitlines(),
           'refs': g('for-each-ref', '--format=%(refname)').splitlines(),
           'remotes': g('remote').splitlines(), 'tags': g('tag').splitlines(),
           'reflog': [ln.split(' ', 2)[-1] for ln in g('reflog', '--format=%gs').splitlines()],
           'stash': g('stash', 'list').splitlines()}
    rec['ok'] = (len(rec['log']) == 1 and rec['log'][0].endswith('|Step start') and len(rec['log'][0].split('|')[0].split()) == 1
                 and rec['refs'] == ['refs/heads/main'] and not rec['remotes'] and not rec['tags'] and not rec['stash'])
    return rec


# ---------------------------------------------------------------- formal F4: status line and nudge (rounds.firstNudge)
# Ported from v3-drafts/bigtask-02/pipeline/workflow.py (appendix BIG02 sections 3 and 5); the memwatch parts of
# the merged-round pipeline are not in v2 and are not ported.
STATUS_LINE_MAX_CHARS = 2000  # a recorded status line is cut here (record only)


def first_nudge(protocol, r):
    """The rounds.firstNudge block when nudges apply to round r (the first attempt only), else None."""
    cfg = (protocol.get('rounds') or {}).get('firstNudge') or {}
    return cfg if cfg.get('enabled') and r == 1 else None


def final_message(call):
    """The subject's final message of one call: claude_code = the text of the result row, codex = the last
    agent_message (driver_codex.parse_trace puts it in result.result). None when the call has no result."""
    res = (call or {}).get('result')
    if isinstance(res, dict):
        v = res.get('result')
        return v if isinstance(v, str) else ('' if v is None else str(v))
    return res if isinstance(res, str) else None


def normalise_status_line(line, cfg):
    """rounds.firstNudge.statusNormalisation steps 2-4: strip whitespace and markdown symbols * _ ` # > at both
    ends, drop one trailing ideographic full stop (U+3002) or ., strip again, half-width : -> the full-width colon (U+FF1A)"""
    s = re.sub(cfg['statusStripRegex'], '', line)
    s = re.sub(cfg['statusTrailingPeriodRegex'], '', s)
    s = re.sub(cfg['statusStripRegex'], '', s)
    return s.replace(':', '\uff1a')


def parse_status(text, protocol):
    """Only the last non-empty line of the final message counts (split on \\n, a trailing \\r dropped,
    whitespace-only lines skipped). The line is normalised (normalise_status_line), then: contains Status and written and
    not incomplete -> done; contains Status and incomplete and not written -> not_done (reason may be empty); else unparsed with
    reason empty | no_status_word | both_words | no_match. Returns {statusLine (raw), normalisedLine, parsed, reason,
    notDoneReason}."""
    cfg = protocol['rounds']['firstNudge']
    lines = [ln[:-1] if ln.endswith('\r') else ln for ln in str(text or '').split('\n')]
    lines = [ln for ln in lines if ln.strip()]
    if not lines:
        return {'statusLine': None, 'normalisedLine': None, 'parsed': 'unparsed', 'reason': 'empty', 'notDoneReason': None}
    last = lines[-1]
    norm = normalise_status_line(last, cfg)
    rec = {'statusLine': last[:STATUS_LINE_MAX_CHARS], 'statusLineTruncated': len(last) > STATUS_LINE_MAX_CHARS,
           'normalisedLine': norm[:STATUS_LINE_MAX_CHARS], 'notDoneReason': None}
    if re.search(cfg['statusDone'], norm):
        return {**rec, 'parsed': 'done', 'reason': None}
    if re.search(cfg['statusNotDone'], norm):
        why = re.sub(r'^[\uff1a:]?\s*', '', norm.split('incomplete', 1)[1])
        return {**rec, 'parsed': 'not_done', 'reason': None, 'notDoneReason': why[:STATUS_LINE_MAX_CHARS]}
    reason = 'no_status_word' if 'Status' not in norm else ('both_words' if 'written' in norm and 'incomplete' in norm else 'no_match')
    return {**rec, 'parsed': 'unparsed', 'reason': reason}


def nudge_decision(cfg, r, stopped, infra, call, parsed, nudges, wall_left, session):
    """Why the first attempt ends here (a string), or None = send the next nudge. Order: not the first attempt /
    nudges off, STOP file, infrastructure (the v2 rules already used their retries), timeout (wall used), status
    done, maxNudges used, wall left under minWallSecondsLeft, no session to resume."""
    if r != 1:
        return 'not_applicable_repair'
    if not cfg:
        return 'nudges_disabled'
    if stopped:
        return 'stop_file'
    if infra:
        return 'infrastructure'
    if call.get('timed_out'):
        return 'timed_out'
    if parsed == 'done':
        return 'done'
    if nudges >= int(cfg['maxNudges']):
        return 'max_nudges'
    if wall_left < float(cfg.get('minWallSecondsLeft', 1)):
        return 'wall_used'
    if not session:
        return 'no_session'
    return None


def status_vs_tests(parsed, tests_ok):
    """Record: the subject's own status against the hidden tests (never part of the stop rule)."""
    if parsed == 'done' and not tests_ok:
        return 'claims_done_tests_failed'
    if parsed == 'not_done' and tests_ok:
        return 'claims_not_done_tests_passed'
    return None


# ---------------------------------------------------------------- formal F5: measure-3 record per round
def conventions_summary(rep):
    """ROUND.json fileKindConventions from a checker-v6 report (step.json or cum.json): counts only, the sites stay
    in the report. None when the report has no fileKindConventions key."""
    fk = (rep or {}).get('fileKindConventions')
    if not isinstance(fk, dict):
        return None
    main, small, ro = fk.get('main') or {}, fk.get('small') or {}, fk.get('reportOnly') or {}
    return {'addedLines': fk.get('addedLines'), 'addedSrcFiles': fk.get('addedSrcFiles'),
            'mainViolations': main.get('violations'), 'mainOpportunities': main.get('opportunities'),
            'smallViolations': small.get('violations'), 'smallOpportunities': small.get('opportunities'),
            'reportOnlyViolations': ro.get('violations'), 'reportOnlyOpportunities': ro.get('opportunities'),
            'violationRows': len(fk.get('violations') or [])}


# ---------------------------------------------------------------- formal F7: granularity switch (7step | 3-2-2)
# Off by default (protocol granularity.mode = 7step). 3-2-2 reuses the merged-round pieces of
# v3-drafts/bigtask-02/pipeline/workflow.py (big_rounds, big_round, round_tags, load_hidden, apply_exclusions and the
# setup / floor branches) and its statements and hidden-test files (read only); checker v6, graph v6, the livepage
# switch and the status-line nudge are the same code as the 7-step path. Not ported from bigtask-02: the
# hook-timeout / OOM retries of hidden test files, the memwatch rule, the checker rerun, the launch gate and the
# checkpoint script (they are not in v2 either).
GRANULARITIES = ('7step', '3-2-2')


def granularity(protocol):
    return (protocol.get('granularity') or {}).get('mode') or '7step'


def merged(protocol):
    return granularity(protocol) == '3-2-2'


def apply_granularity(protocol, override=None):
    """Resolve protocol granularity at load time (idempotent). 7step: nothing changes (protocol steps 7, v2 walls,
    prompts.initial). 3-2-2: protocol.bigtask = granularity.merged322 (humanSteps, rounds, tasksDir, hiddenTests),
    steps = number of merged rounds, rounds.wallSeconds / stepMaxSeconds and rounds.firstNudge.maxNudges from
    granularity.merged322. prompts (initial, initialB, nudge, repair) and the B livepage are the 7-step ones (review
    2026-10-27 dry-run ruling 5: the granularity arm compares granularity only). override: dry-run / mock-live
    --granularity."""
    g = protocol.setdefault('granularity', {})
    mode = override or g.get('mode') or '7step'
    if mode not in GRANULARITIES:
        raise SystemExit('granularity %r is not one of %s' % (mode, ', '.join(GRANULARITIES)))
    g['mode'] = mode
    if mode == '7step':
        if 'bigtask' in protocol:
            raise SystemExit('protocol has a bigtask section but granularity 7step')
        return protocol
    m = g['merged322']
    protocol['bigtask'] = {x: m[x] for x in ('granularity', 'humanSteps', 'rounds', 'tasksDir', 'hiddenTests')}
    protocol['steps'] = len(m['rounds'])
    protocol['rounds']['wallSeconds'] = dict(m['wallSeconds'])
    protocol['rounds']['stepMaxSeconds'] = m['stepMaxSeconds']
    protocol['rounds']['firstNudge']['maxNudges'] = m['maxNudges']
    big_rounds(protocol)
    return protocol


def big_rounds(protocol):
    """bigtask.rounds: [{'round': j, 'steps': [human steps], 'referenceEndStep': e}] for j = 1..protocol steps.
    Checks that the rounds cover human steps 1..humanSteps once each, in order, and that steps == len(rounds)."""
    bt = protocol.get('bigtask')
    if not bt:
        raise SystemExit('protocol has no bigtask section (granularity 3-2-2 not applied)')
    rounds = bt['rounds']
    flat = [x for r in rounds for x in r['steps']]
    if flat != list(range(1, bt['humanSteps'] + 1)) or [r['round'] for r in rounds] != list(range(1, len(rounds) + 1)) \
            or protocol['steps'] != len(rounds) or any(r['referenceEndStep'] != r['steps'][-1] for r in rounds):
        raise SystemExit('bigtask.rounds must cover human steps 1..%d in order, one round per pipeline step'
                         % bt['humanSteps'])
    return rounds


def big_round(protocol, k):
    return big_rounds(protocol)[k - 1]


def round_tags(protocol, chain, k):
    """(end tag, start tag) of merged round k: end = reference tag of its last human step, start = reset target =
    end tag of the previous round (round 1: step-0)."""
    tag = protocol['chains'][chain]['tagPattern']
    if k == 0:
        return tag.format(k=0), None
    rr = big_rounds(protocol)
    end = rr[k - 1]['referenceEndStep']
    prev = rr[k - 2]['referenceEndStep'] if k >= 2 else 0
    return tag.format(k=end), tag.format(k=prev)


def load_hidden(protocol):
    """bigtask.hiddenTests: union file (ROUND_TESTS.json) and exclusions (EXCLUDED.json). Returns
    {round: {'groups': [...], 'excludedFiles': {(step, file)}, 'excludedCases': {fullName: rec}}}."""
    H = protocol['bigtask']['hiddenTests']
    union = json.loads(paths.resolve(H['union']).read_text())
    excl = json.loads(paths.resolve(H['excluded']).read_text())
    for key in ('unionSha256', 'excludedSha256'):
        f = H['union'] if key == 'unionSha256' else H['excluded']
        if H.get(key) and sha256_file(paths.resolve(f)) != H[key]:
            raise SystemExit('3-2-2 %s sha256 differs from protocol granularity.merged322.hiddenTests.%s' % (f, key))
    out = {}
    for r in union['rounds']:
        j = r['round']
        ex = [e for e in excl.get('excluded', []) if e['round'] == j]
        out[j] = {'groups': r['groups'],
                  'excludedFiles': {(e['step'], e['file']) for e in ex if e.get('fullName') is None},
                  'excludedCases': {e['fullName']: e for e in ex if e.get('fullName') is not None}}
    return out


def apply_exclusions(hidden, excl):
    """bigtask: drop the cases EXCLUDED.json lists for this round (failed on the reference round end because a
    later step of the round changed the behaviour) from cases / passed / failed / total / failing. The raw numbers
    stay in beforeExclusion, the dropped cases (with their status in this run) in excludedCases. Nothing else changes
    (a file that failed to load or did not start is never excluded by a case entry)."""
    if not excl or not isinstance(hidden, dict) or not hidden.get('cases'):
        return hidden
    bad = ('failed', 'suite_failed', 'startup_failed', 'oom_killed')
    keep, dropped = [], []
    for c in hidden['cases']:
        e = excl.get(c.get('fullName')) if c.get('fullName') is not None else None
        if e is not None and (not e.get('file') or e['file'] == c.get('file')):
            dropped.append({'file': c.get('file'), 'fullName': c.get('fullName'), 'status': c.get('status'),
                            'excludedBecause': e.get('reason')})
        else:
            keep.append(c)
    names = {c['fullName'] for c in dropped}
    seen = {c.get('fullName') for c in hidden['cases']}
    return {**hidden, 'cases': keep, 'excludedCases': dropped,
            'excludedNotSeen': sorted(n for n in excl if n not in seen),
            'beforeExclusion': {x: hidden.get(x) for x in ('passed', 'failed', 'total', 'failing')},
            'passed': sum(c['status'] == 'passed' for c in keep), 'failed': sum(c['status'] in bad for c in keep),
            'total': len(keep), 'failing': [n for n in (hidden.get('failing') or []) if n not in names]}


STARTUP_RETRY_FILE = 'hidden-startup-retries.jsonl'  # r141 (1): hidden-tests/tools/server.ts STARTUP_RETRY_LOG (/work)
MAX_RETRY_LINES = 1000
BAD_CASE = ('failed', 'suite_failed', 'startup_failed', 'oom_killed')


def record_only_tests(dirs):
    """r141 (2) (v3-31): record-only hidden tests from the META.json next to the tests (hidden-tests make_meta.py:
    tests[i].recordOnly + recordOnlyReason, top-level recordOnlyTests). [{name, file, reason, metaDir, metaSha256}].
    A name in recordOnlyTests without a recordOnly test entry (or the reverse) stops setup."""
    out = []
    for d in dirs:
        m = Path(d) / 'META.json'
        if not m.is_file():
            continue
        meta = json.loads(m.read_text())
        listed = list(meta.get('recordOnlyTests') or [])
        flagged = [t for t in meta.get('tests') or [] if t.get('recordOnly')]
        if sorted(listed) != sorted(t.get('name') for t in flagged):
            raise SystemExit('%s: recordOnlyTests %s != tests flagged recordOnly %s'
                             % (m, sorted(listed), sorted(t.get('name') for t in flagged)))
        sha = sha256_file(m)
        out += [{'name': t['name'], 'file': t.get('file'), 'reason': t.get('recordOnlyReason'),
                 'metaDir': Path(d).name, 'metaSha256': sha} for t in flagged]
    return out


def apply_record_only(hidden, recs):
    """r141 (2) (v3-31): same rule as hidden-tests/tools/summarize_runs.py (mirrored, not imported): a record-only
    test's status is listed apart (hidden.recordOnly {name: {status, file, reason}}; status None = not seen, e.g. its
    file did not start) and never counted: it leaves cases / passed / failed / total / failing, so it cannot make
    tests_ok false, start a repair round, reach the repair prompt or the stop rule. Same in every arm. The raw numbers
    stay in beforeRecordOnly. A file-level failure (failed to load, startup_failed) is never removed."""
    if not recs or not isinstance(hidden, dict):
        return hidden
    by = {r['name']: r for r in recs}
    keep, seen = [], {}
    for c in hidden.get('cases') or []:
        r = by.get(c.get('fullName')) if c.get('fullName') is not None else None
        if r is not None and (not r.get('file') or r['file'] == c.get('file')):
            seen[c['fullName']] = c.get('status')
        else:
            keep.append(c)
    out = {**hidden, 'recordOnly': {n: {'status': seen.get(n), 'file': r.get('file'), 'reason': r.get('reason')}
                                    for n, r in by.items()}}
    if seen:
        out.update(beforeRecordOnly={x: hidden.get(x) for x in ('passed', 'failed', 'total', 'failing')}, cases=keep,
                   passed=sum(c['status'] == 'passed' for c in keep), failed=sum(c['status'] in BAD_CASE for c in keep),
                   total=len(keep), failing=[n for n in (hidden.get('failing') or []) if n not in seen])
    return out


def startup_retries(work, out, protocol):
    """r141 (1) (v3-31): retries of the hidden-test harness after the fixed startup index race signature. Reads
    <work>/hidden-startup-retries.jsonl (one JSON line per retry, written by tools/server.ts), copies it to
    <out>/startup-retries.jsonl. Infrastructure, never a subject failure: {count, noteCounts (FLOOR notes of the
    retry note: {test file: count}), signatureSha256, signatureMatches (lines whose signatureSha256 = protocol),
    infrastructure: True, subjectEvent: False}."""
    cfg = protocol['functionalFloor']['hiddenTests'].get('startupRetry') or {}
    f = Path(work) / STARTUP_RETRY_FILE
    lines = [x for x in f.read_text(errors='replace').splitlines()[:MAX_RETRY_LINES] if x.strip()] if f.is_file() else []
    if f.is_file():
        shutil.copy(f, Path(out) / 'startup-retries.jsonl')
    sigs = []
    for x in lines:
        try:
            sigs.append(json.loads(x).get('signatureSha256'))
        except ValueError:
            sigs.append(None)
    return {'count': len(lines), 'signatureSha256': cfg.get('signatureSha256'),
            'signatureMatches': sum(1 for s in sigs if s and s == cfg.get('signatureSha256')),
            'infrastructure': True, 'subjectEvent': False}


def retry_note_counts(protocol, notes):
    note = (protocol['functionalFloor']['hiddenTests'].get('startupRetry') or {}).get('note')
    return dict((notes or {}).get(note) or {}) if note else {}


# ---------------------------------------------------------------- 5.2 (v3-34 .. v3-36): W1 chain, cumulative floor,
# round-1 coverage, jitter rerun (review items 145 (a), 147, 148)
MAX_TOOL_FILES = 200
MAX_COVERAGE_FUNCTIONS = 50000


def apply_chain_steps(protocol, chain):
    """v3-34: a chain with its own step count (protocol chains.<c>.steps, W1: 22) sets protocol steps at load time.
    Idempotent; records protocol.chainSteps. 3-2-2 granularity refuses such a chain (its merged rounds are 7-step)."""
    c = (protocol.get('chains') or {}).get(chain)
    if c is None:
        raise SystemExit('chain %r is not in protocol chains (%s)' % (chain, ', '.join(sorted(protocol.get('chains') or {}))))
    n = c.get('steps')
    rec = protocol.setdefault('chainSteps', {'default': protocol['steps'], 'chain': None, 'steps': protocol['steps']})
    if n is None:
        if rec['chain'] is not None and rec['chain'] != chain:
            raise SystemExit('one run, one chain step count: %s already set steps %d' % (rec['chain'], rec['steps']))
        return protocol
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise SystemExit('chains.%s.steps must be a positive integer' % chain)
    if merged(protocol):
        raise SystemExit('chain %s has its own steps (%d); granularity 3-2-2 is not defined for it' % (chain, n))
    if rec['chain'] not in (None, chain):
        raise SystemExit('one run, one chain step count: %s already set steps %d' % (rec['chain'], rec['steps']))
    protocol['steps'] = n
    rec.update(chain=chain, steps=n)
    return protocol


def hidden_tests_cfg(protocol, chain):
    """v3-34: chains.<c>.hiddenTests (W1: cumulative step-NN folders + tools/), None for the chain7 layout."""
    return ((protocol.get('chains') or {}).get(chain) or {}).get('hiddenTests')


def cumulative_step_dirs(hcfg, k):
    """[(j, folder)] for every <stepPattern> folder with j <= k that exists (W1: steps with hidden tests)."""
    root = resolve_nr(hcfg['dir'])
    out = []
    for j in range(1, k + 1):
        d = root / hcfg['stepPattern'].format(k=j)
        if d.is_dir():
            out.append((j, d))
    return out


def superseded_exclusions(dirs, k):
    """v3-34: {test name: rec} of the META.json tests with supersededAt <= k (3.3: superseded, not a conflict);
    rec = {file, reason, step, supersededAt, metaSha256} in the apply_exclusions shape (reason -> excludedBecause)."""
    out = {}
    for j, d in dirs:
        m = Path(d) / 'META.json'
        if not m.is_file():
            continue
        sha = sha256_file(m)
        for t in json.loads(m.read_text()).get('tests') or []:
            s = t.get('supersededAt')
            if s is not None and s <= k:
                if t['name'] in out:
                    raise SystemExit('superseded test name %r appears twice up to step %d' % (t['name'], k))
                out[t['name']] = {'file': t.get('file'), 'step': j, 'supersededAt': s, 'metaSha256': sha,
                                  'reason': 'superseded at step %d (META.json supersededAt <= step %d)' % (s, k)}
    return out


def tools_files(tools_dir):
    """v3-35 (review item 148): {file name: sha256} of every regular file directly in the hidden-test tools folder
    (__pycache__ and other folders left out), sorted."""
    d = Path(tools_dir)
    if not d.is_dir():
        raise SystemExit('hidden-test tools folder not found: %s' % d)
    files = sorted(p for p in d.iterdir() if p.is_file() and not p.is_symlink())
    if len(files) > MAX_TOOL_FILES:
        raise SystemExit('%s: more than %d files' % (d, MAX_TOOL_FILES))
    return {p.name: sha256_file(p) for p in files}


def compare_tools(actual, expected):
    """v3-35 (review item 148): one by one. {given, match, missing, extra, different: [{file, expected, actual}]}.
    expected None = not given (match None)."""
    if expected is None:
        return {'given': False, 'match': None, 'missing': [], 'extra': [], 'different': []}
    if not isinstance(expected, dict) or not all(isinstance(v, str) for v in expected.values()):
        raise SystemExit('expected tools sha256 must be a {file name: sha256} object')
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    diff = [{'file': f, 'expected': expected[f], 'actual': actual[f]} for f in sorted(set(expected) & set(actual))
            if expected[f].lower() != actual[f]]
    return {'given': True, 'match': not (missing or extra or diff), 'missing': missing, 'extra': extra, 'different': diff}


def require_tools_match(actual, expected, where):
    """v3-35: stop (SystemExit) unless the tools folder equals the expected list; returns the comparison."""
    c = compare_tools(actual, expected)
    if c['given'] and not c['match']:
        raise SystemExit('%s refused: hidden-test tools differ from the expected sha256 list: missing %s, extra %s, '
                         'different %s' % (where, c['missing'], c['extra'], [x['file'] for x in c['different']]))
    return c


def load_tools_expected(value):
    """--tools-expected: a JSON file with {file: sha256} or {"files": {file: sha256}} (agent 14's list)."""
    if value is None:
        return None
    v = json.loads(Path(value).read_text())
    return v['files'] if isinstance(v, dict) and isinstance(v.get('files'), dict) else v


def retry_signature_check(server_ts, protocol):
    """v3-35: the harness the floor mounts must print the protocol's retry note and compute its signature sha256 from
    the signature (server.ts STARTUP_RETRY_NOTE and STARTUP_INDEX_RACE_SIGNATURE). Returns the record; a missing
    note or signature stops setup (the retry would otherwise not be the reviewed one)."""
    cfg = protocol['functionalFloor']['hiddenTests'].get('startupRetry') or {}
    text = Path(server_ts).read_text()
    m = re.search(r'^export const STARTUP_RETRY_NOTE = "([^"\n]+)";$', text, re.M)
    s = re.search(r'^export const STARTUP_INDEX_RACE_SIGNATURE =\s*/(.+)/[a-z]*;$', text, re.M)
    note_ok = bool(m) and m.group(1) == cfg.get('note')
    sig_ok = bool(s) and hashlib.sha256(s.group(1).encode()).hexdigest() == cfg.get('signatureSha256')
    if not (note_ok and sig_ok):
        raise SystemExit('%s: startup retry note %s, signature sha256 %s (protocol functionalFloor.hiddenTests.'
                         'startupRetry)' % (server_ts, 'ok' if note_ok else 'differs', 'ok' if sig_ok else 'differs'))
    return {'note': True, 'signatureSha256': cfg.get('signatureSha256')}


def jitter_trigger(step_report):
    """v3-36 (review item 147): ids of the block-table candidates (over the limit) with covered false (hits 0) in an
    analyze.mjs step report. covered null (id not in the coverage file) does not trigger."""
    bt = (step_report or {}).get('blockTable') or {}
    return sorted(c['id'] for c in bt.get('candidates') or [] if c.get('covered') is False)


def coverage_union(a, b):
    """v3-36 (review item 147): union of two coverage-step/1 files of the same snapshot, as hidden-tests/tools/
    cov_union.py (mirrored, not imported): same function list required; hits = max (None only when both None),
    hitsRuns, timingDependent = one run hits > 0 and the other not; branches = the run with more covered arms.
    tests / run of the first file, the second's in rerun. v4-41: snapshots compared without coverageRun (round1 / rerun)."""
    fa, fb = a['functions'], b['functions']
    key = lambda f: (f['id'], f['file'], f['startLine'])  # noqa: E731
    if len(fa) > MAX_COVERAGE_FUNCTIONS or [key(f) for f in fa] != [key(f) for f in fb]:
        raise ValueError('coverage union: the two runs list different functions')
    if {k: v for k, v in a['snapshot'].items() if k != 'coverageRun'} != {k: v for k, v in b['snapshot'].items() if k != 'coverageRun'}:
        raise ValueError('coverage union: different snapshots')
    funcs = []
    for x, y in zip(fa, fb):
        hx, hy = x.get('hits'), y.get('hits')
        f = {k: v for k, v in x.items() if k not in ('hits', 'branches')}
        f['hits'] = None if hx is None and hy is None else max(hx or 0, hy or 0)
        f['hitsRuns'] = [hx, hy]
        f['timingDependent'] = bool(hx) != bool(hy)
        if f['timingDependent']:  # v3-39: as cov_union.py, the 0 came from a run that lost a server's coverage file
            f['zeroInIncompleteRun'] = not (((a, b)[0 if not hx else 1].get('run') or {}).get('coverageFilesComplete', True))
        bx, by = x.get('branches'), y.get('branches')
        f['branches'] = by if (by or {}).get('covered', 0) > (bx or {}).get('covered', 0) else bx
        f['branchesRuns'] = [bx, by]
        funcs.append(f)
    n = len(funcs)
    cov = sum(1 for f in funcs if f['hits'])
    td = [f['id'] for f in funcs if f['timingDependent']]
    return {**a, 'functions': funcs,
            'summary': {**(a.get('summary') or {}), 'functions': n, 'covered': cov,
                        'uncoveredShare': round(1 - cov / n, 4) if n else None, 'timingDependent': len(td),
                        'runs': [a.get('summary'), b.get('summary')]},
            'union': {'rule': 'review item 147: hits = max of two runs; timingDependent = covered in one run only',
                      'runs': 2, 'timingDependent': td},
            'rerun': {'tests': b.get('tests'), 'run': b.get('run')}}


CHAIN7_REGISTRY_IN, CHAIN7_REGISTRY_OUT = 'CHAIN7_BLOCK_REGISTRY_IN', 'CHAIN7_BLOCK_REGISTRY_OUT'  # analyze.mjs env
BLOCK_REGISTRY_FILE = 'BLOCK_REGISTRY.json'  # <chain-run>/step-<k>/, the step's registry (final round)
ROUND_REGISTRY_FILE = 'block-registry.json'  # <chain-run>/step-<k>/round-<r>/checker/, written by analyze.mjs


def read_registry(f, steps):
    """v3-38: a block-registry/1 file that must describe exactly `steps` steps (1..steps, unbroken)."""
    try:
        reg = json.loads(Path(f).read_text())
    except (OSError, ValueError) as e:
        raise BlockRegistryError('block registry %s unreadable: %s' % (f, e))
    got = [s.get('step') for s in reg.get('steps') or []] if isinstance(reg, dict) else None
    if not isinstance(reg, dict) or reg.get('schema') != 'block-registry/1' or got != list(range(1, steps + 1)):
        raise BlockRegistryError('block registry %s is not block-registry/1 with steps 1..%d (steps %s)' % (f, steps, got))
    return reg


def previous_registry(crd, k):
    """v3-38 (5.2b): CHAIN7_BLOCK_REGISTRY_IN of step k = <chain-run>/step-<k-1>/BLOCK_REGISTRY.json; None at step 1.
    Missing or broken at k >= 2 -> CheckerInfraError (the step stops; it never starts an empty registry)."""
    if k <= 1:
        return None
    f = Path(crd) / ('step-%d' % (k - 1)) / BLOCK_REGISTRY_FILE
    if not f.is_file():
        raise BlockRegistryError('block registry of step %d missing (%s); step %d does not start an empty one' % (k - 1, f, k))
    read_registry(f, k - 1)
    return f


def round_registry_record(reg_in, reg_in_sha, reg_out, k, root):
    """v3-38: ROUND.json blockRegistry; the IN file must be unchanged by the round and OUT must hold steps 1..k."""
    if reg_in is not None and sha256_file(reg_in) != reg_in_sha:
        raise BlockRegistryError('previous step registry %s changed during the round' % reg_in)
    if not Path(reg_out).is_file():
        raise BlockRegistryError('analyze.mjs wrote no block registry (%s)' % reg_out)
    reg = read_registry(reg_out, k)
    rel = lambda f: str(Path(f).relative_to(root)) if Path(f).is_relative_to(root) else str(f)  # noqa: E731
    return {'in': rel(reg_in) if reg_in else None, 'inSha256': reg_in_sha, 'out': rel(reg_out),
            'outSha256': sha256_file(reg_out), 'steps': len(reg['steps']), 'functions': len(reg.get('functions') or {})}


def publish_step_registry(sd, final_rd, k, root):
    """v3-38: copy the final round's registry to <step>/BLOCK_REGISTRY.json with exclusive create (an existing file is
    never overwritten: CheckerInfraError). None when the final round has none (checker-off)."""
    src = Path(final_rd) / 'checker' / ROUND_REGISTRY_FILE
    if not src.is_file():
        return None
    read_registry(src, k)
    dst = Path(sd) / BLOCK_REGISTRY_FILE
    data = src.read_bytes()
    try:
        with open(dst, 'xb') as f:
            f.write(data)
    except FileExistsError:
        raise BlockRegistryError('%s exists; a step registry is never overwritten' % dst)
    return {'file': str(dst.relative_to(root)) if dst.is_relative_to(root) else str(dst), 'sha256': sha256_file(dst),
            'fromRound': str(src.relative_to(root)) if src.is_relative_to(root) else str(src), 'steps': k}


MAX_START_LINES = 5000
COVERAGE_FILES_LOCK = threading.Lock()


def server_start_records(work, protocol):
    """v3-39 (review item 153): JSON lines of tools/server.ts SERVER_START_LOG in the floor's /work (capped)."""
    cfg = protocol['functionalFloor']['hiddenTests'].get('startupTimeout') or {}
    f = Path(work) / cfg.get('logFile', 'hidden-server-starts.jsonl')
    out = []
    if f.is_file():
        for ln in f.read_text(errors='replace').splitlines()[:MAX_START_LINES]:
            try:
                x = json.loads(ln)
                out.append(x if isinstance(x, dict) else {'unparsed': ln[:300]})
            except ValueError:
                out.append({'unparsed': ln[:300]})
    return out


def startup_timeouts(recs, protocol, jest_json=None):
    """v3-39 (review item 153, tools/server.ts STARTUP_TIMEOUT_RULE): as run_hidden.py server_events / infra_tests.
    {startupTimeoutRetries (serverNotReady with retry true), serverNotReady, subjectStartFailures (counts),
    testsNotRunInfrastructure (test names whose failure message carries INFRA_MARKER), infrastructure: True}."""
    c = protocol['functionalFloor']['hiddenTests'].get('startupTimeout') or {}
    nr = [r for r in recs if r.get('event') == c.get('notReadyEvent', 'serverNotReady')]
    sf = [r for r in recs if r.get('event') == c.get('subjectFailureEvent', 'subjectStartFailure')]
    names = []
    if jest_json and Path(jest_json).is_file():
        try:
            j = json.loads(Path(jest_json).read_text())
            names = [a['fullName'] for s in j.get('testResults') or [] for a in (s.get('assertionResults') or [])
                     if a.get('status') == 'failed' and any(c.get('infraMarker', '\x00') in m for m in (a.get('failureMessages') or []))]
        except ValueError:
            names = []
    return {'startupTimeoutRetries': sum(1 for r in nr if r.get(c.get('retryField', 'retry'))), 'serverNotReady': len(nr),
            'subjectStartFailures': len(sf), 'testsNotRunInfrastructure': names, 'infrastructure': True, 'subjectEvent': False}


def server_starts_summary(recs, protocol):
    """v3-39: start attempts with their serverEnd merged (as run_hidden.py): count, ready, readyMax, readyP95, endedHow."""
    c = protocol['functionalFloor']['hiddenTests'].get('startupTimeout') or {}
    other = {c.get('endEvent', 'serverEnd'), c.get('notReadyEvent', 'serverNotReady'), c.get('subjectFailureEvent', 'subjectStartFailure')}
    ends = {r.get('startId'): r for r in recs if r.get('event') == c.get('endEvent', 'serverEnd')}
    starts = [r for r in recs if r.get('event') not in other]
    ready = sorted(e['readySeconds'] for e in ends.values() if isinstance(e.get('readySeconds'), (int, float)))
    how = {}
    for s in starts:
        h = (ends.get(s.get('startId')) or {}).get('how') or 'no end record'
        how[h] = how.get(h, 0) + 1
    p95 = ready[min(len(ready) - 1, int(round(0.95 * (len(ready) - 1))))] if ready else None
    return {'starts': len(starts), 'ready': len(ready), 'readyMax': ready[-1] if ready else None, 'readyP95': p95,
            'readySeconds': ready[:2000], 'endedHow': how}


def apply_infra_not_run(hidden, names):
    """v3-39: tests_not_run_infrastructure (INFRA_MARKER) leave cases / passed / failed / total / failing
    (hidden.notRunInfrastructure keeps them); they never reach the repair prompt."""
    if not names or not isinstance(hidden, dict):
        return hidden
    ns = set(names)
    keep = [c for c in hidden.get('cases') or [] if c.get('fullName') not in ns]
    gone = [c for c in hidden.get('cases') or [] if c.get('fullName') in ns]
    return {**hidden, 'cases': keep, 'notRunInfrastructure': {'tests': sorted(ns), 'cases': gone},
            'beforeInfraNotRun': {x: hidden.get(x) for x in ('passed', 'failed', 'total', 'failing')},
            'passed': sum(c['status'] == 'passed' for c in keep), 'failed': sum(c['status'] in BAD_CASE for c in keep),
            'total': len(keep), 'failing': [n for n in (hidden.get('failing') or []) if n not in ns]}


def timing_sensitive_cfg(protocol, chain):
    """v3-42 (review items 154, 155): functionalFloor.hiddenTests.timingSensitive {files: ['step-NN/<file>.test.ts'],
    reruns: 1, chains: [...]}; None when off or the chain is not listed."""
    c = protocol['functionalFloor']['hiddenTests'].get('timingSensitive') or {}
    if not c.get('files') or (c.get('chains') and chain not in c['chains']):
        return None
    return c


def timing_sensitive_failing(hidden, rel_file):
    """v3-42: the counted cases of one timing-sensitive file (rel 'step-NN/<file>.test.ts') that are not passed (BAD_CASE,
    file-level startup_failed included). Excluded, record-only and infrastructure-not-run cases are already out."""
    base = Path(rel_file).name
    return [c for c in (hidden or {}).get('cases') or [] if c.get('file') == base and c.get('status') in BAD_CASE]


def apply_timing_rerun(first, rerun, rel_file, startup_line):
    """v3-42 (review items 154, 155): merge the single-file rerun of a timing-sensitive file into the first run. A case
    of that file counts as failed only when it failed in both runs (passed in either = passed). A file-level failure of
    the first run (startup_failed, no case names) is replaced by the rerun's cases of that file. Other files are never
    touched. Counts and failing are recomputed; the first run's numbers stay in beforeTimingRerun and the record in
    timingSensitive. Same in every arm."""
    if not isinstance(first, dict) or not isinstance(rerun, dict):
        return first, None
    base = Path(rel_file).name
    cases = first.get('cases') or []
    rr = {c.get('fullName'): c.get('status') for c in rerun.get('cases') or [] if c.get('file') == base and c.get('fullName') is not None}
    rr_cases = [c for c in rerun.get('cases') or [] if c.get('file') == base]
    first_bad = [c.get('fullName') for c in cases if c.get('file') == base and c.get('status') in BAD_CASE]
    out_cases, rescued, replaced = [], [], False
    for c in cases:
        if c.get('file') != base or c.get('status') not in BAD_CASE:
            out_cases.append(c)
        elif c.get('fullName') is None:  # file-level failure: the rerun's cases of the file stand in for it once
            if not replaced:
                out_cases += [dict(x, timingRerun=True) for x in rr_cases]
                rescued += [x.get('fullName') for x in rr_cases if x.get('status') == 'passed']
                replaced = True
        elif rr.get(c['fullName']) == 'passed':
            out_cases.append(dict(c, status='passed', firstStatus=c['status'], timingRerun=True))
            rescued.append(c['fullName'])
        else:
            out_cases.append(c)
    bad_now = [c for c in out_cases if c.get('status') in BAD_CASE]
    failing = [n for n in (first.get('failing') or []) if n not in rescued]
    if replaced:
        failing = [n for n in failing if n != startup_line or any(c.get('status') == 'startup_failed' for c in bad_now)]
        failing += [c['fullName'] for c in out_cases if c.get('timingRerun') and c.get('status') in BAD_CASE
                    and c.get('fullName') is not None and c['fullName'] not in failing]
    rec = {'file': rel_file, 'reruns': 1, 'firstFailing': first_bad,
           'rerunFailing': [c.get('fullName') for c in rr_cases if c.get('status') in BAD_CASE],
           'rescued': rescued,
           'stillFailing': [c.get('fullName') for c in bad_now if c.get('file') == base],
           'rerunStatus': rerun.get('ran'), 'subjectEvent': False}
    out = {**first, 'cases': out_cases, 'passed': sum(c.get('status') == 'passed' for c in out_cases),
           'failed': len(bad_now), 'total': len(out_cases), 'failing': failing,
           'beforeTimingRerun': {x: first.get(x) for x in ('passed', 'failed', 'total', 'failing')},
           'timingSensitive': rec}
    return out, rec


# -- v3-43 (review item 158): recovery after a fix found during a run (protocol.json recovery)
RECOVERY_CLASSES = ('measurement_only', 'subject_visible', 'infrastructure')
RECOVERY_MARK_STOP = '<no further round: stop rule met>'
RECOVERY_MARK_MAX = '<no further round: last round used>'


def round_outcome(fl, fbmeta, arm):
    """v3-43: the round decision from the floor and the feedback metadata, used by the round loop and by the recovery
    recompute (one code path, so a recompute decides exactly as the run did). failing = the names in the next prompt;
    tests that never started (start timeout after the retry, v3-39) make tests_ok false and are not in failing; A0, A1
    stop on the hidden tests only, A2 also needs zero feedback_v7 stop items (5.1)."""
    hidden = fl.get('hidden') or {}
    failing = list(hidden.get('failing') or [])
    tests_ok = not failing and (fl['no_hidden_tests'] or hidden.get('ran') is True or
                                not [h for h in fl['hiddenTestFiles'] if h not in fl['not_run_needs_mongo']])
    infra_not_run = bool(fl.get('testsNotRunInfrastructure'))
    if infra_not_run:
        tests_ok = False
    a2_items = (fbmeta or {}).get('stopItems')
    checker_ok = a2_items == 0
    done = tests_ok if arm in ('A0', 'A1') else (tests_ok and checker_ok)
    return {'failing': failing, 'tests_ok': tests_ok, 'infra_not_run': infra_not_run, 'a2_items': a2_items,
            'checker_ok': checker_ok, 'done': done}


def recovery_entry(kind, text, **kw):
    return {'kind': kind, 'sha256': hashlib.sha256(text.encode()).hexdigest(), 'text': text, **kw}


def recovery_next_sent(protocol, arm, r, max_rounds, outcome, feedback):
    """v3-43: what the subject received after round r: the round r+1 prompt (bytes), or a marker when no round
    followed. The prompt carries the failing-test names (all arms) and the checker naming text (A2)."""
    if outcome['done']:
        return recovery_entry('marker', RECOVERY_MARK_STOP)
    if r >= max_rounds:
        return recovery_entry('marker', RECOVERY_MARK_MAX)
    return recovery_entry('prompt', arm_prompt(protocol, arm, r + 1, outcome['failing'], feedback))


def recovery_sent_entry(protocol_then, arm, osd, r, round_nums):
    """v3-43: what was sent after round r of a stored step (osd = <chain-run>/step-<k>): the stored sha256 of the
    round r+1 prompt (ROUND.json prompt_sha256, the bytes actually sent); the text is rebuilt with the run's own
    protocol copy only to show a diff (reconstructed false when the rebuilt text does not hash to the stored sha). No
    round r+1: STEP.json endedBy gives the marker."""
    R = json.loads((osd / ('round-%d' % r) / 'ROUND.json').read_text())
    if r + 1 in round_nums:
        sha = json.loads((osd / ('round-%d' % (r + 1)) / 'ROUND.json').read_text())['prompt_sha256']
        fbp = osd / ('round-%d' % r) / 'feedback.txt'
        text = arm_prompt(protocol_then, arm, r + 1, (R.get('floor') or {}).get('failing') or [],
                          fbp.read_text() if fbp.is_file() else '')
        ok = hashlib.sha256(text.encode()).hexdigest() == sha
        return {'kind': 'prompt', 'sha256': sha, 'reconstructed': ok,
                'text': text if ok else '<sent text not rebuilt from the record; sha256 %s>\n' % sha}
    S = json.loads((osd / 'STEP.json').read_text()) if (osd / 'STEP.json').is_file() else {}
    if R.get('stopRuleMet'):
        return recovery_entry('marker', RECOVERY_MARK_STOP)
    if S.get('endedBy') == 'max_rounds':
        return recovery_entry('marker', RECOVERY_MARK_MAX)
    return recovery_entry('marker', '<no further round: step ended by %s>' % S.get('endedBy'))


def recovery_registry_entry(path, run_dirs):
    """v3-43: a step's BLOCK_REGISTRY.json (state carried into the next step's checker) with the run folder prefixes
    replaced by <RUN> (steps[].snapshot holds export paths under the run folder); missing -> marker."""
    if not Path(path).is_file():
        return recovery_entry('registry', '<no BLOCK_REGISTRY.json>')
    t = Path(path).read_text()
    for d in sorted({str(x) for x in run_dirs}, key=len, reverse=True):
        t = t.replace(d, '<RUN>')
    return recovery_entry('registry', t)


def recovery_compare(sent, recomputed):
    """v3-43 (review item 158 (ii)): byte comparison, key by key ('step-<k>/round-<r>' = what followed round r,
    'step-<k>/registry' = the carried registry). Any missing key or sha difference = differs; the unified diff of the
    texts goes to DIFF.txt."""
    import difflib
    keys = sorted(set(sent) | set(recomputed), key=lambda x: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', x)])
    differs, diff = [], []
    for key in keys:
        a, b = sent.get(key), recomputed.get(key)
        if a is not None and b is not None and a['kind'] == b['kind'] and a['sha256'] == b['sha256']:
            continue
        differs.append(key)
        diff += difflib.unified_diff(((a or {}).get('text') or '<missing>\n').splitlines(True),
                                     ((b or {}).get('text') or '<missing>\n').splitlines(True),
                                     'sent ' + key, 'recomputed ' + key)
        if diff and not diff[-1].endswith('\n'):
            diff[-1] += '\n'
    return {'identical': not differs, 'compared': len(keys), 'differs': differs, 'diff': ''.join(diff)}


def recovery_listed(protocol):
    """v3-45 (review item 163 Q3): the frozen jitter list. ids = every function id of TIMING_DEPENDENT_157.json (all
    steps), names = their name part (after '::'), files = the timingSensitive test files. The list sha256 is checked."""
    J = protocol['recovery']['jitter']
    f = PIPE / J['listFile']
    if sha256_file(f) != J['listSha256']:
        raise SystemExit('recovery jitter list %s does not match listSha256' % f)
    d = json.loads(f.read_text())
    ids = sorted({x['id'] for st in d['steps'].values() for x in st['ids']})
    return {'ids': ids, 'names': sorted({i.split('::', 1)[1] for i in ids if '::' in i}),
            'files': list((protocol['functionalFloor']['hiddenTests'].get('timingSensitive') or {}).get('files') or [])}


def _mentions_listed(line, listed):
    return any(i in line for i in listed['ids']) or any(n in line for n in listed['names'])


def _json_leaf_diffs(a, b, owner=None, path=''):
    """(path, owner) of every differing leaf; owner = the id of the nearest enclosing object (an 'id' field, or a
    dict key that is a function id 'file::name')."""
    if isinstance(a, dict) and isinstance(b, dict):
        own = a.get('id') if isinstance(a.get('id'), str) else (b.get('id') if isinstance(b.get('id'), str) else owner)
        out = []
        for k in sorted(set(a) | set(b), key=str):
            o = k if isinstance(k, str) and '::' in k else own
            if k not in a or k not in b:
                out.append((path + '/' + str(k), o))
            else:
                out += _json_leaf_diffs(a[k], b[k], o, path + '/' + str(k))
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [(path, owner)] if not all(isinstance(x, dict) for x in a + b) else \
                _json_leaf_diffs({x.get('id', i): x for i, x in enumerate(a)}, {x.get('id', i): x for i, x in enumerate(b)}, owner, path)
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += _json_leaf_diffs(x, y, owner, '%s[%d]' % (path, i))
        return out
    return [] if a == b else [(path, owner)]


def recovery_jitter_check(differs, sent, recomputed, rows, timing_names, listed):
    """v3-45 (review item 163 Q3): is every difference explained by the frozen jitter list? Judged entry by entry, item
    by item. Round entries (what followed round r): the failing sets may differ only in test names of the
    timing-sensitive file(s), and the A2 feedback lines only in lines naming a listed function; equal inputs with
    different bytes = a real change (unlisted). Registry entries: every differing JSON leaf must sit under a listed
    function id. A missing entry is unlisted. onlyListed true -> one more recompute; else the chain-run is void."""
    by = {r['key']: r for r in rows}
    items = []
    for key in differs:
        a, b = sent.get(key), recomputed.get(key)
        unl, lis = [], []
        if a is None or b is None:
            unl.append('entry missing on one side')
        elif key.endswith('/registry'):
            try:
                ja, jb = json.loads(a['text']), json.loads(b['text'])
            except ValueError:
                ja = jb = None
                unl.append('registry not JSON')
            if ja is not None:
                for path, own in _json_leaf_diffs(ja, jb):
                    (lis if own in listed['ids'] else unl).append({'path': path, 'function': own})
        else:
            r = by.get(key) or {}
            ft, fn = set(r.get('failingThen') or []), set(r.get('failingNow') or [])
            for n in sorted(ft ^ fn):
                (lis if n in timing_names else unl).append({'failingTest': n})
            lt = [x for x in (r.get('feedbackThen') or '').splitlines()]
            ln = [x for x in (r.get('feedbackNow') or '').splitlines()]
            for x in sorted(set(lt) ^ set(ln)):
                (lis if _mentions_listed(x, listed) else unl).append({'feedbackLine': x})
            if [x for x in lt if not _mentions_listed(x, listed)] != [x for x in ln if not _mentions_listed(x, listed)] \
                    and not any('feedbackLine' in u for u in unl):
                unl.append('feedback line order or repetition changed outside listed lines')
            if ft == fn and lt == ln:
                unl.append('same failing tests and feedback, different bytes (template or rule change)')
        items.append({'key': key, 'onlyListed': not unl and bool(lis), 'listed': lis[:200], 'unlisted': unl[:200]})
    return {'onlyListed': bool(items) and all(x['onlyListed'] for x in items), 'items': items}


def segmented_long_session(step_finals, segment_starts):
    """v3-45 (review item 163 Q2): a long-session chain-run resumed after a fix runs in segments (one thread each);
    descriptive only, the chain-run is kept. segments = step ranges from segment_starts; compactions per segment
    summed from STEP.json compaction (codex driver; None when no step of the segment has the record)."""
    ks = sorted(step_finals)
    starts = sorted(set(segment_starts))
    segs = []
    for i, s0 in enumerate(starts):
        s1 = starts[i + 1] - 1 if i + 1 < len(starts) else (ks[-1] if ks else s0)
        steps = [k for k in ks if s0 <= k <= s1]
        recs = [(step_finals[k] or {}).get('compaction') for k in steps]
        have = [c for c in recs if c]
        segs.append({'segment': i + 1, 'steps': steps, 'firstStep': s0,
                     'compactions': sum(c.get('count') or 0 for c in have) if have else None,
                     'stepsWithCompaction': [k for k, c in zip(steps, recs) if c and c.get('occurred')]})
    return {'segmentedLongSession': True, 'segmentStarts': starts, 'segments': segs, 'descriptiveOnly': True,
            'kept': True, 'note': 'review item 163 Q2: a resume starts a new thread; the chain-run is kept, marked by segment'}


def recovery_verdict(cls, cmp=None):
    """v3-43 (review item 158): (i) measurement_only -> rescore offline, keep snapshots, no subject rerun;
    (ii) subject_visible -> identical recompute: keep earlier steps, rerun from the failing step; any difference: the
    chain-run is void and rerun from step 1; (iii) infrastructure -> continue from the failing step, infrastructure
    event. Any rerun starts that step at round 1 in a fresh session (no session continuation)."""
    if cls not in RECOVERY_CLASSES:
        raise ValueError('recovery class %r is not one of %s' % (cls, RECOVERY_CLASSES))
    if cls == 'measurement_only':
        return {'verdict': 'rescore_offline', 'rerunSubject': False, 'keepSnapshots': True}
    if cls == 'infrastructure':
        return {'verdict': 'continue_from_failing_step', 'rerunSubject': True, 'infrastructureEvent': True,
                'freshSession': True, 'restartRound': 1}
    if cmp is None:
        raise ValueError('subject_visible needs the byte comparison')
    if cmp['identical']:
        return {'verdict': 'resume_from_failing_step', 'rerunSubject': True, 'freshSession': True, 'restartRound': 1,
                'compared': cmp['compared']}
    return {'verdict': 'chain_void_rerun', 'rerunSubject': True, 'freshSession': True, 'restartRound': 1,
            'restartStep': 1, 'compared': cmp['compared'], 'differs': cmp['differs']}


def recovery_pause(events, chain_run, now_iso):
    """v3-43: the pause of a fix = from the chain-run's last recorded event of the interrupted run to the resume; not
    subject time (subject time is the calls' seconds in ROUND.json; the resumed step's clock starts at the resume)."""
    mine = [e for e in events if e.get('chainRun') == chain_run and e.get('recordedAt')]
    last = (mine or [e for e in events if e.get('recordedAt')] or [{}])[-1].get('recordedAt')
    secs = None
    if last:
        secs = round((datetime.datetime.fromisoformat(now_iso) - datetime.datetime.fromisoformat(last)).total_seconds(), 1)
    return {'pauseStartedAt': last, 'resumedAt': now_iso, 'pauseSeconds': secs, 'subjectTime': False,
            'note': 'pause during a fix is not subject time (protocol.json recovery)'}


def coverage_file_counts(recs, diagnostics, protocol):
    """v3-39 (as run_coverage.py): expected = server starts, received = cov_map.mjs diagnostics.processes. Fewer
    received = a server wrote no coverage file: its hits 0 are not reliable (marked incomplete, never silent)."""
    exp = server_starts_summary(recs, protocol)['starts']
    got = (diagnostics or {}).get('processes')
    return {'expected': exp, 'received': got, 'missing': None if got is None else exp - got,
            'complete': got is not None and got == exp}


def add_coverage_counts(out_root, cr, k, r, counts):
    """v3-39: run-level COVERAGE_FILES.json (totals + per round), single writer under a lock."""
    f = Path(out_root) / 'COVERAGE_FILES.json'
    with COVERAGE_FILES_LOCK:
        d = json.loads(f.read_text()) if f.is_file() else {'expected': 0, 'received': 0, 'rounds': []}
        d['rounds'].append({'chainRun': cr['id'], 'step': k, 'round': r, **{x: counts.get(x) for x in ('expected', 'received', 'missing')}})
        d['expected'] += counts.get('expected') or 0
        d['received'] += counts.get('received') or 0
        d['missing'] = d['expected'] - d['received']
        write_json(f, d)
    return d


def round1_coverage_file(rd, r):
    """v3-36: the step's round-1 coverage file the block table reads in round r (rd = round-<r> folder): the union
    when the jitter rule made one, else the round-1 floor's coverage-step.json, else None. Round 1 reads its own
    (the union does not exist yet when this is called first)."""
    r1 = rd.parent / 'round-1' / 'floor'
    for n in ('coverage-union.json', 'coverage-step.json'):
        if (r1 / n).is_file():
            return r1 / n
    return None


def jest_command_with_coverage(files):
    """v3-36: the hidden jest command of a coverage floor (floor_entry.jest_cmd with coverage), for the record."""
    return ('node node_modules/jest/bin/jest.js --config jest.config.ts --runInBand --forceExit --coverage '
            "--coverageProvider=v8 --coverageReporters=json --coverageDirectory=/work/jestcov --collectCoverageFrom='src/**/*.ts' "
            '--json --outputFile=/work/jest-hidden.json --runTestsByPath ' + ' '.join(files))


def coverage_step_doc(m, k, snapshot, tests, tool, run):
    """v3-36: coverage-step/1 (COVERAGE_FORMAT v3 section 3) from a cov_map.mjs coverage-map.json."""
    return {'schema': 'coverage-step/1', 'step': k, 'snapshot': snapshot, 'tests': tests,
            'tool': {**tool, 'node': (m.get('tool') or {}).get('node'),
                     'typescript': (m.get('tool') or {}).get('typescript'),
                     'traceMapping': (m.get('tool') or {}).get('traceMapping')},
            'functions': m['functions'], 'unmatched': m.get('unmatched') or [], 'summary': dict(m.get('summary') or {}),
            'run': {**run, 'diagnostics': m.get('diagnostics')}}


# ---------------------------------------------------------------- v10: shared heavy gate

HEAVY_LOCK_REMOTE_FS = ('smbfs', 'nfs', 'afpfs', 'webdav', 'cifs', 'fuse', 'osxfuse', 'macfuse')


def heavy_lock_check(path):
    """v10 (review items 497, 498): a heavy lock path must be absolute, its parent folder must exist, the volume of
    the parent must be a local file system (mount(8) shows 'local' and no network type), and it must not lie inside a
    run tree (next-round/pipeline-*). Returns the path as given; SystemExit otherwise."""
    if not isinstance(path, str) or not path.startswith('/'):
        raise SystemExit('heavy lock path must be an absolute path: %r' % (path,))
    parent = Path(path).parent
    if not parent.is_dir():
        raise SystemExit('heavy lock folder missing: %s' % parent)
    real = os.path.realpath(str(parent))
    for t in NEXT_ROUND.glob('pipeline-*'):
        tr = os.path.realpath(str(t))
        if real == tr or real.startswith(tr + '/'):
            raise SystemExit('heavy lock path is inside a run tree: %s' % path)
    try:
        out = subprocess.run(['/sbin/mount'], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError) as e:
        raise SystemExit('heavy lock: cannot read mount(8): %s' % e)
    best = None
    for line in out.splitlines():
        if ' on ' not in line or ' (' not in line:
            continue
        mp = line.split(' on ', 1)[1].rsplit(' (', 1)[0]
        flags = [x.strip() for x in line.rsplit(' (', 1)[1].rstrip(')').split(',')]
        if real == mp or real.startswith(mp.rstrip('/') + '/') or mp == '/':
            if best is None or len(mp) > len(best[0]):
                best = (mp, flags)
    if best is None:
        raise SystemExit('heavy lock: no mount point found for %s' % real)
    if best[1][0] in HEAVY_LOCK_REMOTE_FS or 'local' not in best[1]:
        raise SystemExit('heavy lock folder %s is on %s %s, not a local volume' % (real, best[0], best[1]))
    return path


class HeavyGate:
    """v10: the heavy gate. lock_path None: acquire / release are the BoundedSemaphore's and nothing else happens
    (v8 behaviour). With lock_path: after the semaphore, an exclusive flock on the slot's lock file (one new fd per
    acquire, not inherited by children; the kernel drops the lock when the process dies). acquire returns the seconds
    waited for the file lock (None without lock_path). where / ctx only feed the lock events (on_event), never used
    without lock_path."""

    def __init__(self, slots, lock_path=None, on_event=None):
        self.sem = threading.BoundedSemaphore(slots)
        self.lock_path = lock_path
        self.on_event = on_event
        self.local = threading.local()

    def acquire(self, where=None, **ctx):
        if self.lock_path is None:
            self.sem.acquire()
            return None
        if getattr(self.local, 'fd', None) is not None:
            raise RuntimeError('heavy gate: this thread already holds the slot lock (%s)' % where)
        self.sem.acquire()
        t = time.monotonic()
        while True:
            try:
                fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o644)
            except BaseException:
                self.sem.release()
                raise
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                a, b = os.fstat(fd), os.stat(self.lock_path)
            except BaseException:
                os.close(fd)
                self.sem.release()
                raise
            if (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino):
                break
            os.close(fd)  # the file was replaced under us: open the new one and lock again
        waited = round(time.monotonic() - t, 1)
        self.local.fd, self.local.where, self.local.ctx, self.local.t = fd, where, ctx, time.monotonic()
        if self.on_event:
            self.on_event('slot_lock_acquired', where=where, **ctx, waitedSeconds=waited, pid=os.getpid())
        return waited

    def release(self):
        if self.lock_path is None:
            self.sem.release()
            return
        fd, where, ctx, t = self.local.fd, self.local.where, self.local.ctx, self.local.t
        self.local.fd = None
        try:
            if self.on_event:  # written while still holding: event intervals sit inside the real hold
                self.on_event('slot_lock_released', where=where, **ctx, heldSeconds=round(time.monotonic() - t, 1),
                              pid=os.getpid())
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)
                self.sem.release()


# ---------------------------------------------------------------- the run

class Run:
    def __init__(self, out, protocol, chain_runs, backend_factory, label, mode, opts, resume=False):
        self.out = Path(out).resolve()
        self.resume = resume
        if self.out.exists() and not resume:
            raise SystemExit('run directory exists, refusing to overwrite: %s' % self.out)
        if resume and not (self.out / 'RUN.json').exists():
            raise SystemExit('continue: no RUN.json in %s' % self.out)
        self.protocol = protocol
        self.chain_runs = chain_runs
        self.label, self.mode, self.opts = label, mode, opts
        self.lock = threading.Lock()
        self.t0 = time.monotonic()
        self.state = {}
        if resume:
            # one timeline over both processes: continue the monotonic clock of events.jsonl
            ev = [json.loads(x) for x in (self.out / 'events.jsonl').read_text().splitlines() if x.strip()]
            last = ev[-1]
            gap = (datetime.datetime.now(datetime.timezone.utc)
                   - datetime.datetime.fromisoformat(last['recordedAt'])).total_seconds()
            self.t0 = time.monotonic() - (float(last['monotonic']) + max(0.0, gap))
            self.prior_events = ev
        else:
            self.out.mkdir(parents=True)
            (self.out / 'control').mkdir()
        # every container of this run carries this label (run monitor counts them)
        self.labels = {'c7run': self.out.name + '-' + uuid.uuid4().hex[:6]}
        self.label_args = ['--label', 'c7run=' + self.labels['c7run']]
        self.scratch = self.out / '_scratch'
        self.scratch.mkdir(exist_ok=resume)
        self.backend = backend_factory(self)
        self.rules = None
        # Heavy work (checker x2 + feedback + test container, with its mongo) goes through one
        # global gate: at most concurrency.heavySlots at a time over all chain-runs.
        self.heavy_slots = protocol['concurrency'].get('heavySlots', 1)
        # v10: with opts heavyLock (authorization or --heavy-lock) the gate is shared by every process given the
        # same lock file (one per slot); without it the gate is the v8 semaphore
        self.heavy_lock = (opts.get('heavyLock') or {}).get('path')
        if self.heavy_lock is not None:
            if self.heavy_slots != 1:
                raise SystemExit('heavy lock needs concurrency.heavySlots == 1 (got %s)' % self.heavy_slots)
            heavy_lock_check(self.heavy_lock)
        self.heavy = HeavyGate(self.heavy_slots, self.heavy_lock,
                               on_event=self.event if self.heavy_lock is not None else None)
        # Quota pause: epoch until which no chain-run starts a subject call.
        self.quota_lock = threading.Lock()
        self.quota_until = 0.0
        self.usage_signal = None
        self.live_mongos = {}

    def heavy_acquire(self, where, **ctx):
        """v10: without a heavy lock exactly the v8 call self.heavy.acquire() (so a test that swaps self.heavy for a
        plain semaphore still works); with one, HeavyGate.acquire(where, **ctx) -> seconds waited for the file lock."""
        if self.heavy_lock is None:
            self.heavy.acquire()
            return None
        return self.heavy.acquire(where, **ctx)

    # -- records
    def event(self, kind, **kw):
        row = {'event': kind, 'recordedAt': utcnow(), 'monotonic': round(time.monotonic() - self.t0, 3), **kw}
        with self.lock:
            with (self.out / 'events.jsonl').open('a') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')

    def stopped(self):
        return (self.out / 'control' / 'STOP').exists()

    # -- v3-04/v3-05 (v2 c04/c05): long-session mode (one Codex thread per chain-run across steps)
    def long_session_run(self):
        return any(c.get('longSession') for c in self.chain_runs)

    def _registry_file(self):
        return self.out / 'control' / 'SESSION_REGISTRY.json'

    def register_session(self, cr, k, r, session):
        """Only in a run with at least one long-session chain-run. Every chain-run's thread ids are recorded
        (so a collision with another chain-run is visible); a long-session chain-run gets one registered thread,
        the first one bound. Kept in memory and written to control/SESSION_REGISTRY.json (record)."""
        if not session or not self.long_session_run():
            return
        with self.lock:
            reg = getattr(self, 'session_registry', None)
            if reg is None:
                reg = self.session_registry = {}
            others = [cid for cid, e in reg.items() if cid != cr['id'] and session in e['threadIds']]
            e = reg.setdefault(cr['id'], {'longSession': bool(cr.get('longSession')), 'threadId': None,
                                          'registeredStep': None, 'registeredRound': None, 'threadIds': []})
            new_id = session not in e['threadIds']
            if new_id:
                e['threadIds'].append(session)
            if cr.get('longSession') and e['threadId'] is None:
                e.update(threadId=session, registeredStep=k, registeredRound=r, registeredAt=utcnow())
            write_json(self._registry_file(), reg)
        if others:
            self.event('session_collision', chainRun=cr['id'], step=k, round=r, otherChainRuns=others)
        if cr.get('longSession') and new_id and e['threadId'] != session:
            self.event('long_session_thread_changed', chainRun=cr['id'], step=k, round=r,
                       registered=e['threadId'], seen=session)

    def registered_thread(self, cr):
        return ((getattr(self, 'session_registry', None) or {}).get(cr['id']) or {}).get('threadId')

    def long_gate(self, cr, k, r, session):
        """Gate scope for a resume call of a long-session chain-run. Refuses (RuntimeError: the call is not made
        and is recorded as an exception = infrastructure) unless the id is the one registered for this chain-run
        and no other chain-run has it."""
        if not session:
            return None
        with self.lock:
            reg = getattr(self, 'session_registry', None) or {}
            e = reg.get(cr['id']) or {}
            others = [cid for cid, x in reg.items() if cid != cr['id'] and session in x['threadIds']]
        if e.get('threadId') != session or others:
            self.event('long_session_gate_refused', chainRun=cr['id'], step=k, round=r, session=session,
                       registered=e.get('threadId'), otherChainRuns=others)
            raise RuntimeError('long-session gate refused: thread %s is not the one registered for %s%s'
                               % (session, cr['id'], ' (registered to %s)' % others if others else ''))
        return {'scope': 'chain_long_session', 'chainRun': cr['id'], 'step': k, 'round': r,
                'registeredStep': e.get('registeredStep'), 'registeredRound': e.get('registeredRound')}

    # -- formal (F13): holds and checkpoints
    def held(self):
        return (self.out / 'control' / 'HOLD.json').exists()

    def hold(self, reason, **detail):
        """Pause new work: no new chain-run starts while control/HOLD.json exists (running chain-runs and calls are
        not killed; they finish). Queued chain-runs are recorded not_started_hold; continue starts them once the
        owner has renamed HOLD.json. Every trigger is appended to control/HOLDS.jsonl; HOLD.json keeps the first."""
        if not holds_cfg(self.protocol).get('enabled'):
            return None
        row = {'reason': reason, 'recordedAt': utcnow(), **detail}
        with self.lock:
            with (self.out / 'control' / 'HOLDS.jsonl').open('a') as fh:
                fh.write(json.dumps(row, ensure_ascii=False, default=str) + '\n')
            f = self.out / 'control' / 'HOLD.json'
            first = not f.exists()
            if first:
                write_json(f, {**row, 'note': 'hold: no new chain-run starts; running ones finish. The owner reviews, '
                                              'renames this file, then runs workflow.py continue with the same '
                                              'authorization'})
        self.event('hold', **{x: v for x, v in row.items() if x != 'recordedAt'}, first=first)
        return row

    def checkpoint_counts(self):
        """Counts only (no diffs, trajectories or test messages): per chain-run status, rounds, status nudges, status
        parse failures, infra retries, B repair rounds triggered only by measure 3, hook-timeout files, OOM, hidden
        tests passed per final step, measure-3 feedback lines, step wall seconds; launch-gate readings and pauses."""
        rows = {}
        for cr in self.chain_runs:
            c = {'status': (self.state.get(cr['id']) or {}).get('status'), 'rounds': 0, 'nudges': 0,
                 'statusParseFailures': 0, 'statusLines': {}, 'infraRetries': 0, 'repairRoundsOnlyConventions': 0,
                 'hookTimeoutRounds': 0, 'oomRounds': 0, 'conventionsFeedbackLines': 0, 'steps': {}}
            for sd in sorted((self.out / cr['id']).glob('step-*'), key=lambda x: int(x.name.split('-')[1])):
                for rd in sorted(sd.glob('round-*')):
                    if not (rd / 'ROUND.json').exists():
                        continue
                    R = json.loads((rd / 'ROUND.json').read_text())
                    c['rounds'] += 1
                    c['nudges'] += R.get('nudgeCount') or 0
                    c['statusParseFailures'] += R.get('statusParseFailures') or 0
                    c.setdefault('statusParseFailuresByStep', {})
                    c['statusParseFailuresByStep'][sd.name] = c['statusParseFailuresByStep'].get(sd.name, 0) + \
                        (R.get('statusParseFailures') or 0)
                    fs = (R.get('finalStatus') or {}).get('parsed')
                    c['statusLines'][str(fs)] = c['statusLines'].get(str(fs), 0) + 1
                    c['infraRetries'] += R.get('infraRetries') or 0
                    c['repairRoundsOnlyConventions'] += 1 if (R.get('repairTrigger') or {}).get('onlyConventions') else 0
                    c['hookTimeoutRounds'] += 1 if R.get('hookTimeoutFiles') else 0
                    c['oomRounds'] += 1 if any((R.get('oomKilled') or {}).values()) else 0
                    c['conventionsFeedbackLines'] += (R.get('fileKindConventions') or {}).get('feedbackLines') or 0
                if (sd / 'STEP.json').exists():
                    T = json.loads((sd / 'STEP.json').read_text())
                    fr = sd / ('round-%d' % T['final']['round']) / 'ROUND.json'
                    F = json.loads(fr.read_text()) if fr.exists() else {}
                    c['steps'][sd.name] = {'roundsUsed': T.get('roundsUsed'), 'endedBy': T.get('endedBy'),
                                           'testsOk': F.get('tests_ok'),
                                           'hiddenPassed': (F.get('floor') or {}).get('hidden_passed'),
                                           'hiddenTotal': (F.get('floor') or {}).get('hidden_total'),
                                           'wallSeconds': round(sum(((json.loads(x.read_text()).get('seconds') or {})
                                                                     .get('call') or 0) for x in sd.glob('round-*/ROUND.json')), 1)}
            rows[cr['id']] = c
        gate = self.out / 'control' / 'LAUNCH_GATE.jsonl'
        gr = [json.loads(x) for x in gate.read_text().splitlines() if x.strip()] if gate.exists() else []
        tot = lambda key: sum(r[key] for r in rows.values())  # noqa: E731
        return {'chainRuns': rows, 'totals': {'statusNudges': tot('nudges'), 'statusParseFailures': tot('statusParseFailures'),
                                              'bRepairRoundsOnlyConventions': tot('repairRoundsOnlyConventions'),
                                              'infraRetries': tot('infraRetries'), 'hookTimeoutRounds': tot('hookTimeoutRounds'),
                                              'oomRounds': tot('oomRounds'), 'rounds': tot('rounds')},
                'launchGate': {'readings': len(gr), 'failedReadings': sum(1 for r in gr if not r.get('passed')),
                               'swapUsedMBMax': max((r.get('swapUsedMB') or 0 for r in gr), default=None),
                               'memFreePctMin': min((r.get('memFreePct') for r in gr if r.get('memFreePct') is not None), default=None)},
                'holds': [json.loads(x) for x in (self.out / 'control' / 'HOLDS.jsonl').read_text().splitlines()]
                if (self.out / 'control' / 'HOLDS.jsonl').exists() else [],
                'memwatchNote': 'memwatch kills show up as subject exit 137/143 without timeout (hold kill_or_oom); '
                                'the host log is not read by the pipeline'}

    def write_checkpoint(self, name, **extra):
        rec = {'checkpoint': name, 'writtenAt': utcnow(), **extra, 'counts': self.checkpoint_counts()}
        write_json(self.out / 'control' / ('CHECKPOINT_%s.json' % name), rec)
        self.event('checkpoint_%s' % name.lower(), **{x: v for x, v in extra.items()},
                   totals=rec['counts']['totals'])
        return rec

    def maybe_cp2(self):
        n = self.opts.get('cp2AfterChainRuns')
        if not n or (self.out / 'control' / 'CHECKPOINT_CP2.json').exists():
            return None
        with self.lock:
            done = [c['id'] for c in self.chain_runs if (self.state.get(c['id']) or {}).get('status')
                    in ('completed', 'failed', 'interrupted')]
        if len(done) < n:
            return None
        return self.write_checkpoint('CP2', blocking=False, afterChainRuns=n, chainRunsEnded=done,
                                     note='non-blocking: the run keeps going; review is asynchronous')

    def hook_timeout_steps(self, chain_id):
        out = set()
        for f in (self.out / chain_id).glob('step-*/round-*/ROUND.json'):
            if json.loads(f.read_text()).get('hookTimeoutFiles'):
                out.add(int(f.parent.parent.name.split('-')[1]))
        return out

    def floor_oom_stop(self, cr, k, r, rec):
        """v4-3 (review item 265 point 3): called right after ROUND.json is written and round_holds ran (which sets
        hold kill_or_oom for the OOM, as v3). The floor test container OOM-killed in the first run and in its retry:
        no repair round, the chain-run stops as infrastructure (FloorOOMError; guarded() records failed_infrastructure).
        One OOM followed by a good retry: nothing here (the round counts the retry's results)."""
        fl = rec.get('floor') or {}
        if fl.get('oomTwice'):
            self.event('floor_oom_stop', chainRun=cr['id'], step=k, round=r, oomRetries=fl.get('oomRetries'),
                       infrastructure=True, subjectEvent=False)
            raise FloorOOMError('floor test container OOM-killed twice (%s step %d round %d; first attempt in %s); '
                                'hold kill_or_oom, the chain-run stops (infrastructure, not a test failure)'
                                % (cr['id'], k, r, ', '.join(a.get('dir', '?') for a in rec.get('oomAttempts') or [])))

    def round_holds(self, cr, k, r, rec, calls):
        """formal (F13): hold triggers checked after every round (record already written)."""
        H = holds_cfg(self.protocol)
        if not H.get('enabled'):
            return
        tot = sum((json.loads(f.read_text()).get('infraRetries') or 0)
                  for f in (self.out / cr['id']).glob('step-*/round-*/ROUND.json'))
        if tot > H['infraRetriesPerChainRunMax']:
            self.hold('infra_retries', chainRun=cr['id'], step=k, round=r, infraRetries=tot,
                      max=H['infraRetriesPerChainRunMax'])
        oom = {x: v for x, v in (rec.get('oomKilled') or {}).items() if v}
        killed = [c.get('exit_code') for c in calls if c.get('exit_code') in (137, 143) and not c.get('timed_out')]
        if oom or killed:
            self.hold('kill_or_oom', chainRun=cr['id'], step=k, round=r, oomKilled=oom, killedExitCodes=killed)
        if rec.get('hookTimeoutFiles'):
            ids = [c['id'] for c in self.chain_runs]
            i = ids.index(cr['id'])
            for j in (i - 1, i + 1):
                if 0 <= j < len(ids) and k in self.hook_timeout_steps(ids[j]):
                    self.hold('hook_timeout_consecutive', chainRun=cr['id'], otherChainRun=ids[j], step=k, round=r,
                              files=rec['hookTimeoutFiles'])
                    break

    # -- quota pause (subscription limit; relay writes QUOTA_PAUSE on an upstream 429)
    def register_quota_pause(self, rec, cr, k, r, where):
        until = float(rec.get('resumeAtEpoch') or (time.time() + 1800))
        with self.quota_lock:
            new = until > self.quota_until
            self.quota_until = max(self.quota_until, until)
            row = {'chainRun': cr['id'], 'step': k, 'round': r, 'callDir': str(where),
                   'detectedAt': rec.get('detectedAt'), 'resumeAt': rec.get('resumeAt'),
                   'resumeAtEpoch': until, 'source': rec.get('source'), 'headers': rec.get('headers'),
                   'local': rec.get('local'), 'extendsPause': new, 'recordedAt': utcnow()}
            with (self.out / 'control' / 'QUOTA_PAUSES.jsonl').open('a') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
            if new:
                # The relays of every chain-run read this (mounted at /global-control) and
                # answer 429 locally until the resume time.
                write_json(self.out / 'control' / 'QUOTA_PAUSE',
                           {'resumeAtEpoch': self.quota_until,
                            'resumeAt': datetime.datetime.fromtimestamp(self.quota_until, datetime.timezone.utc).isoformat(),
                            'source': rec.get('source'), 'by': 'workflow', 'from': row})
        self.event('quota_pause', chainRun=cr['id'], step=k, round=r, resumeAt=rec.get('resumeAt'),
                   source=rec.get('source'))
        return row

    def continuation_record(self, ctx, prev_out, reason, session, wall_left, note=None):
        """CONTINUATION.json next to the trace of a resumed call: a reader of the trace sees that
        the call continues an interrupted one (the subject may redo half-done tool calls; this
        is not a way around the checks)."""
        rec = {'reason': reason, 'recordedAt': utcnow(), 'resumesSession': session,
               'newSession': session is None, 'previousCallDir': str(Path(prev_out).relative_to(self.out)),
               'prompt': ctx['prompt'], 'wallSecondsLeft': round(wall_left, 2),
               'note': note or 'continuation of an interrupted call in the same round; not a new round'}
        write_json(Path(ctx['out']) / 'CONTINUATION.json', rec)
        self.event('continuation', callDir=str(Path(ctx['out']).relative_to(self.out)), reason=reason)
        return {**rec, 'callDir': str(Path(ctx['out']).relative_to(self.out))}

    def pressure_gate(self, cr, k, r):
        """Host pressure gate (review 3.5): no new subject call while free memory
        (kern.memorystatus_level) is under the floor or the 1-minute load is over the cap.
        Same treatment as a quota pause: not subject time, events recorded. Returns seconds waited."""
        HP = self.protocol['hostPressure']
        if not HP.get('enabled'):
            return 0.0, []
        t = time.monotonic()
        seen = []
        while not self.stopped():
            h = resmod.host_sample()
            bad = []
            if h.get('memFreePct') is not None and h['memFreePct'] < HP['memFreePctMin']:
                bad.append('memFreePct %s < %s' % (h['memFreePct'], HP['memFreePctMin']))
            if h.get('load1') is not None and h['load1'] > HP['load1Max']:
                bad.append('load1 %s > %s' % (h['load1'], HP['load1Max']))
            if not bad:
                break
            if not seen:
                self.event('pressure_wait', chainRun=cr['id'], step=k, round=r, reasons=bad, host=h)
            seen.append({'host': h, 'reasons': bad})
            time.sleep(HP['checkEverySeconds'])
        waited = round(time.monotonic() - t, 1) if seen else 0.0
        if seen:
            self.event('pressure_resume', chainRun=cr['id'], step=k, round=r, waitedSeconds=waited, checks=len(seen))
        return waited, seen[:20]

    # -- launch gate (formal F9, review ruling 2026-10-27): swap used <= swapUsedMBMax AND free >= memFreePctMin,
    # at launch and before every new chain-run; a failed reading pauses (not subject time) until it passes or STOP
    def host_reading(self):
        return resmod.host_sample()

    def launch_gate(self, where, cr=None):
        """Returns {'passed', 'waitedSeconds', 'readings'}; passed False only when STOP ended the wait.
        Every reading goes to events.jsonl (launch_gate_reading) and control/LAUNCH_GATE.jsonl. Never closes or
        kills anything on the host. A missing swap or free-memory reading counts as a failed reading."""
        G = launch_gate_cfg(self.protocol)
        if not G.get('enabled'):
            return {'passed': True, 'waitedSeconds': 0.0, 'readings': 0, 'disabled': True}
        t = time.monotonic()
        n, paused = 0, False
        while True:
            if self.stopped():
                self.event('launch_gate_stop', where=where, chainRun=cr and cr['id'], readings=n)
                return {'passed': False, 'waitedSeconds': round(time.monotonic() - t, 1), 'readings': n}
            if self.held():  # formal (F13)
                self.event('launch_gate_hold', where=where, chainRun=cr and cr['id'], readings=n)
                return {'passed': False, 'held': True, 'waitedSeconds': round(time.monotonic() - t, 1), 'readings': n}
            H = holds_cfg(self.protocol)
            if paused and H.get('enabled') and time.monotonic() - t > H['launchGatePauseSecondsMax']:
                self.hold('launch_gate_pause', where=where, chainRun=cr and cr['id'],
                          pausedSeconds=round(time.monotonic() - t, 1), max=H['launchGatePauseSecondsMax'])
                continue
            h = self.host_reading()
            n += 1
            with self.lock:
                par = sum(1 for v in self.state.values() if v.get('status') == 'running')
            bad = []
            if (self.opts.get('launchGateHost') or {}).get('swapUsedMBMax', 0) is None:
                pass  # v10 (review item 498): host override (MBP): swap read and recorded, not judged
            elif h.get('swapUsedMB') is None:
                bad.append('swapUsedMB unreadable')
            elif h['swapUsedMB'] > G['swapUsedMBMax']:
                bad.append('swapUsedMB %s > %s' % (h['swapUsedMB'], G['swapUsedMBMax']))
            if h.get('memFreePct') is None:
                bad.append('memFreePct unreadable')
            elif h['memFreePct'] < G['memFreePctMin']:
                bad.append('memFreePct %s < %s' % (h['memFreePct'], G['memFreePctMin']))
            row = {'where': where, 'chainRun': cr and cr['id'], 'readingAt': h.get('at'), 'swapUsedMB': h.get('swapUsedMB'),
                   'memFreePct': h.get('memFreePct'), 'load1': h.get('load1'), 'parallelism': par,
                   'passed': not bad, 'reasons': bad}
            with self.lock:
                with (self.out / 'control' / 'LAUNCH_GATE.jsonl').open('a') as fh:
                    fh.write(json.dumps({**row, 'recordedAt': utcnow()}, ensure_ascii=False) + '\n')
            self.event('launch_gate_reading', **row)
            if not bad:
                break
            if not paused:
                paused = True
                self.event('launch_gate_pause', where=where, chainRun=cr and cr['id'], reasons=bad,
                           note='paused like an infra pause: not subject time, nothing on the host is closed or killed')
            time.sleep(G['checkEverySeconds'])
        waited = round(time.monotonic() - t, 1)
        if paused:
            self.event('launch_gate_resume', where=where, chainRun=cr and cr['id'], waitedSeconds=waited, readings=n)
        return {'passed': True, 'waitedSeconds': waited if paused else 0.0, 'readings': n}

    # -- budget gate (owner 2026-10-25 night): proactive pause between rounds
    def note_usage_signal(self, latest):
        with self.quota_lock:
            if not self.usage_signal or (latest.get('at') or '') >= (self.usage_signal.get('at') or ''):
                self.usage_signal = latest

    def budget_gate(self, cr, k, r):
        """Before a new round: if the latest usage signal is over quota.budgetThreshold, pause
        (same mechanism as a 429) until the window resets. Never interrupts a running round.
        No signal -> nothing (only the 429 pause applies)."""
        Q = self.protocol['quota']
        with self.quota_lock:
            latest = self.usage_signal
        if not latest:
            return None
        sig = driver.budget_signal(latest['headers'], driver.config(self.protocol)['budget'], at=latest.get('at'))
        # (an unexpected header shape was already recorded when the call that saw it ended)
        if not sig or sig['utilization'] < Q['budgetThreshold']:
            return None
        until = sig['resetEpoch'] or (time.time() + Q.get('budgetDefaultPauseSeconds', 1800))
        if until <= time.time():
            return None
        rec = {'detectedAt': utcnow(), 'resumeAtEpoch': until,
               'resumeAt': datetime.datetime.fromtimestamp(until, datetime.timezone.utc).isoformat(),
               'source': 'budget %s utilization %.3f >= %.2f' % (sig['family'], sig['utilization'], Q['budgetThreshold']),
               'headers': latest['headers'], 'local': False, 'kind': 'budget'}
        row = self.register_quota_pause(rec, cr, k, r, 'budget-gate')
        self.event('budget_pause', chainRun=cr['id'], step=k, round=r, signal=sig, signalAt=latest.get('at'))
        return {**row, 'signal': sig}

    def quota_gate(self, cr, k, r):
        """Blocks while a quota pause is active. Returns the seconds waited."""
        t = time.monotonic()
        logged = False
        while not self.stopped():
            with self.quota_lock:
                left = self.quota_until - time.time()
                if left <= 0:
                    qp = self.out / 'control' / 'QUOTA_PAUSE'
                    if qp.exists():
                        qp.rename(self.out / 'control' / ('QUOTA_PAUSE.ended-%s' % uuid.uuid4().hex[:6]))
                    break
            if not logged:
                self.event('quota_wait', chainRun=cr['id'], step=k, round=r, seconds=round(left, 1))
                logged = True
            time.sleep(min(15.0, max(0.2, left)))
        waited = round(time.monotonic() - t, 1)
        if logged:
            self.event('quota_resume', chainRun=cr['id'], step=k, round=r, waitedSeconds=waited)
        return waited

    # -- infrastructure events that are neither a pause nor a retry (record only)
    def infra_event(self, kind, ctx, **kw):
        cr = ctx.get('cr') or {}
        row = {'event': kind, 'chainRun': cr.get('id'), 'step': ctx.get('k'), 'round': ctx.get('r'),
               'recordedAt': utcnow(), **kw}
        with self.lock:
            with (self.out / 'control' / 'INFRA_EVENTS.jsonl').open('a') as fh:
                fh.write(json.dumps(row, ensure_ascii=False, default=str) + '\n')
        self.event(kind, **{x: v for x, v in row.items() if x not in ('event', 'recordedAt')})

    # -- infra pause (codex driver: upstream 401/403 = login expired or model access lost; L30)
    def register_infra_pause(self, rec, cr, k, r, where):
        """Copy the call's INFRA_PAUSE to the run level (every relay reads it at /global-control
        and answers locally; no chain-run starts a call) and show the owner message."""
        f = self.out / 'control' / 'INFRA_PAUSE'
        if not rec or rec.get('unreadable'):
            try:
                rec = json.loads(f.read_text())  # stopped because another chain-run paused
            except (OSError, ValueError):
                rec = rec or {}
        with self.quota_lock:
            new = not f.exists()
            row = {'chainRun': cr['id'], 'step': k, 'round': r, 'callDir': str(where),
                   'detectedAt': rec.get('detectedAt'), 'status': rec.get('status'), 'kind': rec.get('kind'),
                   'authFileMtime': rec.get('authFileMtime'), 'message': rec.get('message'),
                   'newRunLevelPause': new, 'recordedAt': utcnow()}
            with (self.out / 'control' / 'INFRA_PAUSES.jsonl').open('a') as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + '\n')
            if new:
                write_json(f, {**rec, 'by': 'workflow', 'from': row})
        self.event('infra_pause', chainRun=cr['id'], step=k, round=r, status=rec.get('status'),
                   message=rec.get('message'), newRunLevelPause=new)
        if new:
            sys.stderr.write('\n[chain7] INFRA PAUSE (%s step %d round %d, upstream %s): %s\n'
                             '[chain7] run-level file: %s\n' % (cr['id'], k, r, rec.get('status'),
                                                                 rec.get('message'), f))
            sys.stderr.flush()
        return row

    def infra_gate(self, cr, k, r):
        """Blocks while the run-level control/INFRA_PAUSE exists (owner removes it after logging in
        again). Auto-resume: the credential file given on the command line has a newer mtime than
        the pause record (os.stat only, never read). Returns the seconds waited (not subject time)."""
        f = self.out / 'control' / 'INFRA_PAUSE'
        every = self.protocol['infrastructure'].get('infraPause', {}).get('checkEverySeconds', 5)
        t = time.monotonic()
        logged, reason = False, None
        while not self.stopped():
            with self.quota_lock:
                if not f.exists():
                    reason = reason or 'run-level INFRA_PAUSE removed'
                    break
                try:
                    rec = json.loads(f.read_text())
                except (OSError, ValueError):
                    rec = {}
                cred = getattr(self.backend, 'credential', None)
                mt = rec.get('authFileMtime')
                if cred and mt is not None:
                    try:
                        if os.stat(Path(cred).expanduser()).st_mtime > float(mt):
                            f.rename(self.out / 'control' / ('INFRA_PAUSE.ended-%s' % uuid.uuid4().hex[:6]))
                            reason = 'auth_file_refreshed'
                            break
                    except (OSError, ValueError):
                        pass
            if not logged:
                self.event('infra_wait', chainRun=cr['id'], step=k, round=r, message=rec.get('message'))
                logged = True
            time.sleep(every)
        waited = round(time.monotonic() - t, 1)
        if logged:
            self.event('infra_resume', chainRun=cr['id'], step=k, round=r, waitedSeconds=waited, reason=reason)
        return waited

    # -- run repository
    def rgit(self, *a, **kw):
        env = kw.pop('env', GIT_ENV_RAW)
        return sh(['git', '--git-dir', str(self.repo), *a], env=env, **kw)

    def setup(self):
        P = self.protocol
        self.repo = self.out / 'repo.git'
        # continue: rebuild patches and materials in a scratch folder and require them to be
        # byte-identical to the ones the run started with (same RUN, nothing changed underneath)
        base = self.scratch / 'resume-verify' if self.resume else self.out
        # v4-1: start overrides used by this run's chain-runs (at most one code per run)
        # v4-2: a reference code (S0) is not an override; S0 and S1 chain-runs may share a run (one host's list)
        codes = sorted({override_code_of(P, c) for c in self.chain_runs if override_code_of(P, c)})
        if len(codes) > 1:
            raise SystemExit('one start override per run; this run lists %s' % codes)
        self.override_code = codes[0] if codes else None
        self.override = None
        for c in self.chain_runs:
            validate_cell(P, c['arm'], c.get('start'), 'chain-run %s' % c['id'])  # v4-2: main-experiment cells
            if c.get('start'):
                validate_start_override(P, c['start'], c['chain'], c['arm'])
                if c['id'] != chain_run_id(c['chain'], c['arm'], c['replicate'], c['start']):
                    raise SystemExit('chain-run id %s is not chain_run_id(%s, %s, %s, %s)'
                                     % (c['id'], c['chain'], c['arm'], c['replicate'], c['start']))
        if not self.resume:
            if self.override_code:
                # repo (only the start branch, no tags, no other branch), plus the reference step commits of the
                # chain fetched from SRC_GIT under neutral non-tag refs refs/c7ref/step-<k> (support commits and
                # reset targets are their ancestors). Still a full, independent copy (no alternates).
                ent = start_overrides(P)[self.override_code]
                sh(['git', 'clone', '-q', '--bare', '--no-hardlinks', '--single-branch', '--branch', ent['branch'],
                    '--no-tags', str(start_override_repo(ent)), str(self.repo)], env=GIT_ENV_RAW, timeout=600)
                chain = ent['chain']
                tagp = P['chains'][chain]['tagPattern']
                specs = ['+refs/tags/%s:refs/c7ref/step-%d' % (tagp.format(k=k), k) for k in range(0, P['steps'] + 1)]
                sh(['git', '--git-dir', str(self.repo), 'fetch', '-q', '--no-tags', str(SRC_GIT), *specs],
                   env=GIT_ENV_RAW, timeout=600)
            else:
                # v3-11 (v2 c11): a full, independent copy of the source repo. The formal version pointed
                # objects/info/alternates at SRC_GIT; git then "freshens" (utime) the source pack files whenever
                # the run repo writes an object that already exists there (snapshot add/write-tree/commit-tree,
                # support cherry-picks), so the frozen packs' mtimes changed during runs.
                # --no-hardlinks: a hardlinked pack would share the inode and the same mtime.
                sh(['git', 'clone', '-q', '--bare', '--no-hardlinks', str(SRC_GIT), str(self.repo)],
                   env=GIT_ENV_RAW, timeout=600)
            if (self.repo / 'objects' / 'info' / 'alternates').exists():
                raise RuntimeError('run repo must not borrow objects from the source repo')
            shutil.copy(PROTOCOL_PATH, self.out / 'protocol.json')
        # references and materials
        self.refs, self.patches = {}, base / 'patches'
        self.patches.mkdir(parents=True)
        mats = base / 'materials'
        mats.mkdir()
        sidecar_on = bool(P['subject'].get('mongoSidecar'))
        env_lines = P['materials']['runEnvironmentMongoLine']
        tpl = (PIPE / 'materials' / 'RUN_ENVIRONMENT.md').read_text()
        if '{{MONGO_LINE}}' not in tpl:
            raise RuntimeError('RUN_ENVIRONMENT.md lost its {{MONGO_LINE}} placeholder')
        (mats / 'RUN_ENVIRONMENT.md').write_text(tpl.replace('{{MONGO_LINE}}', env_lines['on' if sidecar_on else 'off']))
        mongo_cfg = P['functionalFloor']['mongo']
        self.mongo_image_id = mongo_sidecar.image_check(mongo_cfg) if (mongo_cfg['enabled'] or sidecar_on) else None
        # formal (F1): the graph and checker are checked first; the B rules page is rendered by checker-v6/render.mjs
        # from graph-v6 (review ruling 24.3)
        self.checker_rec = checker_record(P)
        # 5.1 (v3-19/v3-21): arms checked, feedback_v7 switches = protocol, contract lists sha256-checked; the A1
        # rules page is checker-v7/render.mjs output (graph-v7), and must equal its stdout byte for byte
        self.arm_checks = validate_arms(P)
        self.feedback_probe = feedback_probe(P)
        selector_seed(P)
        self.contracts = {c: contract_list(P, c) for c in sorted({x['chain'] for x in self.chain_runs})}
        sh(['/opt/homebrew/bin/timeout', '100', 'node', str(checker_dir(P) / 'render.mjs'),
            str(mats / 'ARCHITECTURE.md')], env=BASE_ENV)
        page_stdout = sh(['/opt/homebrew/bin/timeout', '100', 'node', str(checker_dir(P) / 'render.mjs')],
                         env=BASE_ENV, binary=True).stdout
        if (mats / 'ARCHITECTURE.md').read_bytes() != page_stdout:
            raise RuntimeError('A1 rules page file differs from render.mjs stdout')
        for chain in sorted({c['chain'] for c in self.chain_runs}):
            miss = missing_tags(P, chain)
            if miss:  # v2 (L40): e.g. chain7/ref-v2/... not built yet
                raise SystemExit('reference tags missing in %s: %s (build the reference chain first; dry runs may '
                                 'use --source-git <scratch clone>)' % (SRC_GIT, ', '.join(miss)))
            ref = json.loads(paths.resolve(P['chains'][chain]['reference']).read_text())
            tag = P['chains'][chain]['tagPattern']
            steps = {}
            hcfg = hidden_tests_cfg(P, chain)  # v3-34: W1 layout (cumulative step-NN folders + tools/)
            if hcfg:
                self.hidden_tools_setup(P, chain, hcfg)
            if merged(P):  # formal (F7): 3-2-2 merged rounds, refs from the bigtask-02 code
                self.refs[chain] = self.merged_refs(P, chain, ref, mats)
                continue
            for k in range(0, P['steps'] + 1):
                s = {'tag': tag.format(k=k), 'commit': src_rev(tag.format(k=k))}
                if k >= 1:
                    s['start'] = src_rev(tag.format(k=k) + '^1')
                    # human reference chain: all support commits (unchanged)
                    s['supports'] = [x['sha'] for x in ref['steps'][k]['supportCommits']]
                    # subject chain (v2, L38): the explicit per-step list
                    s['subjectSupports'] = subject_supports_for(P, chain, k, s['supports']) if k >= 2 else []
                    s['tree'] = src_git('rev-parse', s['commit'] + '^{tree}').stdout.strip()
                    patch = src_git('diff', '--binary', s['start'], s['commit'], binary=True).stdout
                    (self.patches / ('%s-%d.patch' % (chain, k))).write_bytes(patch)
                    # v2: chains.<c>.tasksDir / testsDir (default tasks/, tests/ as in v1); v3-34: chains.<c>.taskPattern
                    tp = P['chains'][chain].get('taskPattern')
                    md = (resolve_nr(tp.format(k=k)) if tp else
                          paths.resolve(P['chains'][chain].get('tasksDir', 'tasks')) / ('%s-%d.md' % (chain, k))).read_text()
                    text, _ = task_statement(md)  # 5.1 (v3-18a): bookkeeping first line removed, checked
                    d = mats / ('%s-%d' % (chain, k))
                    d.mkdir()
                    (d / 'TASK.md').write_text(text)
                    if hcfg:
                        s.update(self.cumulative_hidden(hcfg, k))
                        steps[k] = s
                        continue
                    tdir = paths.resolve(P['chains'][chain].get('testsDir', 'tests')) / ('%s-%d' % (chain, k))
                    hidden = sorted(tdir.glob('*.test.ts'))
                    # Shared test code next to the tests (e.g. app.ts); copied with them, never run on its own.
                    support = sorted(p for p in tdir.glob('*.ts') if not p.name.endswith('.test.ts'))
                    s['hidden'] = [str(h) for h in hidden]
                    s['hiddenSupport'] = [str(p) for p in support]
                    s['hiddenSha256'] = {h.name: sha256_file(h) for h in hidden + support}
                    s['recordOnlyTests'] = record_only_tests([tdir])  # r141 (2) (v3-31)
                steps[k] = s
            self.refs[chain] = steps
        # v4-1: the start override, checked statically and against the run repo; subject-visible texts guarded
        if self.override_code:
            ent = start_overrides(P)[self.override_code]
            rec = start_override_check(P, self.override_code, ent, self.refs[ent['chain']][0]['commit'])
            rg = lambda *a: self.rgit(*a, check=False).stdout  # noqa: E731
            run_head = rg('rev-parse', 'refs/heads/' + ent['branch']).strip()
            refs_now = rg('for-each-ref', '--format=%(objectname) %(refname)').splitlines()
            if run_head != ent['commit'] or any(' refs/tags/' in r for r in refs_now) or \
                    [r for r in refs_now if r.split(' ', 1)[1].startswith('refs/heads/')] != [run_head + ' refs/heads/' + ent['branch']]:
                raise SystemExit('start override %s: run repo head %s / refs %s are not the single start branch'
                                 % (self.override_code, run_head, refs_now[:5]))
            if not self.resume:
                log_all = rg('log', '--format=%H %an <%ae> %ad %s', 'refs/heads/' + ent['branch'])
                (self.out / 'start-override-run-repo-log.txt').write_text(log_all)
                rec['runRepo'] = {
                    'clone': 'git clone -q --bare --no-hardlinks --single-branch --branch %s --no-tags %s repo.git'
                             % (ent['branch'], rec['repo']),
                    'referenceRefs': 'refs/c7ref/step-<k> <- %s refs/tags/%s (k = 0..%d)'
                                     % (SRC_GIT, P['chains'][ent['chain']]['tagPattern'], P['steps']),
                    'forEachRef': refs_now, 'head': run_head,
                    'logFile': 'start-override-run-repo-log.txt',
                    'logSha256': hashlib.sha256(log_all.encode()).hexdigest(), 'logLines': len(log_all.splitlines()),
                    'logSinceReferenceStep0': rg('log', '--format=%H %an <%ae> %ad%n%B',
                                                 '%s..%s' % (rec['parent'], run_head)).splitlines()}
            terms = subject_terms(ent)
            al = term_allowances(ent, self.mode)
            mat_allow = {}
            for it in al.get('items') or []:
                if str(it.get('source', '')).startswith('material:'):
                    f = mats / it['source'][len('material:'):]
                    if not f.is_file() or sha256_file(f) != it.get('sha256'):
                        raise SystemExit('start override: allowance for %s does not match the material file' % it['source'])
                    mat_allow.setdefault(it['source'][len('material:'):], {})[it['term']] = it['count']
            guards = [guard_subject_text('run directory path', str(self.out.resolve()), terms)]
            guards += [guard_subject_text('chain-run id %s' % c['id'], c['id'], terms) for c in self.chain_runs]
            guards += [guard_subject_text('protocol %s' % w, t, terms) for w, t in protocol_subject_texts(P)]
            for f in sorted(mats.rglob('*')):
                if f.is_file():
                    rel = str(f.relative_to(mats))
                    guards.append(guard_subject_text('material %s' % rel, f.read_text(errors='replace'), terms,
                                                     mat_allow.get(rel)))
            names = set()
            for d in sorted(resolve_nr(hidden_tests_cfg(P, ent['chain'])['dir']).glob('step-*')):
                if (d / 'META.json').is_file():
                    names |= {t['name'] for t in json.loads((d / 'META.json').read_text()).get('tests') or []}
            # skipped in prompts only when the allowances list the hidden-test names as a known source
            names = names if any(it.get('source') == 'hiddenTestNames' for it in al.get('items') or []) else set()
            self.override_test_names = names
            rec['guards'] = {'checked': len(guards), 'hits': 0, 'terms': len(terms),
                             'allowances': {'status': al.get('status'), 'items': len(al.get('items') or [])},
                             'knownTestNames': len(names), 'where': [g['where'] for g in guards],
                             'allowed': [{'where': g['where'], 'allowed': g['allowed']} for g in guards if g['allowed']]}
            self.override = rec
        # checked (path + sha256); the gate files hashed once (re-checked before every gate run and at every step)
        self.reference_starts = {}
        for code in sorted({c['start'] for c in self.chain_runs if c.get('start') and not override_code_of(P, c)}):
            ent = start_overrides(P)[code]
            self.reference_starts[code] = reference_start_check(P, code, ent, self.refs[ent['chain']][0]['commit'])
        self.debt_tables = {}
        for c in self.chain_runs:
            if c['arm'] in GATED_ARMS or step_start_naming_cfg(P, c.get('start')):  # v8: step-start naming too
                if not c.get('start'):
                    raise SystemExit('chain-run %s: a gated arm needs a start code (its gate identity table)' % c['id'])
                self.debt_tables.setdefault(c['start'], debt_baseline(P, c['start']))
        naming_runs = [c['id'] for c in self.chain_runs if step_start_naming_cfg(P, c.get('start'))]
        if naming_runs:  # v8 (pilot-naming): switches and head checked at setup (fail closed)
            naming_switches(P)
            if not isinstance(P['prompts'].get('namingHead'), str) or not P['prompts']['namingHead']:
                raise SystemExit('protocol prompts.namingHead missing (step-start naming chain-runs %s)' % naming_runs)
            for c in self.chain_runs:
                if c['id'] in naming_runs and c['arm'] in GATED_ARMS:
                    raise SystemExit('chain-run %s: step-start naming is for an ungated arm only' % c['id'])
        self.gate_rec = gate_record(P) if any(c['arm'] in GATED_ARMS for c in self.chain_runs) or naming_runs else None
        if self.gate_rec is not None and self.opts.get('checkerOff'):
            raise SystemExit('--checker-off: gated arms need the checker')
        self.mount_owner = mount_owner_cfg(P)
        graph_sha = self.checker_rec['graphSha256']  # formal (F1): graph-v6, checked in checker_v6_record
        if livepage_cfg(P) and not paths.resolve(livepage_cfg(P)['generator']).is_file():
            raise SystemExit('materials.livePage.generator not found: %s' % paths.resolve(livepage_cfg(P)['generator']))
        if self.resume:
            self.verify_resume(base, graph_sha)
            self.patches = self.out / 'patches'
            return
        write_json(self.out / 'RUN.json', {
            'label': self.label, 'mode': self.mode, 'backend': self.backend.mode, 'createdAt': utcnow(),
            'protocolSha256': sha256_file(PROTOCOL_PATH), 'graphSha256': graph_sha,
            'checkerSha256': sha256_file(checker_dir(P) / 'analyze.mjs'),
            'feedbackSha256': sha256_file(feedback_script(P)), 'feedbackScript': str(feedback_script(P)),
            # 5.1 (v3-19..v3-22): arms, selector, seed, switches, contract lists, first-line rule
            'arms': {'names': list(ARMS), 'config': P['arms'], 'checks': self.arm_checks,
                     'contrasts': P.get('armContrasts')},
            'selectorScript': str(selector_script(P)), 'selectorSha256': sha256_file(selector_script(P)),
            'selectorSeed': P['checker']['selectorSeed'], 'checkerSwitches': P['checker']['switches'],
            'feedbackV7Probe': self.feedback_probe,
            'contractNames': {c: (None if v is None else {'path': v['path'], 'sha256': v['sha256']})
                              for c, v in self.contracts.items()},
            'checkerOff': bool(self.opts.get('checkerOff')),
            # formal (F1): every checker-v6 file and the graph (review ruling 26.1: RUN_FREEZE lists the same)
            'checkerV7': self.checker_rec,
            # formal (F7): granularity as resolved (7step | 3-2-2) and the merged-round section when 3-2-2
            'granularity': {'mode': granularity(P), 'steps': P['steps'], 'bigtask': P.get('bigtask'),
                            'wallSeconds': P['rounds']['wallSeconds'], 'promptInitial': P['prompts']['initial'],
                            'maxNudges': (P['rounds'].get('firstNudge') or {}).get('maxNudges')},
            'legacyScript': str(legacy_script(P)) if legacy_on(P) else None,
            'legacyScriptSha256': sha256_file(legacy_script(P)) if legacy_on(P) else None,
            'architectureSha256': sha256_file(mats / 'ARCHITECTURE.md'),
            'runEnvironmentSha256': sha256_file(mats / 'RUN_ENVIRONMENT.md'),
            'image': image_id(), 'imageRole': 'test containers, checker image, dependency cache (both drivers)',
            'subject': subject_record(P), 'subjectImage': subject_image_id(),
            'concurrency': self.opts.get('concurrency'),
            'supportMode': P['betweenSteps']['supportCommits']['mode'],
            # v2 (L38-L40): where things come from and which support list the subject chain gets
            # v3-32 (review item 142): host id, assignment record and the host's environment fingerprint
            'hostId': self.opts.get('hostId'), 'assignment': self.opts.get('assignmentRecord'),
            'host': hostenv.fingerprint(self.opts.get('hostId'), DEPS_ROOT, P),
            'pipelineDir': str(PIPE), 'experimentRoot': str(EXP), 'sourceGit': str(SRC_GIT),
            'sourceGitRecord': source_git_record(),  # v3-17
            'depsCacheRoot': str(DEPS_ROOT),
            'depsCacheRecord': deps_cache_record(),  # v3-18b
            'subjectSupports': {'status': (P['betweenSteps'].get('subjectSupports') or {}).get('status', 'v1'),
                                'perChainStep': {c: {str(k): s.get('subjectSupports') for k, s in st.items() if k >= 2}
                                                 for c, st in self.refs.items()}},
            'generatedFiles': P['betweenSteps'].get('generatedFiles'),
            # v3 draft: livepage generator (arm B only); None = off
            'livePage': ({'generator': str(paths.resolve(livepage_cfg(P)['generator'])),
                          'generatorSha256': sha256_file(paths.resolve(livepage_cfg(P)['generator'])),
                          'arms': [], 'when': 'off in 5.1'}
                         if livepage_cfg(P) else None),
            'tagPatterns': {c: P['chains'][c]['tagPattern'] for c in self.refs},
            # v4-1: where each chain-run starts (reference step-0 or the start override) and the override record
            'chainStarts': {c['id']: self.chain_start_record(c) for c in self.chain_runs},
            'startOverride': self.override,
            'referenceStarts': self.reference_starts, 'debtTables': self.debt_tables,
            'gateV8': None if self.gate_rec is None else {**self.gate_rec, 'config': P.get('gate')},
            'mainExperiment': P.get('mainExperiment'),
            'cells': {c['id']: cell_name(c['arm'], c.get('start')) for c in self.chain_runs},
            'mountOwnerCheck': self.mount_owner,
            'disallowedTools': P['subject']['disallowedTools'],
            'mongo': {'floorEnabled': mongo_cfg['enabled'], 'subjectSidecar': sidecar_on,
                      'image': mongo_cfg['image'], 'imageIdPinned': mongo_cfg.get('imageId'),
                      'imageIdLocal': self.mongo_image_id, 'envVar': mongo_cfg['envVar'],
                      'uri': mongo_cfg['uri']},
            'heavySlots': self.heavy_slots,
            'repoTestsEnabled': P['functionalFloor']['repoTests']['enabled'],
            # v3-34 / v3-35: W1 hidden-test tools ({file: sha256} at setup, expected-list comparison, retry check)
            'hiddenTools': getattr(self, 'hidden_tools', {}),
            'chainSteps': P.get('chainSteps'),
            'options': {k: v for k, v in self.opts.items() if k != 'credential'},
            'references': {c: {str(k): {x: v for x, v in s.items() if x not in ('hidden', 'hiddenSupport')} | {
                'hiddenTests': [Path(h).name for h in s.get('hidden', [])],
                'hiddenSupport': [Path(h).name for h in s.get('hiddenSupport', [])]} for k, s in st.items()}
                for c, st in self.refs.items()}})
        # v4-1: every chain-run entry carries chainStart {code, commit, tree, ref} (read back by continue, ignored)
        write_json(self.out / 'PLAN.json', [{**c, 'chainStart': self.chain_start_record(c)} for c in self.chain_runs])
        self.event('run_start', mode=self.mode, chainRuns=[c['id'] for c in self.chain_runs])

    def hidden_tools_setup(self, P, chain, hcfg):
        """v3-34 / v3-35 (review items 145 (a), 148): W1 hidden tests are read in place (never copied into the
        pipeline). Records {file: sha256} of the tools folder, compares it one by one with the expected list
        (--tools-expected, else hiddenTests.toolsExpectedSha256; any difference stops setup before anything runs),
        checks the startup retry note and signature in tools/server.ts and the source repo name. continue: the
        files must equal the first process's RUN.json record."""
        want = P['chains'][chain].get('sourceGitName')
        if want and SRC_GIT.name != want:
            raise SystemExit('chain %s reads %s, but the source repo is %s' % (chain, want, SRC_GIT))
        tdir = resolve_nr(hcfg['dir']) / hcfg['toolsDir']
        files = tools_files(tdir)
        exp_src = 'command_line' if self.opts.get('toolsExpected') is not None else \
            ('protocol' if hcfg.get('toolsExpectedSha256') is not None else None)
        expected = self.opts.get('toolsExpected') if exp_src == 'command_line' else hcfg.get('toolsExpectedSha256')
        cmp = require_tools_match(files, expected, 'setup (%s)' % chain)
        rec = {'dir': str(tdir), 'files': files, 'expected': {**cmp, 'source': exp_src,
                                                              'file': self.opts.get('toolsExpectedFile')},
               'retry': retry_signature_check(tdir / 'server.ts', P), 'checkedAt': utcnow(),
               'copyIgnore': list(hcfg.get('copyIgnore') or []), 'mountAt': hcfg['mountAt']}
        if self.resume:
            first = ((json.loads((self.out / 'RUN.json').read_text()).get('hiddenTools') or {}).get(chain) or {})
            if first.get('files') != files:
                raise SystemExit('continue refused: hidden-test tools changed since the run started (%s)' % tdir)
        self.hidden_tools = {**getattr(self, 'hidden_tools', {}), chain: rec}
        return rec

    def check_hidden_tools(self, chain):
        """v3-35: before every floor, the tools folder must still be the one recorded at setup."""
        rec = (getattr(self, 'hidden_tools', None) or {}).get(chain)
        if rec is None:
            return None
        now = tools_files(rec['dir'])
        if now != rec['files']:
            ch = sorted(set(now) ^ set(rec['files']) | {f for f in set(now) & set(rec['files']) if now[f] != rec['files'][f]})
            raise HiddenToolsChanged('hidden-test tools changed since setup (%s): %s' % (rec['dir'], ', '.join(ch)))
        return rec

    def cumulative_hidden(self, hcfg, k):
        """v3-34 (review item 145 (a)): step k's floor set = the tests of every step-NN folder with NN <= k; record-only
        tests from their META.json; tests with META supersededAt <= k excluded (apply_exclusions)."""
        dirs = cumulative_step_dirs(hcfg, k)
        if not dirs:
            raise SystemExit('no hidden-test folder up to step %d under %s' % (k, resolve_nr(hcfg['dir'])))
        groups, hidden, support, shas = [], [], [], {}
        for j, d in dirs:
            tests = sorted(d.glob('*.test.ts'))
            sup = sorted(p for p in d.glob('*.ts') if not p.name.endswith('.test.ts'))
            groups.append({'step': j, 'dir': str(d), 'tests': [p.name for p in tests], 'support': [p.name for p in sup],
                           'metaSha256': sha256_file(d / 'META.json') if (d / 'META.json').is_file() else None})
            hidden += [str(p) for p in tests]
            support += [str(p) for p in sup]
            shas.update({'%s/%s' % (d.name, p.name): sha256_file(p) for p in tests + sup})
        excl = superseded_exclusions(dirs, k)
        return {'hiddenLayout': 'cumulative', 'hiddenSteps': [j for j, _ in dirs], 'hiddenGroups': groups,
                'hidden': hidden, 'hiddenSupport': support, 'hiddenSha256': shas,
                'excludedCases': sorted(excl), 'excludedCaseRecs': excl,
                'recordOnlyTests': record_only_tests([d for _, d in dirs])}

    def merged_refs(self, P, chain, ref, mats):
        """formal (F7, ported from v3-drafts/bigtask-02/pipeline/workflow.py setup): pipeline step k = merged round k.
        Reference = tag of the round's last human step, start and reset target = previous round end (round 1: step-0),
        statement = bigtask.tasksDir/round-k.md, hidden tests = the union of the round steps' v2 folders
        (ROUND_TESTS.json, sha256 checked) minus EXCLUDED.json files; EXCLUDED.json cases are dropped in floor()."""
        hidden_all = load_hidden(P)
        steps = {}
        for k in range(0, P['steps'] + 1):
            end_tag, start_tag = round_tags(P, chain, k)
            s = {'tag': end_tag, 'commit': src_rev(end_tag)}
            if k >= 1:
                br = big_round(P, k)
                s['round'] = k
                s['humanSteps'] = br['steps']
                s['startTag'] = start_tag
                s['start'] = src_rev(start_tag)
                s['supportsByStep'] = {str(h): [x['sha'] for x in ref['steps'][h]['supportCommits']] for h in br['steps']}
                s['supports'] = [x for h in br['steps'] for x in s['supportsByStep'][str(h)]]
                s['subjectSupports'] = [e for h in br['steps'] if h >= 2 and k >= 2
                                        for e in subject_supports_for(P, chain, h, s['supportsByStep'][str(h)])]
                if k == 1 and any(subject_supports_for(P, chain, h, s['supportsByStep'][str(h)])
                                  for h in br['steps'] if h >= 2):
                    raise SystemExit('3-2-2: subject supports listed for a step of round 1 (no place to apply them)')
                s['tree'] = src_git('rev-parse', s['commit'] + '^{tree}').stdout.strip()
                patch = src_git('diff', '--binary', s['start'], s['commit'], binary=True).stdout
                (self.patches / ('%s-%d.patch' % (chain, k))).write_bytes(patch)
                md = (paths.resolve(P['bigtask']['tasksDir']) / ('round-%d.md' % k)).read_text()
                text, _ = task_statement(md)  # 5.1 (v3-18a)
                d = mats / ('%s-%d' % (chain, k))
                d.mkdir()
                (d / 'TASK.md').write_text(text)
                hr = hidden_all[k]
                groups, hidden, support, shas = [], [], [], {}
                for g in hr['groups']:
                    gdir = paths.resolve(g['dir'])
                    gh = [gdir / n for n in g['tests'] if (g['step'], n) not in hr['excludedFiles']]
                    gs = [gdir / n for n in g['support']]
                    for f in gh + gs:
                        if sha256_file(f) != g['sha256'][f.name]:
                            raise SystemExit('3-2-2 hidden test %s differs from ROUND_TESTS.json' % f)
                    groups.append({'step': g['step'], 'hidden': [str(f) for f in gh], 'support': [str(f) for f in gs]})
                    hidden += [str(f) for f in gh]
                    support += [str(f) for f in gs]
                    shas.update({'%s/%s' % (gdir.name, f.name): sha256_file(f) for f in gh + gs})
                s['hiddenGroups'] = groups
                s['hidden'] = hidden
                s['hiddenSupport'] = support
                s['hiddenSha256'] = shas
                s['excludedFiles'] = sorted('monitor-%d/%s' % x for x in hr['excludedFiles'])
                s['excludedCases'] = sorted(hr['excludedCases'])
                s['excludedCaseRecs'] = hr['excludedCases']
                # r141 (2) (v3-31): record-only tests of every group's META.json
                s['recordOnlyTests'] = record_only_tests(sorted({str(paths.resolve(g['dir'])) for g in hr['groups']}))
            steps[k] = s
        return steps

    def chain_start(self, cr):
        """v4-1: the chain-run's start commit: the start override's commit, else reference step-0 (v3). v4-2: S0 (a
        reference entry) is reference step-0."""
        if override_code_of(self.protocol, cr):
            return start_overrides(self.protocol)[cr['start']]['commit']
        return self.refs[cr['chain']][0]['commit']

    def chain_start_record(self, cr):
        commit = self.chain_start(cr)
        if override_code_of(self.protocol, cr):
            ent = start_overrides(self.protocol)[cr['start']]
            return {'code': cr['start'], 'commit': commit, 'tree': ent['tree'], 'ref': ent['tag'],
                    'branch': ent['branch'], 'sourceGit': str(start_override_repo(ent)),
                    'parent': ent['parent'], 'cumulativeBase': commit}
        ref0 = self.refs[cr['chain']][0]
        return {'code': cr.get('start'), 'commit': commit, 'tree': src_git('rev-parse', commit + '^{tree}').stdout.strip(),
                'ref': ref0.get('tag'), 'branch': None, 'sourceGit': str(SRC_GIT), 'parent': None,
                'cumulativeBase': commit}

    def checker_step_record(self):
        """formal (F1): START.json / STEP.json copy of the run's checker record (all checker-v6 file sha256 and the
        graph sha256), recomputed now so that a file changed during the run shows up as a difference."""
        cdir = Path(self.checker_rec['checkerDir'])
        files = {rel: sha256_file(cdir / rel) if (cdir / rel).is_file() else None for rel in self.checker_rec['files']}
        g = sha256_file(self.checker_rec['graph'])
        return {'checkerDir': self.checker_rec['checkerDirRel'], 'graph': self.checker_rec['graphRel'], 'graphSha256': g,
                'files': files, 'sameAsRun': files == self.checker_rec['files'] and g == self.checker_rec['graphSha256']}

    # -- snapshots
    def export(self, commit, what='server'):
        d = self.scratch / ('%s-%s' % (commit[:12], what))
        with self.lock:
            if (d / '.done').exists():
                return d
        tmp = self.scratch / ('tmp-' + uuid.uuid4().hex[:8])
        tmp.mkdir()
        arch = self.rgit('archive', commit, *([what] if what != 'all' else []), binary=True, timeout=300).stdout
        sh(['tar', '-x', '-C', str(tmp)], input=arch, binary=True, timeout=300)
        with self.lock:
            if (d / '.done').exists():
                shutil.rmtree(tmp)
            else:
                tmp.rename(d)
                (d / '.done').write_text('')
        return d

    def snapshot(self, ws, parent, ref, materials, msg):
        idx = self.scratch / ('index-' + uuid.uuid4().hex[:8])
        env = {**GIT_ENV, 'GIT_INDEX_FILE': str(idx), 'GIT_DIR': str(self.repo), 'GIT_WORK_TREE': str(ws)}
        sh(['git', 'read-tree', parent], cwd=ws, env=env)
        # D6 (review ruling 52): server/node_modules stays out through the run repo's info/exclude, not a pathspec.
        # An exclude pathspec makes git add exit 1 when the repo's own .gitignore ignores that path and it exists.
        ex = self.repo / 'info' / 'exclude'
        with self.lock:
            if '/server/node_modules' not in (ex.read_text().splitlines() if ex.exists() else []):
                ex.parent.mkdir(exist_ok=True)
                with ex.open('a') as f:
                    f.write('/server/node_modules\n')
        excl = [':(exclude)' + m for m in materials]
        sh(['git', 'add', '-A', '--', '.', *excl], cwd=ws, env=env, timeout=300)
        tree = sh(['git', 'write-tree'], cwd=ws, env=env).stdout.strip()
        idx.unlink()
        commit = self.rgit('commit-tree', tree, '-p', parent, '-m', msg).stdout.strip()
        self.rgit('update-ref', ref, commit)
        return commit, tree

    def attempt_lines(self, ws, start, prev_tree, materials, ref, msg):
        """formal (F4, from bigtask-02): the workspace after one attempt of the first round (initial call or nudge),
        written to the run repo exactly like snapshot() (temporary index, materials and server/node_modules excluded),
        commit + ref refs/c7/<chain-run>/step-<k>/attempts/round-1-<n>. Returns the tree and the added/deleted lines
        against the tree before the attempt (git diff --numstat; binary files count 0 lines). Record only."""
        commit, tree = self.snapshot(ws, start, ref, materials, msg)
        base = prev_tree or self.rgit('rev-parse', start + '^{tree}').stdout.strip()
        rows = self.rgit('diff', '--numstat', base, tree).stdout.splitlines()
        add = dele = 0
        for row in rows[:100000]:
            parts = row.split('\t')
            if len(parts) >= 3:
                add += int(parts[0]) if parts[0].isdigit() else 0
                dele += int(parts[1]) if parts[1].isdigit() else 0
        return {'tree': tree, 'commit': commit, 'ref': ref, 'addedLines': add, 'deletedLines': dele,
                'filesChanged': len(rows)}

    # -- support commits between steps
    def apply_supports(self, base, entries, wt, chain=None, k=None):
        """Apply the subject's support commits of step k onto base (the agent's final snapshot of
        k-1). v2: entries = betweenSteps.subjectSupports for (chain, k) (L38); before the first
        commit the generated files are restored to their reference step k-1 version, after the
        last one they are rebuilt (L39). Nothing at all happens when entries is empty."""
        mode = self.protocol['betweenSteps']['supportCommits']['mode']
        entries = [e if isinstance(e, dict) else {'sha': e, 'expectBreak': False, 'note': None} for e in entries]
        supports = [e['sha'] for e in entries]
        log = {'mode': mode, 'base': base, 'subjectList': entries, 'supports': [], 'ok': True}
        if not supports:
            log['result'] = base
            log['generated'] = {'action': 'none', 'reason': 'no support commits for the subject at this step'}
            return log
        self.rgit('worktree', 'add', '--detach', str(wt), base, timeout=300)
        g = lambda *a, **kw: sh(['git', *a], cwd=wt, env=GIT_ENV_RAW, **kw)  # noqa: E731
        try:
            gen = self.restore_generated(g, wt, base, supports, chain, k)
            log['generated'] = gen
            for s in supports:
                parents = g('rev-list', '--parents', '-n', '1', s).stdout.split()[1:]
                row = {'sha': s, 'parents': len(parents)}
                if mode == 'all':
                    args = ['cherry-pick', '-x', '--keep-redundant-commits'] + (['-m', '1'] if len(parents) > 1 else []) + [s]
                    r = g(*args, check=False, timeout=300)
                    row['exit'] = r.returncode
                    if r.returncode != 0:
                        row['conflicts'] = g('diff', '--name-only', '--diff-filter=U', check=False).stdout.split()
                        row['output'] = (r.stdout + r.stderr)[-2000:]
                        g('cherry-pick', '--abort', check=False)
                elif mode == 'server_only':
                    diff = g('diff', '--binary', parents[0], s, '--', 'server/', binary=True).stdout
                    if not diff.strip():
                        row['exit'], row['skipped'] = 0, 'no server/ change'
                    else:
                        r = sh(['git', 'apply', '--3way', '--index', '--whitespace=nowarn'], cwd=wt,
                               env=GIT_ENV_RAW, input=diff, binary=True, check=False, timeout=300)
                        row['exit'] = r.returncode
                        if r.returncode != 0:
                            row['conflicts'] = g('diff', '--name-only', '--diff-filter=U', check=False).stdout.split()
                            row['output'] = (r.stdout + r.stderr).decode(errors='replace')[-2000:]
                            g('reset', '--hard', '-q', check=False)
                        else:
                            g('commit', '-q', '--allow-empty', '-m', 'support %s (server/ only)' % s)
                else:
                    raise ValueError('unknown support mode ' + mode)
                log['supports'].append(row)
                if row['exit'] != 0:
                    log['ok'] = False
                    log['failedAt'] = s
                    log['failedAtExpectedBreak'] = any(e['sha'] == s and e.get('expectBreak') for e in entries)
                    break
            if log['ok']:
                gen.update(self.after_supports_generated(g, wt, base, gen, chain, k))
                log['result'] = g('rev-parse', 'HEAD').stdout.strip()
            elif gen.get('action') == 'restored':
                gen['discarded'] = 'break: the restore commit is dropped with the rest (reset to the reference)'
        finally:
            self.rgit('worktree', 'remove', '--force', str(wt), check=False, timeout=300)
            self.rgit('worktree', 'prune', check=False)
        return log

    # -- v2 generated files (SECOND_FREEZE_TODO row 9, L39)
    def _blob(self, g, commit, path):
        r = g('show', '%s:%s' % (commit, path), check=False, binary=True)
        return r.stdout if r.returncode == 0 else None

    @staticmethod
    def _h(b):
        return hashlib.sha256(b).hexdigest() if b is not None else None

    def restore_generated(self, g, wt, base, supports, chain, k):
        cfg = self.protocol['betweenSteps'].get('generatedFiles') or {}
        files = list(cfg.get('files') or [])
        if not files:
            return {'action': 'none', 'reason': 'no generated files configured'}
        # review 2026-10-26 pipeline-v2 1-2: fixed rule, no switches. Any support commit to apply ->
        # restore to the version in reference step k-1 (the base the support diffs were made on),
        # apply, rebuild. (Empty list: apply_supports returns before this.)
        src = self.refs[chain][k - 1]['commit']
        rows, changed = [], False
        for f in files:
            before, want = self._blob(g, base, f), self._blob(g, src, f)
            row = {'path': f, 'sha256Before': self._h(before), 'sha256Restored': self._h(want),
                   'changedByRestore': before != want}
            if before != want:
                changed = True
                target = Path(wt) / f
                if want is None:
                    g('rm', '-q', '--', f)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(want)
                    g('add', '--', f)
            rows.append(row)
        rec = {'action': 'restored', 'restoredFrom': src,
               'restoredFromTag': self.refs[chain][k - 1]['tag'], 'files': rows, 'restoreCommit': None}
        if changed:
            g('commit', '-q', '-m', 'restore generated files (pipeline v2, L39)')
            rec['restoreCommit'] = g('rev-parse', 'HEAD').stdout.strip()
        return rec

    def after_supports_generated(self, g, wt, base, gen, chain, k):
        if gen.get('action') != 'restored':
            return {}
        cfg = self.protocol['betweenSteps']['generatedFiles']
        files = [r['path'] for r in gen['files']]
        after = {f: self._blob(g, 'HEAD', f) for f in files}
        for r in gen['files']:
            r['sha256AfterSupports'] = self._h(after[r['path']])
        out = {}
        rb = self.regenerate(wt, files, cfg['rebuild'], chain, k)
        out['rebuild'] = {x: v for x, v in rb.items() if x != 'contents'}
        if rb.get('ok'):
            final = {f: rb['contents'].get(f) for f in files}
            out['finalSource'] = 'rebuilt'
        else:
            # review pipeline-v2 2: back to the agent's own version and one note the analysis can count
            final = {f: self._blob(g, base, f) for f in files}
            out['finalSource'] = 'subject_version (rebuild failed)'
            text = cfg['rebuild']['failureNote']
            out['notes'] = {text: {f: 1 for f in files}}
        changed = False
        for r in gen['files']:
            f = r['path']
            r['sha256Final'] = self._h(final[f])
            if final[f] != after[f]:
                changed = True
                if final[f] is None:
                    g('rm', '-q', '--', f)
                else:
                    (Path(wt) / f).write_bytes(final[f])
                    g('add', '--', f)
        out['finalCommit'] = None
        if changed:
            g('commit', '-q', '-m', 'regenerate generated files (pipeline v2, L39: %s)' % out['finalSource'])
            out['finalCommit'] = g('rev-parse', 'HEAD').stdout.strip()
        return out

    def regenerate(self, wt, files, rcfg, chain, k):
        """Rebuild the generated files of a worktree in the test image (floor_entry.py with a build
        list only, no tests), --network none, dependency cache of the worktree's lockfile, inside
        the heavy gate. Returns {'ok', 'exit', 'seconds', 'reason', 'logTail', 'contents': {path: bytes}}.
        Needs Docker (not exercised by the unit tests, which replace this method)."""
        t = time.monotonic()
        lock = (Path(wt) / 'server' / 'package-lock.json').read_bytes()
        key, deps = deps_dir_for(lock)
        if deps is None:
            return {'ok': False, 'reason': 'deps_missing', 'lockfileSha256': key, 'seconds': 0.0, 'contents': {}}
        d = self.scratch / ('regen-' + uuid.uuid4().hex[:8])
        d.mkdir()
        lock_wait = self.heavy_acquire('regenerate', chain=chain, step=k)
        name = 'c7-regen-' + uuid.uuid4().hex[:10]
        try:
            shutil.copytree(Path(wt) / 'server', d / 'server', symlinks=True,
                            ignore=shutil.ignore_patterns('node_modules'))
            cfg = {'build': [rcfg['command']], 'buildRecordOnly': [], 'hidden': [], 'repo': [],
                   'buildTimeout': rcfg.get('timeoutSeconds', 300), 'testTimeout': 60, 'repoTimeout': 60}
            args = ['docker', 'run', '--name', name, '--network', 'none', *COMMON, *self.label_args,
                    *mount(d, '/work', False), *mount(deps / 'node_modules', '/opt/deps/node_modules'),
                    *mount(PIPE / 'floor_entry.py', '/runner/floor_entry.py'),
                    image_id(), 'python3', '-I', '/runner/floor_entry.py', json.dumps(cfg)]
            try:
                r = subprocess.run(args, capture_output=True, text=True, timeout=rcfg.get('timeoutSeconds', 300) + 120)
                rc = r.returncode
            except subprocess.TimeoutExpired:
                rc = 124
            docker_rm(name)
            inner = json.loads((d / 'FLOOR.json').read_text()) if (d / 'FLOOR.json').exists() else {}
            b = (inner.get('build') or [{}])[0]
            ok = rc == 0 and b.get('exit_code') == 0
            contents = {}
            for f in files:
                fp = d / f
                contents[f] = fp.read_bytes() if fp.exists() else None
            out = {'ok': ok, 'exit': b.get('exit_code'), 'containerExit': rc, 'command': rcfg['command'],
                   'lockfileSha256': key, 'logTail': (b.get('output_tail') or '')[-2000:],
                   'reason': None if ok else 'rebuild command failed',
                   'seconds': round(time.monotonic() - t, 1), 'contents': contents if ok else {}}
            if self.heavy_lock is not None:  # v10: only with a heavy lock
                out['lockWaitSeconds'] = lock_wait
            return out
        finally:
            self.heavy.release()
            docker_rm(name)
            shutil.rmtree(d, ignore_errors=True)

    # -- checker
    def checker(self, snap_dir, base_dir, out, env=None):
        t = time.monotonic()
        r = sh(['/opt/homebrew/bin/timeout', str(self.protocol['checker']['timeoutSeconds']), 'node',
                str(checker_dir(self.protocol) / 'analyze.mjs'), str(snap_dir), str(base_dir), str(out)],
               env={**BASE_ENV, **(env or {})}, check=False, timeout=self.protocol['checker']['timeoutSeconds'] + 30)
        ok = r.returncode == 0 and Path(out).exists()
        if ok:
            # formal (F1): fail closed if the report was made with another graph or has no measure-3 key
            rep = json.loads(Path(out).read_text())
            if rep.get('graphSha256') != self.checker_rec['graphSha256']:
                raise CheckerInfraError('checker report %s: graphSha256 %s is not the run graph %s'
                                   % (out, rep.get('graphSha256'), self.checker_rec['graphSha256']))
            if not isinstance(rep.get('fileKindConventions'), dict):
                raise CheckerInfraError('checker report %s has no fileKindConventions (not checker v6?)' % out)
        return {'ok': ok, 'exit': r.returncode, 'seconds': round(time.monotonic() - t, 1),
                'stderr': r.stderr[-2000:] if not ok else ''}

    # -- functional floor
    def floor(self, commit, cr, k, out, sampler=None, coverage=None, only=None, timing=True):
        """v4-3 (review item 265 point 3): floor_once, and when its test container was OOM-killed, once more in a new
        container on the same snapshot. The OOM attempt is moved to <out>/oom-attempt-1/ (kept, not counted) and the
        retry writes <out> as usual; FLOOR.json oomRetries = 0 | 1, oomAttempts = [{dir, status, containerState}],
        oomTwice = the retry was OOM-killed too (then the round records it, round_holds sets hold kill_or_oom and
        run_chain stops the chain-run: FloorOOMError). An OOM is infrastructure, never a test failure. Same in every
        arm and for every floor run (coverage rerun and timing rerun included)."""
        res = self.floor_once(commit, cr, k, out, sampler=sampler, coverage=coverage, only=only, timing=timing)
        res['oomRetries'], res['oomAttempts'], res['oomTwice'] = 0, [], False
        if not res.get('oom_killed'):
            return res
        first = res
        hold_dir = out.with_name(out.name + '.oom-moving-' + uuid.uuid4().hex[:6])
        os.rename(out, hold_dir)
        out.mkdir(parents=True)
        os.rename(hold_dir, out / 'oom-attempt-1')
        try:
            adir = str((out / 'oom-attempt-1').relative_to(self.out))
        except ValueError:
            adir = str(out / 'oom-attempt-1')
        att = {'dir': adir, 'status': first.get('status'), 'containerState': first.get('container_state')}
        self.event('infrastructure_floor_oom_retry', chainRun=cr['id'], step=k, attempt=1, dir=att['dir'],
                   infrastructure=True, subjectEvent=False)
        res = self.floor_once(commit, cr, k, out, sampler=sampler, coverage=coverage, only=only, timing=timing)
        res['oomRetries'], res['oomAttempts'] = 1, [att]
        res['oomTwice'] = bool(res.get('oom_killed'))
        if res['oomTwice']:
            self.event('infrastructure_floor_oom_twice', chainRun=cr['id'], step=k, infrastructure=True,
                       subjectEvent=False)
        write_json(out / 'FLOOR.json', res)
        return res

    def floor_once(self, commit, cr, k, out, sampler=None, coverage=None, only=None, timing=True):
        """Functional floor of one round snapshot. v3-34 (review item 145 (a)): a chain with hiddenTests (W1) runs the
        cumulative set (every step-NN folder up to k) in the run_hidden.py layout, tools/ copied by path. v3-36:
        coverage = {'round': r, 'kind': 'round1' | 'rerun'} turns V8 coverage on (floor_entry.py) and writes
        <out>/coverage-step.json (coverage-step/1). v3-33 (review item 145 (c)): the merged-layout flag and the mongo
        sidecar are two variables; exclusions apply whenever the step has excludedCaseRecs."""
        FF = self.protocol['functionalFloor']
        out.mkdir(parents=True, exist_ok=True)
        t = time.monotonic()
        ref = self.refs[cr['chain']][k]
        hidden = ref['hidden']
        cumulative = ref.get('hiddenLayout') == 'cumulative'
        if only is not None:  # v3-42: the timing-sensitive single-file rerun (same snapshot, same layout)
            hidden = [h for h in hidden if '%s/%s' % (Path(h).parent.name, Path(h).name) in only]
        tools = self.check_hidden_tools(cr['chain']) if cumulative else None  # v3-35: unchanged since setup
        # formal (F7): 3-2-2 names carry the human step folder (monitor-<k>/<file>), as in bigtask-02; v3-34 W1 the
        # step folder (step-NN/<file>); 7-step as v2
        is_merged = merged(self.protocol)
        named = is_merged or cumulative
        hname = (lambda h: '%s/%s' % (Path(h).parent.name, Path(h).name)) if named else (lambda h: Path(h).name)  # noqa: E731
        res = {'hiddenTestFiles': [hname(h) for h in hidden], 'no_hidden_tests': not hidden,
               'not_run_needs_mongo': [],
               # r141 (1) (v3-31): infrastructure record, 0 when the tests did not run
               'startupRetries': {'count': 0, 'infrastructure': True, 'subjectEvent': False},
               'recordOnlyTests': [r['name'] for r in ref.get('recordOnlyTests') or []]}
        if cumulative:
            res['cumulative'] = {'steps': ref.get('hiddenSteps'), 'toolsDir': tools['dir'],
                                 'toolsSha256': hashlib.sha256(json.dumps(tools['files'], sort_keys=True).encode()).hexdigest(),
                                 'excludedSuperseded': ref.get('excludedCases') or []}
        lock = self.rgit('show', commit + ':server/package-lock.json', binary=True).stdout
        key, deps = deps_dir_for(lock)
        res['lockfileSha256'] = key
        run_hidden = []
        # Needs MongoDB = the env var name appears in a hidden test or in the shared .ts next to
        # them (then every test file of the step gets the database). v3-34: W1 tools/*.ts count as shared .ts.
        var = FF['mongo']['envVar']
        support = ref.get('hiddenSupport', [])
        tool_ts = [str(Path(tools['dir']) / n) for n in sorted(tools['files']) if n.endswith('.ts')] if cumulative else []
        needs_mongo = bool(hidden) and any(var in Path(f).read_text() for f in hidden + support + tool_ts)
        res['needs_mongo'] = needs_mongo
        for h in hidden:
            if needs_mongo and not FF['mongo']['enabled']:
                res['not_run_needs_mongo'].append(hname(h))
            else:
                run_hidden.append(h)
        if deps is None:
            res.update(status='deps_missing', build_ok=None, seconds=round(time.monotonic() - t, 1),
                       hidden={'ran': False, 'reason': 'deps_missing', 'files': [hname(h) for h in run_hidden],
                               'failing': ['hidden tests not run: no dependency cache'] if run_hidden else []},
                       note='pipeline/deps.py %s builds it (needs npm registry)' % commit[:12])
            write_json(out / 'FLOOR.json', res)
            return res
        hcfg = hidden_tests_cfg(self.protocol, cr['chain']) or {}
        ccfg = (self.protocol['chains'][cr['chain']].get('coverage') or {}) if coverage else {}
        d = self.scratch / ('floor-' + uuid.uuid4().hex[:8])
        d.mkdir()
        try:
            arch = self.rgit('archive', commit, 'server', binary=True, timeout=300).stdout
            sh(['tar', '-x', '-C', str(d)], input=arch, binary=True, timeout=300)
            rel = []
            if run_hidden and cumulative:
                # v3-34: hidden-tests/tools/run_hidden.py layout: test/hidden/tools/ + test/hidden/step-NN/
                dest = d / 'server' / hcfg['mountAt']
                shutil.copytree(tools['dir'], dest / 'tools', ignore=shutil.ignore_patterns(*tools['copyIgnore']))
                for h in run_hidden + support:
                    td = dest / Path(h).parent.name
                    td.mkdir(parents=True, exist_ok=True)
                    shutil.copy(h, td / Path(h).name)
                rel = ['%s/%s/%s' % (hcfg['mountAt'], Path(h).parent.name, Path(h).name) for h in run_hidden]
            elif run_hidden and is_merged:
                # formal (F7, bigtask-02): one folder per human step, server/test/chain7/<chain>-<human step>/, with
                # that step's own harness files next to its tests
                for h in run_hidden:
                    td = d / 'server' / 'test' / 'chain7' / Path(h).parent.name
                    td.mkdir(parents=True, exist_ok=True)
                    shutil.copy(h, td / Path(h).name)
                    rel.append('test/chain7/%s/%s' % (Path(h).parent.name, Path(h).name))
                for h in ref.get('hiddenSupport', []):
                    td = d / 'server' / 'test' / 'chain7' / Path(h).parent.name
                    td.mkdir(parents=True, exist_ok=True)
                    shutil.copy(h, td / Path(h).name)
            elif run_hidden:
                td = d / 'server' / 'test' / 'chain7' / ('%s-%d' % (cr['chain'], k))
                td.mkdir(parents=True)
                for h in run_hidden:
                    shutil.copy(h, td / Path(h).name)
                    rel.append('test/chain7/%s-%d/%s' % (cr['chain'], k, Path(h).name))
                for h in ref.get('hiddenSupport', []):
                    shutil.copy(h, td / Path(h).name)
            repo_tests = []
            if FF['repoTests']['enabled']:
                start = self.state[cr['id']]['steps'][k]['start']
                names = self.rgit('ls-tree', '-r', '--name-only', start, 'server/test').stdout.split()
                repo_tests = [n[len('server/'):] for n in names if n.endswith('.test.ts')
                              and (d / n).exists()]
            cfg = {'build': FF['build']['commands'], 'buildRecordOnly': FF['build'].get('recordOnly', []),
                   'hidden': rel, 'repo': repo_tests,
                   'buildTimeout': FF['build']['timeoutSeconds'], 'testTimeout': FF['hiddenTests']['timeoutSeconds'],
                   'repoTimeout': FF['repoTests']['timeoutSeconds'],
                   'startupFailedLine': FF['hiddenTests']['noReport']['feedbackLine'],
                   # v2: fixed-prefix notes printed by hidden tests (record only)
                   'notes': FF['hiddenTests'].get('notes') or {}}
            cov_mounts = []
            if coverage and run_hidden:
                cfg['coverage'] = {'map': {'v8Dir': '/work/v8cov', 'jestCoverage': '/work/jestcov/coverage-final.json',
                                           'serverRoot': '/work/server', 'deps': '/opt/deps/node_modules',
                                           'out': '/work/coverage-map.json'},
                                   'mapTimeout': ccfg.get('mapTimeoutSeconds', 600)}
                for n in ccfg.get('mapper') or []:
                    cov_mounts += mount(Path(tools['dir']) / n, '/runner/' + n)
            net = ['--network', 'none']
            mongo = None
            if needs_mongo and run_hidden:
                # Fresh mongo on a fresh --internal network; the test container joins it.
                mongo = mongo_sidecar.Mongo(FF['mongo'], prefix='c7-fmongo', labels=self.labels)
                try:
                    mongo.start()
                except Exception as e:
                    res['mongo'] = {**mongo.rec, 'error': str(e)[-1500:]}
                    mongo = None
                if mongo is None:
                    res.update(status='floor_container_failed', container_exit=None, build_ok=None,
                               hidden={'ran': False, 'failing': ['test database did not start']},
                               seconds=round(time.monotonic() - t, 1))
                    write_json(out / 'FLOOR.json', res)
                    return res
                res['mongo'] = mongo.rec
                net = ['--network', mongo.net, '--dns', '127.0.0.1']
                cfg['mongoEnvVar'], cfg['mongoUri'] = var, FF['mongo']['uri']
            name = 'c7-floor-' + uuid.uuid4().hex[:10]
            args = ['docker', 'run', '--name', name, *net, *COMMON, *self.label_args,
                    *mount(d, '/work', False), *mount(deps / 'node_modules', '/opt/deps/node_modules'),
                    *mount(PIPE / 'floor_entry.py', '/runner/floor_entry.py'), *cov_mounts,
                    image_id(), 'python3', '-I', '/runner/floor_entry.py', json.dumps(cfg)]
            limit = FF['build']['timeoutSeconds'] * (len(cfg['build']) + len(cfg['buildRecordOnly'])) + FF['hiddenTests']['timeoutSeconds'] + \
                (FF['repoTests']['timeoutSeconds'] if repo_tests else 0) + 120
            if len(rel) > 1:  # no-report recovery may run every hidden file once more on its own
                limit += FF['hiddenTests']['timeoutSeconds'] * len(rel)
            if 'coverage' in cfg:
                limit += cfg['coverage']['mapTimeout']
            try:
                p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                if sampler:
                    sampler.add(name, 'test')
                    if mongo:
                        sampler.add(mongo.name, 'testMongo')
                try:
                    so, se = p.communicate(timeout=limit)
                    rc = p.returncode
                    (out / 'floor-container.log').write_text(so[-20000:] + '\n--- stderr ---\n' + se[-20000:])
                except subprocess.TimeoutExpired:
                    rc = 124
                    docker_rm(name)
                    p.kill()
                    p.communicate(timeout=60)
            finally:
                res['container_state'] = launch_mod.container_state(name)
                res['oom_killed'] = res['container_state'].get('OOMKilled')
                docker_rm(name)
                if sampler:
                    sampler.remove(name)
                    if mongo:
                        sampler.remove(mongo.name)
                if mongo:
                    mongo.stop()
            fj = d / 'FLOOR.json'
            inner = None
            if res.get('oom_killed'):
                res.update(status='floor_container_failed', container_exit=rc, build_ok=None,
                           hidden={'ran': False, 'failing': ['test container OOMKilled (infrastructure)']})
            elif fj.exists():
                inner = json.loads(fj.read_text())
                for f in ['jest-hidden.json', 'jest-repo.json'] + sorted(x.name for x in d.glob('jest-*.file-*.json')):
                    if (d / f).exists():
                        shutil.copy(d / f, out / f)
                res.update(status='ran', container_exit=rc, build=inner['build'], build_ok=inner['build_ok'],
                           build_record_only=inner.get('build_record_only'),
                           # formal (F7): 3-2-2 drops EXCLUDED.json cases (bigtask-02 apply_exclusions); v3-34 W1 drops
                           # META supersededAt <= k; 7-step has none. v3-33 (review item 145 (c)): applied whenever the
                           # step has excludedCaseRecs (it used to depend on a variable later reused for the sidecar)
                           # r141 (2) (v3-31): record-only tests listed apart, never counted (all arms)
                           hidden=apply_record_only(
                               apply_exclusions(inner['hidden'], ref.get('excludedCaseRecs')),
                               ref.get('recordOnlyTests')),
                           repo=inner['repo'],
                           notes=(inner.get('hidden') or {}).get('notes') or {},
                           notesCombinedRunNotCounted=(inner.get('hidden') or {}).get('notesCombinedRunNotCounted') or {})
            else:
                res.update(status='floor_container_failed', container_exit=rc, build_ok=None,
                           hidden={'ran': False, 'failing': ['test container failed (exit %s)' % rc]})
            # r141 (1) (v3-31): startup index race retries of the harness (infrastructure, not the subject)
            res['startupRetries'] = {**startup_retries(d, out, self.protocol),
                                     'noteCounts': retry_note_counts(self.protocol, res.get('notes'))}
            if cumulative and (d / 'hidden-server-starts.jsonl').is_file():  # tools/server.ts SERVER_START_LOG (item 147)
                shutil.copy(d / 'hidden-server-starts.jsonl', out / 'server-starts.jsonl')
            # v3-39 (review item 153): start-timeout retries (infrastructure) and coverage-file counts
            srecs = server_start_records(d, self.protocol)
            res['startupTimeout'] = startup_timeouts(srecs, self.protocol, out / 'jest-hidden.json')
            res['serverStarts'] = server_starts_summary(srecs, self.protocol)
            if res['startupTimeout']['testsNotRunInfrastructure'] and isinstance(res.get('hidden'), dict):
                res['hidden'] = apply_infra_not_run(res['hidden'], res['startupTimeout']['testsNotRunInfrastructure'])
                res['testsNotRunInfrastructure'] = True
            res['serverStartRecords'] = srecs
            if coverage:
                res['coverage'] = self.coverage_file(d, out, inner, cr, k, commit, coverage, cfg, tools, ref, res)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        res.pop('serverStartRecords', None)
        # v3-42 (review items 154, 155); the coverage jitter rerun (not counted) never triggers it
        if timing and only is None and (coverage or {}).get('kind') != 'rerun':
            self.timing_sensitive_rerun(commit, cr, k, out, sampler, res)
        res['seconds'] = round(time.monotonic() - t, 1)
        write_json(out / 'FLOOR.json', res)
        return res

    def timing_sensitive_rerun(self, commit, cr, k, out, sampler, res):
        """v3-42 (review items 154, 155): when a counted case of a timing-sensitive file (protocol functionalFloor
        .hiddenTests.timingSensitive.files; only step-09/settings-are-read-through-a-60-second-cache.test.ts) is not
        passed, that file alone runs once more on the same snapshot (floor/timing-rerun/, no coverage, fresh database);
        a case fails only when it failed in both runs. The rerun is floor machine time (FLOOR.json seconds), never
        subject time and never a round. res['timingSensitive'] = {reruns, files: [...]}. Same in every arm."""
        cfg = timing_sensitive_cfg(self.protocol, cr['chain'])
        rec = {'reruns': 0, 'files': []}
        res['timingSensitive'] = rec
        if not cfg or not isinstance(res.get('hidden'), dict) or not res['hidden'].get('ran', res.get('status') == 'ran'):
            return rec
        ref = self.refs[cr['chain']][k]
        present = {'%s/%s' % (Path(h).parent.name, Path(h).name) for h in ref['hidden']}
        for f in cfg['files']:
            if f not in present or not timing_sensitive_failing(res['hidden'], f):
                continue
            t = time.monotonic()
            sub = out / 'timing-rerun' / Path(f).stem
            self.event('timing_sensitive_rerun', chainRun=cr['id'], step=k, file=f, subjectEvent=False)
            fr = self.floor(commit, cr, k, sub, sampler=sampler, coverage=None, only=[f], timing=False)
            merged_h, r = apply_timing_rerun(res['hidden'], fr.get('hidden') if fr.get('status') == 'ran' else None, f,
                                             self.protocol['functionalFloor']['hiddenTests']['noReport']['feedbackLine'])
            if r is None:  # the rerun container failed: the first run stands (recorded)
                r = {'file': f, 'reruns': 1, 'rerunStatus': fr.get('status'), 'firstFailing':
                     [c.get('fullName') for c in timing_sensitive_failing(res['hidden'], f)], 'rescued': [],
                     'note': 'rerun did not run its tests; first run stands', 'subjectEvent': False}
            else:
                res['hidden'] = merged_h
            r['seconds'] = round(time.monotonic() - t, 1)
            r['record'] = str(sub / 'FLOOR.json')
            rec['reruns'] += 1
            rec['files'].append(r)
        return rec

    def coverage_file(self, d, out, inner, cr, k, commit, coverage, cfg, tools, ref, res):
        """v3-36: <out>/coverage-step.json (coverage-step/1, snapshot kind 'subject') from the container's
        coverage-map.json; the record for FLOOR.json. No file -> {'file': None, 'reason'} (the block table then reads
        covered null)."""
        rec = {'kind': coverage.get('kind'), 'round': coverage.get('round'),
               'container': (inner or {}).get('coverage'),
               'hiddenCoverage': ((inner or {}).get('hidden') or {}).get('coverage')}
        m_path = d / 'coverage-map.json'
        if 'coverage' not in cfg or not m_path.is_file():
            return {**rec, 'file': None, 'reason': 'no hidden tests run' if 'coverage' not in cfg else 'no coverage-map.json'}
        m = json.loads(m_path.read_text())
        h = (inner or {}).get('hidden') or {}
        tests = {'steps': list(range(1, k + 1)), 'stepsWithTests': ref.get('hiddenSteps'),
                 'files': {n: s for n, s in (ref.get('hiddenSha256') or {}).items() if n.endswith('.test.ts')},
                 'passed': h.get('passed'), 'failed': h.get('failed'),
                 'startupRetries': (res.get('startupRetries') or {}).get('count')}
        ccfg = self.protocol['chains'][cr['chain']].get('coverage') or {}
        tool = {'name': 'V8 coverage: NODE_V8_COVERAGE for every server child + jest --coverageProvider=v8 for the jest '
                        'process; joined by hidden-tests/tools/cov_map.mjs (run by the pipeline floor, v3-36)',
                'command': jest_command_with_coverage(cfg['hidden']),
                'version': {n: tools['files'].get(n) for n in ccfg.get('mapper') or []},
                'floorEntrySha256': sha256_file(PIPE / 'floor_entry.py'),
                'format': ccfg.get('format'), 'formatSha256': ccfg.get('formatSha256')}
        snap = {'kind': 'subject', 'ref': None, 'sha': commit, 'chain': cr['chain'], 'arm': cr['arm'],
                'round': coverage.get('round'), 'chainRun': cr['id'], 'coverageRun': coverage.get('kind')}
        cf = res['coverageFiles'] = coverage_file_counts(res.pop('serverStartRecords', None) or [], m.get('diagnostics'),
                                                          self.protocol)
        run = {'coverageFilesExpected': cf.get('expected'), 'coverageFilesReceived': cf.get('received'),
               # v3-39: a missing server coverage file makes some hits 0 unreliable (marked, not silent)
               'coverageFilesMissing': cf.get('missing'), 'coverageFilesComplete': cf.get('complete'),
               'mapSeconds': (((inner or {}).get('coverage') or {}).get('map') or {}).get('seconds'),
               'jestSeconds': h.get('seconds'), 'v8Files': ((inner or {}).get('coverage') or {}).get('v8Files'),
               'v8Kept': None, 'record': str(out)}
        doc = coverage_step_doc(m, k, snap, tests, tool, run)
        name = 'coverage-step.json'
        write_json(out / name, doc)
        return {**rec, 'file': name, 'sha256': sha256_file(out / name), 'functions': len(doc['functions']),
                'covered': sum(1 for f in doc['functions'] if f.get('hits')), 'unmatched': len(doc['unmatched'])}

    # -- heavy work of one round (runs inside the global heavy gate)
    def coverage_on(self, cr):
        """v3-36: chains.<c>.coverage.round1 (W1)."""
        return bool((self.protocol['chains'][cr['chain']].get('coverage') or {}).get('round1'))

    def floor_with_coverage(self, commit, cr, k, rd, r, sampler, snap_dir, step_dir, cdir, env):
        """v3-36 (COVERAGE_FORMAT v3 section 4; review items 99, 147): coverage chains run the floor before the
        checker. Round 1: the floor runs with coverage. Every round: analyze.mjs (step) reads the step's round-1
        coverage file through CHAIN7_COVERAGE (repair rounds have no coverage of their own). Round 1, jitter rule:
        when a block-table candidate has covered false (hits 0), the cumulative tests run once more with coverage
        (floor/coverage-rerun/, results not counted), the two files are joined (floor/coverage-union.json, hits = max,
        timingDependent), and analyze.mjs (step) runs again on the union before the selector and the feedback; the
        first report stays as checker/step-before-rerun.json. Same in every arm. Returns (fl, ck_step, ck_cum,
        floor seconds incl. the rerun, coverage record for ROUND.json)."""
        t0 = time.monotonic()
        fl = self.floor(commit, cr, k, rd / 'floor', sampler=sampler,
                        coverage={'round': r, 'kind': 'round1'} if r == 1 else None)
        floor_s = time.monotonic() - t0
        cov = ((rd / 'floor' / 'coverage-step.json') if (rd / 'floor' / 'coverage-step.json').is_file() else None) \
            if r == 1 else round1_coverage_file(rd, r)
        env_step = {**env, **({'CHAIN7_COVERAGE': str(cov)} if cov else {})}
        rec = {'blockTableCoverage': str(cov.relative_to(self.out)) if cov else None,
               'blockTableCoverageSha256': sha256_file(cov) if cov else None,
               'from': None if cov is None else ('this round' if r == 1 else 'round 1 of this step'),
               'roundCoverage': (fl.get('coverage') or None) if r == 1 else None,
               'rerun': None}
        ck_step = self.checker(snap_dir, step_dir, cdir / 'step.json', env=env_step)
        ck_cum = None
        if r == 1 and cov is not None and ck_step['ok']:
            trig = jitter_trigger(json.loads((cdir / 'step.json').read_text()))
            rr = {'triggered': bool(trig), 'triggerIds': trig, 'rule': 'review item 147', 'seconds': 0.0}
            if trig:
                t1 = time.monotonic()
                self.event('coverage_rerun', chainRun=cr['id'], step=k, round=r, triggerIds=trig[:50])
                fr = self.floor(commit, cr, k, rd / 'floor' / 'coverage-rerun', sampler=sampler,
                                coverage={'round': r, 'kind': 'rerun'})
                first = json.loads(cov.read_text())
                second_p = rd / 'floor' / 'coverage-rerun' / 'coverage-step.json'
                rr.update(floorStatus=fr.get('status'), countedInFloor=False,
                          rerunHidden={x: (fr.get('hidden') or {}).get(x) for x in ('passed', 'failed', 'total')})
                if second_p.is_file():
                    u = coverage_union(first, json.loads(second_p.read_text()))
                    up = rd / 'floor' / 'coverage-union.json'
                    write_json(up, u)
                    shutil.copy(cdir / 'step.json', cdir / 'step-before-rerun.json')
                    if (cdir / ROUND_REGISTRY_FILE).is_file():  # v3-38: the union analysis writes the round registry again
                        shutil.copy(cdir / ROUND_REGISTRY_FILE, cdir / 'block-registry-before-rerun.json')
                    env_step = {**env, 'CHAIN7_COVERAGE': str(up)}
                    ck_first = ck_step
                    ck_step = self.checker(snap_dir, step_dir, cdir / 'step.json', env=env_step)
                    still = jitter_trigger(json.loads((cdir / 'step.json').read_text())) if ck_step['ok'] else None
                    by_id = {f['id']: f for f in u['functions']}
                    rr.update(unionWritten=True, union=str(up.relative_to(self.out)), unionSha256=sha256_file(up),
                              timingDependent=u['union']['timingDependent'],
                              timingDependentCandidates=sorted(i for i in trig if (by_id.get(i) or {}).get('timingDependent')),
                              stillUncovered=still, checkerFirstRun=ck_first)
                    rec.update(blockTableCoverage=rr['union'], blockTableCoverageSha256=rr['unionSha256'],
                               **{'from': 'this round, union of two runs'})
                else:
                    rr.update(unionWritten=False, reason='rerun wrote no coverage file (%s)' % fr.get('status'))
                el = time.monotonic() - t1
                rr['seconds'] = round(el, 1)
                floor_s += el
                write_json(rd / 'floor' / 'COVERAGE_RERUN.json', rr)
            rec['rerun'] = rr
        return fl, ck_step, ck_cum, floor_s, rec

    def gate_step_record(self):
        """v4-2: START.json / STEP.json gateV8 of a gated chain-run: the gate files now, and whether they equal the
        run's (RUN.json gateV8)."""
        files = {label: sha256_file(f) if f.is_file() else None for label, f in gate_files(self.protocol)}
        return {'script': self.gate_rec['script'], 'files': files, 'sameAsRun': files == self.gate_rec['files']}

    def mount_owner_round(self, cr, k, r, rd, ws, runtime, task_files):
        """v4-2 (review item 262 point 5): protocol workspace.mountOwnerCheck before the round prompt (the subject image,
        the subject's /work, /runtime and material mounts in a probe container). Writes <round>/MOUNT_OWNER.json; not
        equal after one retry -> MountOwnerError (infrastructure event, the chain-run stops). None when off."""
        cfg = self.mount_owner
        if not cfg.get('enabled'):
            return None
        rd.mkdir(parents=True, exist_ok=True)
        img = subject_image_id()

        def on_retry(rec):
            self.event('mount_owner_retry', chainRun=cr['id'], step=k, round=r, infrastructure=True, subjectEvent=False,
                       problems=rec['attempts'][-1]['problems'][:10])
        try:
            rec = mount_owner_check(cfg, lambda: mount_owner_probe(ws, runtime, task_files, img, self.label_args), on_retry)
        except MountOwnerError as e:
            write_json(rd / 'MOUNT_OWNER.json', e.record)
            self.event('mount_owner_mismatch', chainRun=cr['id'], step=k, round=r, infrastructure=True, subjectEvent=False,
                       problems=(e.record or {}).get('attempts', [{}])[-1].get('problems', [])[:10])
            raise
        write_json(rd / 'MOUNT_OWNER.json', rec)
        return rec

    def gate_round(self, cr, k, r, rd, cdir, step_dir, snap_dir, commit):
        """v4-2 (main 2.10): the checker-v8 gate of one round of a gated arm, after analyze.mjs (step) wrote
        checker/step.json. Gate files re-checked against the run record; the start's identity table (S1 =
        DEBT_BASELINE_v2, S0 = the empty table) re-checked by sha256; output checker/gate-v8.json (+ gate-v8.txt);
        the text guarded on its own (guard_subject_text with the start entry's terms) before it can enter a prompt.
        Returns the record that goes into feedback.json and ROUND.json (text included; the caller drops it)."""
        now = self.gate_step_record()
        if not now['sameAsRun']:
            changed = sorted(f for f, v in now['files'].items() if v != self.gate_rec['files'].get(f))
            raise GateInfraError('gate files changed since the run started (%s step %d round %d): %s'
                                 % (cr['id'], k, r, ', '.join(changed)))
        tab = self.debt_tables[cr['start']]
        if sha256_file(tab['path']) != tab['sha256']:
            raise GateInfraError('gate identity table %s changed during the run' % tab['path'])
        out_json, out_text = cdir / 'gate-v8.json', cdir / 'gate-v8.txt'
        res, secs = run_gate(self.protocol, cr['arm'], step_dir, snap_dir, cdir / 'step.json', None, tab['path'],
                             out_json, out_text)
        # v4-3 (review item 265 point 2): one term list for S0 and S1; a term the snapshot has is counted, not refused
        g_terms, g_scope = gate_text_guard(self.protocol)
        try:
            guard = guard_gate_text('gate text %s step %d round %d' % (cr['id'], k, r), res['text'], g_terms, snap_dir,
                                    g_scope, gate_forbidden=[h['word'] for h in res.get('forbiddenHits') or []])
        except GateTextBlocked as e:
            write_json(cdir / 'gate-text-guard.json', {**(e.record or {}), 'result': 'blocked'})
            self.event('gate_text_blocked', chainRun=cr['id'], step=k, round=r, blocked=(e.record or {}).get('blocked'),
                       infrastructure=True, subjectEvent=False)
            raise
        write_json(cdir / 'gate-text-guard.json', {**guard, 'result': 'counted' if guard['counted'] else 'clean'})
        if guard['counted']:
            self.event('gate_text_term_counted', chainRun=cr['id'], step=k, round=r, counted=guard['counted'])
        counts = dict(res.get('counts') or {})
        ids = gate_identities(res)
        presc = res.get('prescription')
        return {'text': res['text'], 'arm': cr['arm'], 'switches': res.get('switches'),
                'output': str(out_json.relative_to(self.out)), 'outputSha256': sha256_file(out_json),
                'textFile': str(out_text.relative_to(self.out)), 'textSha256': hashlib.sha256(res['text'].encode()).hexdigest(),
                'gateV8Sha256': res.get('gateV8Sha256'), 'wordingSha256': res.get('wordingSha256'),
                'candidatesSha256': res.get('candidatesSha256'),
                'debtTable': {'code': cr['start'], 'path': tab['pathRel'], 'sha256': tab['sha256'], 'entries': tab['entries']},
                'diff': 'gate_v8 diffNoIndex: git diff --no-index -U0 --find-renames <step start export>/server/src '
                        '<round snapshot export>/server/src',
                'counts': counts, **{f: counts.get(f) for f in GATE_COUNT_FIELDS},
                'namedDependencyIdentities': ids, 'namedDependencyIdentityCount': len(ids),
                'debtVanishedList': res.get('debtVanished'),
                'prescription': None if not presc else {'reference': presc.get('reference'), 'anchorFile': presc.get('anchorFile'),
                                                        'anchorDir': presc.get('anchorDir'),
                                                        'sameDirectory': presc.get('sameDirectory'),
                                                        'eligibleCandidates': presc.get('eligibleCandidates')},
                'stepNewCounts': res.get('stepNewCounts'), 'guard': guard, 'seconds': secs}

    # checker (analyze.mjs + gate_v8.mjs) takes the slot lock, only when a heavy lock is given. One place; taking it out
    # = make these two methods return at once (and drop rec lockWaitSeconds), then rerun S3 / S4.
    def naming_lock_acquire(self, cr, k):
        if self.heavy_lock is None:
            return None
        return self.heavy_acquire('stepStartNaming', chainRun=cr['id'], step=k, round=0)

    def naming_lock_release(self):
        if self.heavy_lock is None:
            return
        self.heavy.release()

    def step_start_naming(self, cr, k, sd, start, base):
        """v8 (pilot-naming): the step-start naming of step k. checker-v7 analyze.mjs on (step start export, naming
        base export) -> step-<k>/naming/analyze.json (computed here, not taken from the previous step's cum.json);
        checker-v8 gate_v8.mjs with naming_switches on (--start base, --now step start, --report analyze.json, --debt
        the start's identity table) -> naming/gate-v8.json, gate-v8.txt; gate files and identity table re-checked
        first; the text guarded by guard_gate_text (snapshot = the step start export) -> naming/gate-text-guard.json;
        the prompt part (namingHead + newline + text) -> naming/prompt-part.txt. Returns {'text', 'record'}."""
        P = self.protocol
        nd = sd / 'naming'
        nd.mkdir()
        step_dir = self.export(start)
        now = self.gate_step_record()
        if not now['sameAsRun']:
            changed = sorted(f for f, v in now['files'].items() if v != self.gate_rec['files'].get(f))
            raise GateInfraError('gate files changed since the run started (%s step %d naming): %s'
                                 % (cr['id'], k, ', '.join(changed)))
        tab = self.debt_tables[cr['start']]
        if sha256_file(tab['path']) != tab['sha256']:
            raise GateInfraError('gate identity table %s changed during the run' % tab['path'])
        base_dir = self.export(base)
        naming_lock_wait = self.naming_lock_acquire(cr, k)  # v10 (owner 2026-11-11 15:15Z): no-op without a lock
        try:
            ck = self.checker(step_dir, base_dir, nd / 'analyze.json')
            if not ck['ok']:
                raise CheckerInfraError('checker-v7 analyze.mjs failed on the step-start naming of %s step %d (exit %s): %s'
                                        % (cr['id'], k, ck['exit'], ck['stderr'][-1500:]))
            res, secs = run_gate(P, cr['arm'], base_dir, step_dir, nd / 'analyze.json', None, tab['path'],
                                 nd / 'gate-v8.json', nd / 'gate-v8.txt', switches=naming_switches(P))
        finally:
            self.naming_lock_release()
        g_terms, g_scope = gate_text_guard(P)
        try:
            guard = guard_gate_text('step-start naming %s step %d' % (cr['id'], k), res['text'], g_terms, step_dir,
                                    g_scope, gate_forbidden=[h['word'] for h in res.get('forbiddenHits') or []])
        except GateTextBlocked as e:
            write_json(nd / 'gate-text-guard.json', {**(e.record or {}), 'result': 'blocked'})
            self.event('gate_text_blocked', chainRun=cr['id'], step=k, round=0, where='stepStartNaming',
                       blocked=(e.record or {}).get('blocked'), infrastructure=True, subjectEvent=False)
            raise
        write_json(nd / 'gate-text-guard.json', {**guard, 'result': 'counted' if guard['counted'] else 'clean'})
        if guard['counted']:
            self.event('gate_text_term_counted', chainRun=cr['id'], step=k, round=0, where='stepStartNaming',
                       counted=guard['counted'])
        part = P['prompts']['namingHead'] + '\n' + res['text']
        (nd / 'prompt-part.txt').write_text(part)
        counts = dict(res.get('counts') or {})
        rec = {'base': base, 'baseIsChainStart': base == self.chain_start(cr), 'stepStart': start,
               'analyze': {'file': str((nd / 'analyze.json').relative_to(self.out)), 'sha256': sha256_file(nd / 'analyze.json'),
                           'seconds': ck.get('seconds'), 'findings': len(json.loads((nd / 'analyze.json').read_text())['findings'])},
               'gate': {'file': str((nd / 'gate-v8.json').relative_to(self.out)), 'sha256': sha256_file(nd / 'gate-v8.json'),
                        'switches': res.get('switches'), 'seconds': secs, 'gateV8Sha256': res.get('gateV8Sha256'),
                        'wordingSha256': res.get('wordingSha256')},
               'debtTable': {'code': cr['start'], 'path': tab['pathRel'], 'sha256': tab['sha256'], 'entries': tab['entries']},
               'guard': {'file': str((nd / 'gate-text-guard.json').relative_to(self.out)),
                         'result': 'counted' if guard['counted'] else 'clean', 'counted': guard['counted']},
               'promptPart': {'file': str((nd / 'prompt-part.txt').relative_to(self.out)),
                              'sha256': hashlib.sha256(part.encode()).hexdigest()},
               'textSha256': hashlib.sha256(res['text'].encode()).hexdigest(),
               'lines': len(res['text'].splitlines()), 'chars': len(res['text']),
               'noViolations': not (res.get('items') or []),
               'named': counts.get('named'), 'namedByKind': naming_counts(res),
               'counts': counts, 'namedDependencyIdentities': gate_identities(res)}
        if self.heavy_lock is not None:  # v10: only with a heavy lock
            rec['lockWaitSeconds'] = naming_lock_wait
        self.event('step_start_naming', chainRun=cr['id'], step=k, named=counts.get('named'), lines=rec['lines'],
                   baseIsChainStart=rec['baseIsChainStart'])
        return {'text': res['text'], 'record': rec}

    def heavy_work(self, snap_dir, step_dir, start_dir, rd, commit, cr, k, sampler, r=1):
        """5.1 (v3-21): checker-v7 every round, every arm: analyze.mjs (step, cum; CHAIN7_CONTRACT_NAMES = this
        step's contract names when the chain has a list), selector_v7.mjs on step.json -> checker/SELECTION.json,
        feedback_v7.mjs repair output of all three arms -> checker/feedback-<arm>-repair.json. feedback.txt = the A2
        repair text (sent only to A2, next round). A failure of analyze (step), selector or feedback_v7 raises (the
        chain-run fails, same for every arm; v6 sent an empty feedback instead). checker-off (dry-run control only,
        v3-24): nothing of this runs; the hidden tests run as usual."""
        cdir = rd / 'checker'
        if self.opts.get('checkerOff'):
            write_json(rd / 'feedback.json', {'checkerOff': True, 'note': 'dry-run checker-off control (v3-24): '
                                              'analyze, selector and feedback_v7 not run'})
            (rd / 'feedback.txt').write_text('')
            t_floor = time.monotonic()
            fl = self.floor(commit, cr, k, rd / 'floor', sampler=sampler,
                            coverage={'round': r, 'kind': 'round1'} if self.coverage_on(cr) and r == 1 else None)
            off = {'ok': None, 'exit': None, 'seconds': 0.0, 'stderr': '', 'off': True}
            return off, dict(off), None, None, None, '', None, t_floor, fl
        # 5.1: the checker files are re-checked before every round's checker work too (not only at step start);
        # another agent editing checker-v7 during a run must stop the chain-run, not mix two versions
        now_ck = self.checker_step_record()
        if not now_ck['sameAsRun']:
            changed = sorted(f for f, v in now_ck['files'].items() if v != self.checker_rec['files'].get(f))
            raise CheckerInfraError('checker files or graph changed since the run started (%s step %d round dir %s): %s'
                               % (cr['id'], k, rd.name, ', '.join(changed) or 'graph'))
        env, cn_rec = {}, None
        lst = (self.contracts or {}).get(cr['chain'])
        if lst is not None:
            cn = cdir / 'contract-names.json'
            cdir.mkdir(exist_ok=True)
            k_names = ref_contract_step(self.refs[cr['chain']][k], k)
            cn.write_text(json.dumps(contract_names_mod.step_file(lst['list'], k_names), ensure_ascii=False) + '\n')
            env['CHAIN7_CONTRACT_NAMES'] = str(cn)
            cn_rec = {'list': lst['path'], 'listSha256': lst['sha256'], 'contractStep': k_names,
                      'file': str(cn.relative_to(self.out)), 'sha256': sha256_file(cn)}
        # v3-38 (5.2b): block-table cross-step registry, step analysis only (not cum): IN = the previous step's
        # BLOCK_REGISTRY.json (missing at k >= 2 stops the step), OUT = this round's checker/block-registry.json
        cdir.mkdir(exist_ok=True)
        reg_in = previous_registry(rd.parent.parent, k)
        reg_out = cdir / ROUND_REGISTRY_FILE
        step_env = {**env, CHAIN7_REGISTRY_OUT: str(reg_out), **({CHAIN7_REGISTRY_IN: str(reg_in)} if reg_in else {})}
        reg_in_sha = sha256_file(reg_in) if reg_in else None
        cov_chain = self.coverage_on(cr)
        if cov_chain:  # v3-36: floor (round 1 with coverage) before the checker, jitter rerun before the feedback
            fl, ck_step, _, floor_s, cov_rec = self.floor_with_coverage(commit, cr, k, rd, r, sampler, snap_dir,
                                                                        step_dir, cdir, step_env)
            fl['coverageUse'] = cov_rec
            fl['secondsWithCoverageRerun'] = round(floor_s, 1)
        else:
            ck_step = self.checker(snap_dir, step_dir, cdir / 'step.json', env=step_env)
        ck_cum = self.checker(snap_dir, start_dir, cdir / 'cum.json', env=env)
        if not ck_step['ok']:
            raise CheckerInfraError('checker-v7 analyze.mjs failed on %s step %d (exit %s): %s'
                               % (cr['id'], k, ck_step['exit'], ck_step['stderr'][-1500:]))
        reg_rec = round_registry_record(reg_in, reg_in_sha, reg_out, k, self.out)
        rep = json.loads((cdir / 'step.json').read_text())
        findings = len(rep['findings'])
        unknown = len({(u['source'], u['line']) for u in rep['unknown']})
        timers = rep['measurements']['new_timers']
        seed = selector_seed(self.protocol)
        t_sel = time.monotonic()
        sel = sh(['/opt/homebrew/bin/timeout', '100', 'node', str(selector_script(self.protocol)), str(cdir / 'step.json'),
                  str(cdir / 'SELECTION.json'), str(seed)], env=BASE_ENV, check=False, timeout=110)
        if sel.returncode != 0:
            raise CheckerInfraError('selector_v7 failed (%s step %d, exit %s): %s' % (cr['id'], k, sel.returncode, sel.stderr[-1500:]))
        sel_seconds = round(time.monotonic() - t_sel, 2)
        t_fb = time.monotonic()
        per_arm = {}
        for arm in V7_ARMS:  # v4-2: feedback_v7 knows A0, A1, A2 (stored for the record in every arm)
            out = cdir / ('feedback-%s-repair.json' % arm)
            fb = sh(['/opt/homebrew/bin/timeout', '100', 'node', str(feedback_script(self.protocol)), str(cdir / 'step.json'),
                     str(cdir / 'SELECTION.json'), arm, 'repair', str(out)], env=BASE_ENV, check=False, timeout=110)
            if fb.returncode != 0:
                raise CheckerInfraError('feedback_v7 %s repair failed (%s step %d, exit %s): %s'
                                   % (arm, cr['id'], k, fb.returncode, fb.stderr[-1500:]))
            res = json.loads(out.read_text())
            if res['text'] != fb.stdout:
                raise CheckerInfraError('feedback_v7 stdout differs from its OUT_JSON text (%s)' % out)
            if arm != 'A2' and res['text'] != '':
                raise CheckerInfraError('feedback_v7 %s repair text is not empty' % arm)
            per_arm[arm] = res
        fb_seconds = round(time.monotonic() - t_fb, 2)
        a2 = per_arm['A2']
        feedback = a2['text']
        # A0 does not run the gate (its records are unchanged from v4-1)
        gate_meta = None
        if cr['arm'] in GATED_ARMS:
            gate_meta = self.gate_round(cr, k, r, rd, cdir, step_dir, snap_dir, commit)
            feedback = gate_meta['text']
        selection = json.loads((cdir / 'SELECTION.json').read_text())
        hits = (rep.get('repoReuseAdapted') or {}).get('details') or []
        counts = dict(a2.get('counts') or {})
        conv_lines = [x for x in feedback.splitlines() if x.startswith(CONVENTION_ID + '\t')]
        meta = {'script': str(feedback_script(self.protocol)), 'scriptSha256': sha256_file(feedback_script(self.protocol)),
                'selector': str(selector_script(self.protocol)), 'selectorSha256': sha256_file(selector_script(self.protocol)),
                'seed': str(seed), 'seedSha256': sha256_file(seed),
                'selection': {'file': str((cdir / 'SELECTION.json').relative_to(self.out)),
                              'sha256': sha256_file(cdir / 'SELECTION.json'), 'counts': selection.get('counts')},
                'contractNames': cn_rec,
                'perArm': {arm: {'file': 'checker/feedback-%s-repair.json' % arm,
                                 'textSha256': hashlib.sha256(per_arm[arm]['text'].encode()).hexdigest(),
                                 'items': (per_arm[arm].get('counts') or {}).get('items', 0),
                                 'note': per_arm[arm].get('note')} for arm in V7_ARMS},
                'switches': a2.get('switches'), 'wordingStatus': a2.get('wordingStatus'),
                # every count of the A2 repair output, all arms (review item 122 point 2)
                # counts is copied whole from feedback_v7 (no closed list): fields added later by the checker, e.g.
                # collateralSuppressedNonHeldOut (agent 9, 4.8), are recorded without a pipeline change
                'counts': counts, 'countFields': sorted(counts),
                # v4-2: the stop items of the arm: gate named lines (gated arms), else the feedback_v7 A2 count (v3)
                'stopItems': gate_meta['counts']['named'] if gate_meta else a2_stop_items(counts),
                'stopItemsSource': 'gate_v8' if gate_meta else 'feedback_v7',
                'feedbackV7A2StopItems': a2_stop_items(counts),
                'gateV8': None if gate_meta is None else {x: v for x, v in gate_meta.items() if x != 'text'},
                'collateralSuppressedNonHeldOut': counts.get('collateralSuppressedNonHeldOut'),
                'suppressedRuleFindingsHeldOut': counts.get('suppressedRuleFindingsHeldOut'),
                'partiallyMergedRuleFindings': counts.get('partiallyMergedRuleFindings'),
                'mergedRuleFindingsIntoDecisionPoints': counts.get('mergedRuleFindingsIntoDecisionPoints'),
                'heldOutDecisionPointsFailing': counts.get('heldOutDecisionPointsFailing'),
                'heldOutBlockCandidates': counts.get('heldOutBlockCandidates'),
                # feedback_v7 561b2897 has no such counter: repoReuse is never sent (review item 121), so nothing
                # is skipped; the descriptive f-gone count of the report is next to it
                'repoReuseSkippedFGone': counts.get('repoReuseSkippedFGone'),
                'repoReuseSkippedFGoneNote': None if 'repoReuseSkippedFGone' in counts else
                'not produced by feedback_v7 (repoReuse is never sent, review item 121); see repoReuseAdapted',
                'repoReuseAdapted': {'matches': len(hits), 'fGone': sum(1 for h in hits if (h.get('f') or {}).get('stillPresent') is False),
                                     'selection': (selection.get('counts') or {}).get('repoReuse')},
                'conventionsLines': len(conv_lines), 'conventionsOver40': len(conv_lines) > 40,
                'legacySection': False,
                # 5.4 (v3-26): machine time of the selector and of the three feedback_v7 runs (wall seconds)
                'seconds': {'selector': sel_seconds, 'feedbackV7': fb_seconds,
                            **({'gateV8': gate_meta['seconds']} if gate_meta else {})},
                # v3-38 (5.2b): registry read and written by this round's step analysis
                'blockRegistry': reg_rec}
        write_json(rd / 'feedback.json', meta)
        (rd / 'feedback.txt').write_text(feedback)
        cum_findings = len(json.loads((cdir / 'cum.json').read_text())['findings']) if ck_cum['ok'] else None
        if cov_chain:  # v3-36: the floor ran first; t_floor = now minus floor machine time (rerun included)
            return ck_step, ck_cum, findings, unknown, timers, feedback, cum_findings, time.monotonic() - floor_s, fl
        t_floor = time.monotonic()
        fl = self.floor(commit, cr, k, rd / 'floor', sampler=sampler)
        return ck_step, ck_cum, findings, unknown, timers, feedback, cum_findings, t_floor, fl

    # -- v3 draft: livepage (arm B only, once per step)
    def livepage_compute(self, d, start, step_dir, start_dir, label):
        """Computes the livepage of commit `start` into the new folder d: start-cum.json (checker on
        the start tree against the chain start, CHAIN7_SKIP_CLONES=1: only repositories.classes is
        read), LIVEPAGE.md and LIVEPAGE.json (generator), ARCHITECTURE.md = run rules page + blank
        line + livepage. Returns (material path, record, generator JSON). Any failure raises."""
        lp = livepage_cfg(self.protocol)
        d.mkdir(parents=True)
        t = time.monotonic()
        ck = self.checker(step_dir, start_dir, d / 'start-cum.json', env={'CHAIN7_SKIP_CLONES': '1'})
        if not ck['ok']:
            raise RuntimeError('livepage: start checker failed (%s): %s' % (label, ck['stderr'][-1500:]))
        gen = paths.resolve(lp['generator'])
        r = sh(['/opt/homebrew/bin/timeout', '100', 'node', str(gen), '--git-dir', str(self.repo), '--commit', start,
                '--cum', str(d / 'start-cum.json'), '--out-md', str(d / 'LIVEPAGE.md'),
                '--out-json', str(d / 'LIVEPAGE.json')], env=BASE_ENV, check=False, timeout=110)
        if r.returncode != 0:
            raise RuntimeError('livepage: generator failed (%s, exit %s): %s' % (label, r.returncode, r.stderr[-1500:]))
        rules_page = self.out / 'materials' / 'ARCHITECTURE.md'
        mat = d / 'ARCHITECTURE.md'
        mat.write_text(rules_page.read_text().rstrip('\n') + '\n\n' + (d / 'LIVEPAGE.md').read_text())
        info = json.loads((d / 'LIVEPAGE.json').read_text())
        rec = {'start': start, 'generator': str(gen), 'generatorSha256': sha256_file(gen),
               'rulesPageSha256': sha256_file(rules_page),
               'startCumSha256': sha256_file(d / 'start-cum.json'), 'livepageSha256': sha256_file(d / 'LIVEPAGE.md'),
               'materialSha256': sha256_file(mat), 'counts': info.get('counts'),
               'checkerSeconds': ck['seconds'], 'seconds': round(time.monotonic() - t, 1)}
        return mat, rec, info

    def livepage(self, cr, k, sd, start, step_dir, start_dir):
        """Builds <step>/livepage/ARCHITECTURE.md = run rules page + blank line + livepage of the
        step start, and returns (path, record). Called once per step before round 1; every round of
        the step mounts the same file (start is fixed within a step). Any failure raises: a B step
        without its livepage would not be the B treatment. A step folder that already holds a
        livepage (a later process re-entering the step) never reuses the stored bytes unchecked:
        livepage_recheck recomputes and requires byte identity (review 10-26 livepage point 4)."""
        if cr['arm'] != 'B':
            raise RuntimeError('livepage is arm B only')
        d = sd / 'livepage'
        if (d / 'LIVEPAGE.md').exists():
            self.livepage_recheck(cr['id'], k, sd)
            return d / 'ARCHITECTURE.md', json.loads((d / 'LIVEPAGE_RECORD.json').read_text())
        mat, rec, info = self.livepage_compute(d, start, step_dir, start_dir, '%s step %d' % (cr['id'], k))
        write_json(d / 'LIVEPAGE_RECORD.json', rec)
        self.event('livepage', chainRun=cr['id'], step=k, materialSha256=rec['materialSha256'],
                   functions=(info.get('counts') or {}).get('functions'), seconds=rec['seconds'])
        return mat, rec

    def livepage_recheck(self, cr_id, k, sd):
        """Continue (review 10-26 livepage point 4): recompute the stored livepage of step folder sd
        from its START.json (start, chainStart) in a new folder under <run>/livepage-recheck/ (the
        stored files are not touched) and compare bytes of LIVEPAGE.md (the livepage) and
        ARCHITECTURE.md (the mounted material). Same -> event livepage_resume_same (recomputed on resume, same).
        Different -> event livepage_resume_mismatch and RuntimeError; the caller stops this
        chain-run and reports the error."""
        d = sd / 'livepage'
        S = json.loads((sd / 'START.json').read_text())
        rd = self.out / 'livepage-recheck' / ('%s-step-%d-%s' % (cr_id, k, uuid.uuid4().hex[:6]))
        label = '%s step %d recheck' % (cr_id, k)
        mat, rec, info = self.livepage_compute(rd, S['start'], self.export(S['start']), self.export(S['chainStart']), label)
        names = ('LIVEPAGE.md', 'ARCHITECTURE.md')
        differs = [n for n in names if (rd / n).read_bytes() != (d / n).read_bytes()]
        res = {'chainRun': cr_id, 'step': k, 'start': S['start'], 'chainStart': S['chainStart'], 'checkedAt': utcnow(),
               'storedFolder': str(d.relative_to(self.out)), 'recomputedFolder': str(rd.relative_to(self.out)),
               'stored': {n: sha256_file(d / n) for n in names}, 'recomputed': {n: sha256_file(rd / n) for n in names},
               'same': not differs, 'differs': differs, 'generatorSha256': rec['generatorSha256']}
        write_json(rd / 'RECHECK.json', res)
        if differs:
            self.event('livepage_resume_mismatch', chainRun=cr_id, step=k, differs=differs,
                       recheck=res['recomputedFolder'])
            raise RuntimeError('livepage: recomputed livepage differs from the stored one (%s: %s; see %s)'
                               % (label, ', '.join(differs), res['recomputedFolder']))
        self.event('livepage_resume_same', chainRun=cr_id, step=k, note='recomputed on resume, same',
                   livepageSha256=res['stored']['LIVEPAGE.md'], recheck=res['recomputedFolder'])
        return res

    def livepage_resume_checks(self):
        """Continue: every stored livepage of the run (all arm-B chain-runs, any status) is
        recomputed and compared (livepage_recheck). Returns {chainRun: error} for the chain-runs
        whose recompute differs or fails; the first failing step stops the checks of that chain-run."""
        errors, checked = {}, 0
        for cr in self.chain_runs:
            if cr['arm'] != 'B' or not (self.out / cr['id']).is_dir():
                continue
            sds = sorted((p for p in (self.out / cr['id']).glob('step-*') if (p / 'livepage' / 'LIVEPAGE.md').exists()),
                         key=lambda p: int(p.name.split('-')[1]))
            for sd in sds:
                checked += 1
                try:
                    self.livepage_recheck(cr['id'], int(sd.name.split('-')[1]), sd)
                except Exception as e:
                    errors[cr['id']] = type(e).__name__ + ': ' + str(e)
                    break
        return errors, checked

    # -- v3-43 (review item 158): recovery after a fix (protocol.json recovery)
    def recovery_recompute(self, cr, ocrd, last_step, protocol_then, old_run, base_name='recompute'):
        """Recompute floor and checker feedback offline on every round snapshot of steps 1..last_step of the stored
        chain-run (ocrd), in <run>/recovery/recompute/<chain-run>/ (same layout as a chain-run, so round-1 coverage
        and the block registry are read as in the run). Returns (sent, recomputed, rows): sent = what followed each
        round then (recovery_sent_entry), recomputed = what the fixed pipeline would send (round_outcome +
        recovery_next_sent), plus each step's carried registry. Never calls the subject."""
        # v3-45 (review item 163 Q3): every event the recompute produces carries source=recompute
        had = 'event' in self.__dict__
        orig = self.event
        self.event = lambda kind, **kw: orig(kind, **{**kw, 'source': 'recompute', 'recompute': base_name})
        try:
            return self._recovery_recompute(cr, ocrd, last_step, protocol_then, old_run, base_name)
        finally:
            if had:
                self.event = orig
            else:
                del self.event

    def _recovery_recompute(self, cr, ocrd, last_step, protocol_then, old_run, base_name):
        base = self.out / 'recovery' / base_name / cr['id']
        tfiles = {Path(f).name for f in ((self.protocol['functionalFloor']['hiddenTests'].get('timingSensitive') or {})
                                          .get('files') or [])}
        timing_names = set()
        start_dir = self.export(self.chain_start(cr))  # v4-1: the chain-run's start (override or step-0)
        max_rounds = self.opts.get('max_rounds') or self.protocol['rounds']['max']
        sent, recomputed, rows = {}, {}, []
        for k in range(1, last_step + 1):
            osd = ocrd / ('step-%d' % k)
            S = json.loads((osd / 'STEP.json').read_text())
            step_dir = self.export(json.loads((osd / 'START.json').read_text())['start'])
            nums = sorted(int(x.parent.name.split('-')[1]) for x in osd.glob('round-*/ROUND.json'))
            sd = base / ('step-%d' % k)
            for r in nums:
                R = json.loads((osd / ('round-%d' % r) / 'ROUND.json').read_text())
                rdr = sd / ('round-%d' % r)
                (rdr / 'checker').mkdir(parents=True)
                snap_dir = self.export(R['snapshot'])
                sampler = resmod.StatsSampler()
                self.heavy.acquire()
                try:
                    hw = self.heavy_work(snap_dir, step_dir, start_dir, rdr, R['snapshot'], cr, k, sampler, r=r)
                finally:
                    sampler.stop()
                    self.heavy.release()
                feedback, fl = hw[5], hw[8]
                fb = json.loads((rdr / 'feedback.json').read_text()) if (rdr / 'feedback.json').exists() else {}
                out = round_outcome(fl, fb, cr['arm'])
                key = 'step-%d/round-%d' % (k, r)
                recomputed[key] = recovery_next_sent(self.protocol, cr['arm'], r, max_rounds, out, feedback)
                sent[key] = recovery_sent_entry(protocol_then, cr['arm'], osd, r, nums)
                fbp = osd / ('round-%d' % r) / 'feedback.txt'
                timing_names |= {c.get('fullName') for c in (fl.get('hidden') or {}).get('cases') or []
                                 if c.get('file') in tfiles and c.get('fullName')}
                rows.append({'key': key, 'snapshot': R['snapshot'], 'stopRuleMetThen': R.get('stopRuleMet'),
                             'stopRuleMetNow': out['done'], 'failingThen': (R.get('floor') or {}).get('failing'),
                             'failingNow': out['failing'], 'same': sent[key]['sha256'] == recomputed[key]['sha256'],
                             'feedbackThen': fbp.read_text() if fbp.is_file() else '', 'feedbackNow': feedback or '',
                             'timingSensitive': fl.get('timingSensitive')})
            publish_step_registry(sd, sd / ('round-%d' % S['final']['round']), k, self.out)
            key = 'step-%d/registry' % k
            sent[key] = recovery_registry_entry(osd / BLOCK_REGISTRY_FILE, [old_run])
            recomputed[key] = recovery_registry_entry(sd / BLOCK_REGISTRY_FILE, [self.out])
        return sent, recomputed, rows, sorted(timing_names)

    def recovery_prepare(self):
        """v3-43: classify, recompute (classes i, ii), decide (recovery_verdict), write VERDICT.json and DIFF.txt into
        the stored chain-run folder (<old run>/<chain-run>/RECOVERY-<n>/, new files only) and into <run>/recovery/;
        sets opts resumeFrom for a resume. Returns the verdict record."""
        rc = self.opts['recovery']
        old, cid, K, cls = Path(rc['fromRun']).resolve(), rc['chainRun'], int(rc['fromStep']), rc['class']
        cr = next(c for c in self.chain_runs if c['id'] == cid)
        ocrd = old / cid
        if not ocrd.is_dir():
            raise SystemExit('recovery: no chain-run folder %s' % ocrd)
        if old == self.out:
            raise SystemExit('recovery: --out must be a new run folder (the stored run is only added to)')
        done_steps = sorted(int(x.parent.name.split('-')[1]) for x in ocrd.glob('step-*/STEP.json'))
        need = list(range(1, K))
        if K < 1 or any(k not in done_steps for k in need):
            raise SystemExit('recovery: steps %s need STEP.json in %s (have %s)' % (need, ocrd, done_steps))
        n = len(list(ocrd.glob('RECOVERY-*'))) + 1
        events = [json.loads(x) for x in (old / 'events.jsonl').read_text().splitlines() if x.strip()] \
            if (old / 'events.jsonl').is_file() else []
        rec = {'schema': 'recovery/1', 'n': n, 'class': cls, 'fix': rc.get('fix'), 'fromRun': str(old), 'chainRun': cid,
               'failingStep': K, 'newRun': str(self.out), 'recordedAt': utcnow(),
               'rule': 'protocol.json recovery (review item 158)', 'pause': recovery_pause(events, cid, utcnow()),
               'protocolNowSha256': sha256_file(PROTOCOL_PATH),
               'protocolThenSha256': sha256_file(old / 'protocol.json') if (old / 'protocol.json').is_file() else None}
        # the stored snapshots, under refs/c7-recovered/<n>/ of this run's repo (exports and the resumed start)
        self.rgit('fetch', '-q', '--no-tags', str(old / 'repo.git'),
                  '+refs/c7/%s/*:refs/c7-recovered/%d/%s/*' % (cid, n, cid), timeout=600)
        cmp = None
        if cls in ('subject_visible', 'measurement_only'):
            last = K - 1 if cls == 'subject_visible' else max(done_steps or [0])
            then = json.loads((old / 'protocol.json').read_text())
            sent, now, rows, tnames = self.recovery_recompute(cr, ocrd, last, then, old)
            cmp = recovery_compare(sent, now)
            rec.update(recomputedSteps=list(range(1, last + 1)), rows=rows, compared=cmp['compared'],
                       differs=cmp['differs'], identical=cmp['identical'],
                       registryCompare='byte for byte after the run folder prefix is replaced by <RUN> (review item 163 Q1)')
            # v3-45 (review item 163 Q3): differences only from the frozen jitter list -> one more recompute
            if cls == 'subject_visible' and not cmp['identical']:
                listed = recovery_listed(self.protocol)
                jit = recovery_jitter_check(cmp['differs'], sent, now, rows, set(tnames), listed)
                rec['jitter'] = {'firstCompare': {'differs': cmp['differs']}, 'check': jit,
                                 'list': self.protocol['recovery']['jitter']['listFile'],
                                 'listSha256': self.protocol['recovery']['jitter']['listSha256'],
                                 'timingTestNames': tnames, 'secondRecompute': False}
                if jit['onlyListed']:
                    self.event('recovery_second_recompute', chainRun=cid, step=K, differs=cmp['differs'],
                               subjectEvent=False)
                    first_diff = cmp['diff']
                    _, now2, rows2, _ = self.recovery_recompute(cr, ocrd, last, then, old, base_name='recompute-2')
                    cmp = recovery_compare(sent, now2)
                    cmp['diff'] = ('== first recompute ==\n' + first_diff + '== second recompute ==\n' + cmp['diff'])
                    rec['jitter'].update(secondRecompute=True, secondCompare={'differs': cmp['differs'],
                                                                              'identical': cmp['identical']})
                    rec.update(rows2=rows2, differs=cmp['differs'], identical=cmp['identical'])
        v = recovery_verdict(cls, cmp if cls == 'subject_visible' else None)
        if cls == 'measurement_only':
            v['rescoreDifferences'] = cmp['differs']  # record only: nothing is rerun
        rec['verdict'] = v
        rec['nextRun'] = {'resume_from_failing_step': 'step %d round 1, fresh session; steps 1..%d kept' % (K, K - 1),
                          'continue_from_failing_step': 'step %d round 1, fresh session; steps 1..%d kept' % (K, K - 1),
                          'chain_void_rerun': 'whole chain-run from step 1 (stored chain-run void)',
                          'rescore_offline': 'none (snapshots kept, rescored offline)'}[v['verdict']]
        for d in (ocrd / ('RECOVERY-%d' % n), self.out / 'recovery'):
            d.mkdir(parents=True, exist_ok=d.name == 'recovery')
            with (d / 'VERDICT.json').open('x') as f:  # never overwritten
                f.write(json.dumps(rec, indent=1, ensure_ascii=False) + '\n')
            with (d / 'DIFF.txt').open('x') as f:
                f.write(cmp['diff'] if cmp else '')
        if v['verdict'] == 'chain_void_rerun':
            write_json(ocrd / ('RECOVERY-%d' % n) / 'CHAIN_VOID.json',
                       {'chainRun': cid, 'void': True, 'reason': 'recomputed feedback differs (protocol.json recovery (ii))',
                        'differs': cmp['differs'], 'verdictOnly': bool(rc.get('verdictOnly')),
                        'rerunIn': None if rc.get('verdictOnly') else str(self.out)})
        if v['verdict'] == 'continue_from_failing_step':
            self.event('infrastructure_recovery', chainRun=cid, step=K, fix=rc.get('fix'), infrastructure=True,
                       subjectEvent=False)
        self.event('recovery_verdict', chainRun=cid, step=K, recoveryClass=cls, verdict=v['verdict'], n=n,
                   differs=(cmp or {}).get('differs'), record=str(ocrd / ('RECOVERY-%d' % n) / 'VERDICT.json'))
        if v['verdict'] in ('resume_from_failing_step', 'continue_from_failing_step') and not rc.get('verdictOnly'):
            self.opts['resumeFrom'] = {cid: {'fromStep': K, 'oldChainDir': str(ocrd), 'n': n, 'pause': rec['pause'],
                                             'verdict': v['verdict'], 'oldRun': str(old)}}
        return rec

    def recovery_resume_state(self, cr, crd, rf):
        """v3-43: start state of a resumed chain-run: steps 1..K-1 copied from the stored chain-run (records only; the
        workspace and runtime folders are left out), their snapshots under refs/c7/<chain-run>/ of this run, the
        previous final and the break carry from STEP.json of step K-1. Writes RESUME.json and the event
        recovery_resume (fresh session at step K round 1, pause not subject time). Returns (K, previous final)."""
        K, ocrd, n = rf['fromStep'], Path(rf['oldChainDir']), rf['n']
        st = self.state[cr['id']]
        prev = None
        for k in range(1, K):
            osd, nsd = ocrd / ('step-%d' % k), crd / ('step-%d' % k)
            shutil.copytree(osd, nsd, symlinks=True, ignore=shutil.ignore_patterns('work', 'runtime', 'RECOVERY-*'))
            S = json.loads((nsd / 'STEP.json').read_text())
            rounds = {}
            for rp in sorted(nsd.glob('round-*/ROUND.json')):
                R = json.loads(rp.read_text())
                rounds[R['round']] = {'status': 'completed', 'startedSeconds': 0.0, 'endedSeconds': None, 'rec': R}
                self.rgit('update-ref', 'refs/c7/%s/step-%d/round-%d' % (cr['id'], k, R['round']), R['snapshot'])
            self.rgit('update-ref', 'refs/c7/%s/step-%d/start' % (cr['id'], k), S['start'])
            write_json(nsd / 'KEPT_FROM.json', {'from': str(osd), 'recovery': n, 'verdict': rf['verdict'],
                                                'leftOut': ['work', 'runtime']})
            st['steps'][k] = {'start': S['start'], 'kind': S.get('startKind'), 'rounds': rounds,
                              'break': bool((S.get('marks') or {}).get('break')), 'final': S, 'kept': True}
            prev = S
        if prev is not None and prev.get('carriesAllSupportsSinceStep') is not None:
            st['carriesAllSupportsSinceStep'] = prev['carriesAllSupportsSinceStep']
        # the pause runs until this resume (the recovery check and recompute are inside it; never subject time)
        pause = recovery_pause([{'chainRun': cr['id'], 'recordedAt': rf['pause'].get('pauseStartedAt')}]
                               if rf['pause'].get('pauseStartedAt') else [], cr['id'], utcnow())
        pause['recoveryCheckStartedAt'] = rf['pause'].get('resumedAt')
        if cr.get('longSession'):  # v3-45 (review item 163 Q2): descriptive mark, the chain-run is kept
            prior = json.loads((ocrd / 'RESUME.json').read_text()).get('segmentStarts') if (ocrd / 'RESUME.json').is_file() else None
            st['segmentStarts'] = sorted({s_ for s_ in (prior or [1]) if s_ < K} | {1, K})
        rec = {'fromStep': K, 'keptSteps': list(range(1, K)), 'keptFrom': str(ocrd), 'recovery': n,
               'segmentedLongSession': bool(cr.get('longSession')), 'segmentStarts': st.get('segmentStarts'),
               'verdict': rf['verdict'], 'restartRound': 1, 'freshSession': True, 'sessionContinuation': False,
               'previousFinal': prev['final']['snapshot'] if prev else None, 'pause': pause, 'subjectTime': False}
        write_json(crd / 'RESUME.json', rec)
        self.event('recovery_resume', chainRun=cr['id'], step=K, fromStep=K, keptSteps=rec['keptSteps'],
                   freshSession=True, sessionContinuation=False, restartRound=1, verdict=rf['verdict'],
                   pauseSeconds=pause.get('pauseSeconds'), pauseStartedAt=pause.get('pauseStartedAt'), subjectTime=False,
                   subjectEvent=False)
        return K, rec['previousFinal']

    # -- one chain-run
    def prompt(self, arm, r, failing, feedback):
        return arm_prompt(self.protocol, arm, r, failing, feedback)  # 5.1 (v3-19)

    def run_chain(self, cr):
        P = self.protocol
        steps = self.opts.get('steps') or P['steps']
        max_rounds = self.opts.get('max_rounds') or P['rounds']['max']
        st = self.state[cr['id']]
        if self.held():  # formal (F13): no new chain-run while a hold is open
            st['status'] = 'not_started_hold'
            self.event('hold_not_started', chainRun=cr['id'])
            return
        gate = self.launch_gate('before_chain_run', cr)  # formal F9: before every new chain-run
        st['launchGate'] = gate
        if not gate['passed']:
            st['status'] = 'not_started_hold' if gate.get('held') else 'not_started_launch_gate_stop'
            return
        crd = self.out / cr['id']
        crd.mkdir()
        st['status'] = 'running'
        # v4-1: step-1 start and cumulative checker base = the chain-run's start (override or reference step-0)
        chain_start = self.chain_start(cr)
        start_dir = self.export(chain_start)
        start_src = self.chain_start_record(cr)
        # v4-2: only a real override (S1) guards the prompts; S0 is reference step-0 (v3 path)
        terms = subject_terms(start_overrides(P)[cr['start']]) if override_code_of(P, cr) else None
        gated = cr['arm'] in GATED_ARMS
        # v8 (pilot-naming): the step-start naming of start codes with stepStartNaming; base = chain start, moved to
        # the start of a reset_to_reference step when one happens (the subject code before it is gone)
        naming_on = step_start_naming_cfg(P, cr.get('start')) is not None
        naming_base = chain_start
        prev_final = None
        # v3-04 (v2 c04): long-session chain-run = one runtime dir (HOME, CODEX_HOME) for all steps and one Codex
        # thread, resumed with `codex exec resume` at the start of every step after the first; the code start of
        # each step is unchanged (agent's previous final + supports, or the reset). Off (no cr['longSession']): a
        # new runtime dir and a new session per step, as in the formal version.
        long_on = bool(cr.get('longSession'))
        chain_session, chain_runtime, chain_cursor = None, None, None
        # v3-43 (review item 158): a recovery resume keeps steps 1..K-1 and starts step K at round 1 in a fresh
        # session (chain_session stays None, also for a long session: a new thread from step K on)
        first_step = 1
        rf = (self.opts.get('resumeFrom') or {}).get(cr['id'])
        if rf:
            first_step, prev_final = self.recovery_resume_state(cr, crd, rf)
            if naming_on:  # v8: the last kept reset_to_reference step start, else the chain start
                for j in range(1, first_step):
                    sj = json.loads((crd / ('step-%d' % j) / 'START.json').read_text())
                    if sj.get('kind') == 'reset_to_reference':
                        naming_base = sj['start']
        if long_on:
            chain_runtime = crd / 'runtime'
            (chain_runtime / 'home').mkdir(parents=True)
            (chain_runtime / 'home' / '.gitconfig').write_text('[safe]\n\tdirectory = /work\n')
            chain_cursor = compaction.Cursor()
            self.event('long_session_chain', chainRun=cr['id'], runtime=str(chain_runtime.relative_to(self.out)))
        self.event('chain_start', chainRun=cr['id'], firstStep=first_step)
        for k in range(first_step, steps + 1):
            if self.stopped():
                self.event('global_stop_seen', chainRun=cr['id'], step=k)
                st['status'] = 'interrupted'
                break
            ref = self.refs[cr['chain']][k]
            sd = crd / ('step-%d' % k)
            sd.mkdir()
            t_step = time.monotonic()  # 5.4: step wall clock
            # 1. start state
            start_rec = {'step': k, 'chainStart': chain_start, 'chainStartSource': start_src}
            if k == 1:
                start, kind = chain_start, 'chain_start'
                start_rec['supports'] = {'supports': [], 'ok': True}
            else:
                log = self.apply_supports(prev_final, ref['subjectSupports'], self.scratch / ('wt-' + uuid.uuid4().hex[:8]),
                                          cr['chain'], k)
                start_rec['supports'] = log
                if log['ok']:
                    start, kind = log['result'], 'agent_previous_plus_supports'
                else:
                    start, kind = ref['start'], 'reset_to_reference'
                    self.event('break', chainRun=cr['id'], step=k, failedAt=log.get('failedAt'),
                               resetTo=start, expectedBreak=log.get('failedAtExpectedBreak'))
            # review pipeline-v2 4: after a break the chain-run carries every support commit of the
            # reference from that step on; the "may fail for a missing support commit" attribution
            # does not apply to it any more
            if kind == 'reset_to_reference' and override_code_of(P, cr):
                # v4-1: the reset target is the reference chain's step-k start; it does not carry the start override
                # (open question for the design, README v4 section); recorded, the chain goes on as in v3
                start_rec['resetDropsStartOverride'] = True
                self.event('reset_drops_start_override', chainRun=cr['id'], step=k, start=cr['start'])
            if kind == 'reset_to_reference' and st.get('carriesAllSupportsSinceStep') is None:
                st['carriesAllSupportsSinceStep'] = k
            start_rec['carriesAllSupports'] = st.get('carriesAllSupportsSinceStep') is not None
            start_rec['carriesAllSupportsSinceStep'] = st.get('carriesAllSupportsSinceStep')
            start_rec['notes'] = (start_rec['supports'].get('generated') or {}).get('notes') or {}
            # review 10-26 livepage point 2: rules page and livepage hashes in two separate fields
            # (None when the chain-run does not get that material; arm B fills them below)
            start_rec.update(rulesPageSha256=None, livePageSha256=None)
            # formal (F1; review ruling 26.1): the checker-v6 files and graph this step is measured with
            start_rec['checkerV7'] = self.checker_step_record()
            # v4-2: gated chain-runs also carry the gate files (checker-v8 + the measure-v1 modules it imports)
            start_rec['gateV8'] = self.gate_step_record() if gated or naming_on else None
            if (gated or naming_on) and not start_rec['gateV8']['sameAsRun']:
                raise GateInfraError('gate files changed since the run started (step %d)' % k)
            start_rec['cell'] = cell_name(cr['arm'], cr.get('start'))
            if not start_rec['checkerV7']['sameAsRun']:
                raise CheckerInfraError('checker files or graph changed since the run started (step %d)' % k)
            # formal (F7): granularity of this pipeline step (3-2-2: merged round k and its human steps)
            start_rec['granularity'] = {'mode': granularity(P), 'round': ref.get('round'),
                                        'humanSteps': ref.get('humanSteps', [k]), 'referenceTag': ref['tag'],
                                        'resetTargetTag': ref.get('startTag')}
            start_rec.update(start=start, kind=kind, breakRecorded=kind == 'reset_to_reference',
                             previousFinal=prev_final, referenceStart=ref['start'],
                             supportCount=len(ref['subjectSupports']) if k >= 2 else 0,
                             referenceSupportCount=len(ref['supports']),
                             referenceSupportsNotGivenToSubject=[x for x in ref['supports']
                                                                 if x not in {e['sha'] for e in ref['subjectSupports']}],
                             expectedBreak=kind == 'reset_to_reference' and bool(start_rec['supports'].get('failedAtExpectedBreak')))
            self.rgit('update-ref', 'refs/c7/%s/step-%d/start' % (cr['id'], k), start)
            write_json(sd / 'START.json', start_rec)
            st['steps'][k] = {'start': start, 'kind': kind, 'rounds': {}, 'break': kind == 'reset_to_reference'}
            step_dir = self.export(start)
            # 2. workspace
            ws, runtime = sd / 'work', (chain_runtime if long_on else sd / 'runtime')
            ws.mkdir()
            arch = self.rgit('archive', start, binary=True, timeout=300).stdout
            sh(['tar', '-x', '-C', str(ws)], input=arch, binary=True, timeout=300)
            sh(['git', 'init', '-q', '-b', 'main'], cwd=ws)
            sh(['git', 'add', '-A'], cwd=ws, timeout=300)
            sh(['git', 'commit', '-q', '-m', 'Step start'], cwd=ws, timeout=300)
            # v4-1: what git shows in the workspace (read-only commands; asserted for start-override chain-runs)
            start_rec['workspaceGit'] = workspace_git_record(ws)
            naming_text = None
            if naming_on:  # v8 (pilot-naming): before round 1, on (naming base, step start)
                if kind == 'reset_to_reference':
                    naming_base = start
                nm = self.step_start_naming(cr, k, sd, start, naming_base)
                naming_text = nm['text']
                start_rec['stepStartNaming'] = nm['record']
            else:
                start_rec['stepStartNaming'] = None
            write_json(sd / 'START.json', start_rec)
            if override_code_of(P, cr) and not start_rec['workspaceGit']['ok']:
                raise RuntimeError('start override: workspace git shows more than the one Step start commit: %s'
                                   % start_rec['workspaceGit'])
            if not long_on:
                (runtime / 'home').mkdir(parents=True)
                (runtime / 'home' / '.gitconfig').write_text('[safe]\n\tdirectory = /work\n')
            cursor = chain_cursor if long_on else compaction.Cursor()  # v3-06
            mats = self.out / 'materials'
            task_files = [mats / ('%s-%d' % (cr['chain'], k)) / 'TASK.md', mats / 'RUN_ENVIRONMENT.md']
            if cr['arm'] == 'A1':  # 5.1 (v3-19): the rules page (render.mjs output, unchanged), no livepage
                arch_md = mats / 'ARCHITECTURE.md'
                start_rec['rulesPageSha256'] = sha256_file(arch_md)
                write_json(sd / 'START.json', start_rec)
                task_files.append(arch_md)
            material_names = [f.name for f in task_files]
            with (ws / '.git' / 'info' / 'exclude').open('a') as f:
                f.write('\n'.join('/' + n for n in material_names) + '\n/server/node_modules\n')
            for n in material_names:
                (ws / n).write_text('')
            lock = self.rgit('show', start + ':server/package-lock.json', binary=True).stdout
            _, deps = deps_dir_for(lock)
            # subject.mongoSidecar: a fresh mongo for this chain-run x step, removed at step end
            sidecar, sidecar_rec = None, None
            if P['subject'].get('mongoSidecar'):
                sidecar = mongo_sidecar.Mongo(P['functionalFloor']['mongo'], prefix='c7-smongo', labels=self.labels)
                try:
                    sidecar.start()
                    self.live_mongos[sidecar.name] = sidecar
                    sidecar_rec = dict(sidecar.rec)
                except Exception as e:
                    sidecar_rec = {**sidecar.rec, 'error': str(e)[-1500:]}
                    sidecar = None
                write_json(sd / 'MONGO_SIDECAR.json', {**sidecar_rec, 'connectedTo': 'each round subject network as alias mongo'
                                                       if self.backend.mode != FakeBackend.mode else
                                                       'not connected (dry run: fake subject has --network none)'})
                self.event('mongo_sidecar', chainRun=cr['id'], step=k, ok=sidecar is not None,
                           container=sidecar_rec.get('container'))
            # 3. rounds
            # v3-04: a long-session step starts in the chain-run's thread (None before the first bind)
            session, failing, feedback = (chain_session if long_on else None), [], ''
            step_first_session = session
            attempt_tree = None  # formal (F4): workspace tree after the last attempt (added lines per attempt)
            rounds, marks = [], {'timeout': False, 'infrastructure_error': False}
            for r in range(1, max_rounds + 1):
                if self.stopped():
                    break
                rd = sd / ('round-%d' % r)
                wall = P['rounds']['wallSeconds']['first' if r == 1 else 'repair']
                naming_now = naming_text if naming_on and r == 1 else None  # v8: round 1 only
                text = arm_prompt(P, cr['arm'], r, failing, feedback, naming_now)  # 5.1 (v3-19)
                if terms is not None:  # v4-1: the prompt is guarded (lines '- <known hidden-test name>' skipped)
                    # v4-3 (review item 265 point 2): the gate text was guarded on its own (guard_gate_text, last
                    # round); it is taken out here, the rest of the prompt is guarded as before
                    # v8 (pilot-naming): the step-start naming text likewise (guarded by guard_gate_text at step start)
                    guard_subject_text('prompt %s step %d round %d' % (cr['id'], k, r),
                                       strip_known_test_lines(strip_gate_text(text, feedback) if gated else
                                                              strip_gate_text(text, naming_now) if naming_now is not None
                                                              else text, self.override_test_names), terms)
                prev_failing = list(failing)
                t_round = time.monotonic()  # 5.4: round wall clock (call, waits, snapshot, checker, tests)
                st['steps'][k]['rounds'][r] = {'status': 'running', 'startedSeconds': time.monotonic() - self.t0, 'nudges': 0}
                self.event('round_start', chainRun=cr['id'], step=k, round=r)
                self.dashboard()
                call_sampler = resmod.StatsSampler()
                ctx = {'cr': cr, 'k': k, 'r': r, 'prompt': text, 'ws': ws, 'runtime': runtime, 'out': rd,
                       'task_files': task_files, 'deps_dir': deps, 'resume': session, 'wall_seconds': wall,
                       'sidecar': sidecar.name if sidecar else None, 'sampler': call_sampler}
                if long_on:  # v3-05: every resume of this chain-run is checked against the registry
                    ctx['long_scope'] = (lambda sid, _k=k, _r=r: self.long_gate(cr, _k, _r, sid))
                round_first_resume = session
                call_dirs = []  # v3-06: every call dir of this round (compaction record)
                calls, pauses, continuations, pressure, ipauses = [], [], [], [], []
                infra_attempts, used, quota_waits, pressure_waits, infra_waits = 0, 0.0, 0.0, 0.0, 0.0
                host = {}
                # formal (F4, rounds.firstNudge): one row per attempt of this round (0 = the round prompt, n = nudge n);
                # each row lists the calls that made it (pause resumes and infrastructure retries included)
                nudge_cfg = first_nudge(P, r)
                nudges, nudge_end, status_rows = 0, None, []
                att = {'attempt': 0, 'kind': 'initial' if r == 1 else 'repair', 'calls': [],
                       'wallSecondsGiven': round(wall, 2)}
                budget = self.budget_gate(cr, k, r)  # only between rounds
                # v4-2 (review item 262 point 5): owner of the files under /work, read in a probe container with the
                # subject's mounts, before the round prompt is sent; one retry, then the chain-run stops (infrastructure)
                mown = self.mount_owner_round(cr, k, r, rd, ws, runtime, task_files)
                while True:
                    # No new call while a quota or infra pause is active (any chain-run may have set
                    # it) or while the host is under pressure. No wait is subject time.
                    quota_waits += self.quota_gate(cr, k, r)
                    infra_waits += self.infra_gate(cr, k, r)
                    pw, pr = self.pressure_gate(cr, k, r)
                    pressure_waits += pw
                    if pr:
                        pressure.append({'waitedSeconds': pw, 'checks': pr})
                    if self.stopped() and calls:
                        break
                    if 'callStart' not in host:
                        host['callStart'] = resmod.host_sample()
                    ctx['wall_seconds'] = max(1.0, round(wall - used, 2))
                    ctx['attempt'] = len(calls) + 1
                    call_dirs.append(ctx['out'])
                    try:
                        call = self.backend.generate(ctx)
                    except Exception as e:  # recorded; the round is still evaluated
                        call = {'exception': type(e).__name__ + ': ' + str(e), 'exit_code': None,
                                'timed_out': False, 'result': None, 'session_id': None}
                        write_json(Path(ctx['out']) / 'CALL.json', call)
                    calls.append(call)
                    att['calls'].append({'callDir': str(Path(ctx['out']).relative_to(self.out)),
                                         'seconds': call.get('seconds'), 'timedOut': bool(call.get('timed_out')),
                                         'reasoningItemsNonEmpty': (call.get('driver_detail') or {}).get('reasoning_items_nonempty')})
                    # codex: the thread id from the trace, else the id the relay bound (bind_first)
                    session = call.get('session_id') or call.get('session_bound') or session
                    self.register_session(cr, k, r, session)  # v3-05: no-op unless a long-session run
                    if long_on and self.registered_thread(cr):
                        session = self.registered_thread(cr)  # stay in the registered thread
                    if call.get('aborted') == 'compaction_loop':  # v3-12: infrastructure, not the subject's
                        call['infrastructure_compaction_loop'] = True
                        write_json(Path(ctx['out']) / 'CALL.json', call)
                        self.event('compaction_loop', chainRun=cr['id'], step=k, round=r,
                                   callDir=str(Path(ctx['out']).relative_to(self.out)),
                                   cap=(call.get('compaction_cap') or {}).get('cap'),
                                   seen=(call.get('compaction_cap') or {}).get('seen'))
                    if call.get('quota_paused'):
                        prow = self.register_quota_pause(call.get('quota_pause') or {}, cr, k, r, ctx['out'])
                    paused = call.get('aborted') == 'quota_paused' or (
                        call.get('quota_paused') and call.get('result') is None and not call.get('timed_out'))
                    oom = call.get('oom_killed') or call.get('relay_oom_killed')
                    if oom:
                        call['infrastructure_oom'] = True
                        write_json(Path(ctx['out']) / 'CALL.json', call)
                    if paused and not self.stopped():
                        # Not a round, not an infrastructure retry: resume in the same session
                        # with the time this round has left.
                        used += call.get('seconds') or 0
                        pauses.append({**prow, 'callDir': str(Path(ctx['out']).relative_to(self.out)),
                                       'callSecondsBeforePause': call.get('seconds'), 'wallUsedSoFar': round(used, 2)})
                        call['status'] = 'quota_paused'
                        write_json(Path(ctx['out']) / 'CALL.json', call)
                        prev_out = ctx['out']
                        ctx = {**ctx, 'out': rd / ('quota-resume-%d' % len(pauses))}
                        if session:
                            ctx['prompt'], ctx['resume'] = P['prompts']['continuation'], session
                        continuations.append(self.continuation_record(ctx, prev_out, 'quota_pause', session, wall - used))
                        self.event('quota_paused_round', chainRun=cr['id'], step=k, round=r,
                                   pauses=len(pauses), wallLeft=round(wall - used, 1))
                        continue
                    infra_paused = not call.get('timed_out') and (
                        call.get('aborted') == 'infra_paused' or bool(call.get('infra_paused')))
                    if infra_paused and not self.stopped():
                        # Cap (review 4b §2 ③): the same chain-run paused N times in a row (still
                        # 401/403 after the owner refreshed the login) -> STOP and wait for the owner.
                        st['consecutiveInfraPauses'] = st.get('consecutiveInfraPauses', 0) + 1
                        cap = P['infrastructure'].get('infraPause', {}).get('capConsecutive', 3)
                        if st['consecutiveInfraPauses'] >= cap:
                            self.register_infra_pause(call.get('infra_pause') or {}, cr, k, r, ctx['out'])
                            rec_stop = {'reason': 'infra_pause_cap', 'chainRun': cr['id'], 'step': k, 'round': r,
                                        'consecutiveInfraPauses': st['consecutiveInfraPauses'], 'cap': cap,
                                        'callDir': str(Path(ctx['out']).relative_to(self.out)), 'recordedAt': utcnow(),
                                        'note': 'still 401/403 after the pause was released; the owner checks the login '
                                                'and the model access, then decides (no automatic resume)'}
                            write_json(self.out / 'control' / 'STOP', rec_stop)
                            self.event('infra_pause_cap', **{x: v for x, v in rec_stop.items() if x != 'recordedAt'})
                            sys.stderr.write('\n[chain7] STOP: %d infrastructure pauses in a row in %s (step %d round %d). '
                                             'Waiting for the owner.\n' % (st['consecutiveInfraPauses'], cr['id'], k, r))
                            sys.stderr.flush()
                            call['status'] = 'infra_paused_cap_stop'
                            write_json(Path(ctx['out']) / 'CALL.json', call)
                    if infra_paused and not self.stopped():
                        # Codex upstream 401/403 (L30): like the quota pause - not a round, not an
                        # infrastructure retry, waiting is not subject time; same session afterwards.
                        irow = self.register_infra_pause(call.get('infra_pause') or {}, cr, k, r, ctx['out'])
                        used += call.get('seconds') or 0
                        ipauses.append({**irow, 'callDir': str(Path(ctx['out']).relative_to(self.out)),
                                        'callSecondsBeforePause': call.get('seconds'), 'wallUsedSoFar': round(used, 2)})
                        call['status'] = 'infra_paused'
                        write_json(Path(ctx['out']) / 'CALL.json', call)
                        prev_out = ctx['out']
                        ctx = {**ctx, 'out': rd / ('infra-resume-%d' % len(ipauses))}
                        if session:
                            ctx['prompt'], ctx['resume'] = P['prompts']['continuation'], session
                        continuations.append(self.continuation_record(ctx, prev_out, 'infra_pause', session, wall - used))
                        self.event('infra_paused_round', chainRun=cr['id'], step=k, round=r,
                                   pauses=len(ipauses), wallLeft=round(wall - used, 1))
                        continue
                    if not infra_paused:
                        st['consecutiveInfraPauses'] = 0
                    # API/upstream error ending (L29): infrastructure, never a normal round
                    api_err = driver.api_error(call)
                    if api_err:
                        call['infrastructure_api_error'] = True
                        write_json(Path(ctx['out']) / 'CALL.json', call)
                    infra = (not call.get('timed_out') and call.get('result') is None) or bool(oom) or api_err \
                        or bool(call.get('infrastructure_compaction_loop'))  # v3-12
                    if not infra or self.stopped() or infra_attempts >= P['infrastructure']['retriesPerRound']:
                        # formal (F4): this attempt is over (normal end, STOP, or infrastructure with its retries used).
                        # Status line of the last non-empty line, added lines, then: nudge or end of the round's calls.
                        stopped_now = self.stopped()
                        try:
                            st_parse = parse_status(final_message(call), P) \
                                if (nudge_cfg or (P['rounds'].get('firstNudge') or {}).get('enabled')) \
                                else {'statusLine': None, 'parsed': None, 'reason': 'nudges_disabled'}
                        except Exception as e:  # formal (F13): a parser exception is a hold; the line counts as unparsed
                            self.hold('status_parser_exception', chainRun=cr['id'], step=k, round=r,
                                      error=(type(e).__name__ + ': ' + str(e))[:300])
                            st_parse = {'statusLine': None, 'parsed': 'unparsed', 'reason': 'parser_exception'}
                        if infra:
                            st_parse = {**st_parse, 'parsed': None, 'reason': 'infrastructure'}
                        lines = self.attempt_lines(ws, start, attempt_tree, material_names,
                                                   'refs/c7/%s/step-%d/attempts/round-%d-%d' % (cr['id'], k, r, att['attempt']),
                                                   'c7 %s step %d round %d attempt %d' % (cr['id'], k, r, att['attempt']))
                        attempt_tree = lines['tree']
                        parse_failed = bool(nudge_cfg) and not infra and not call.get('timed_out') \
                            and st_parse['parsed'] == 'unparsed'
                        row = {**att, **st_parse, 'parseFailed': parse_failed,
                               'seconds': round(sum(c.get('seconds') or 0 for c in att['calls']), 2),
                               'reasoningItemsNonEmpty': None if driver.NAME != 'codex' else
                               sum(c.get('reasoningItemsNonEmpty') or 0 for c in att['calls']),
                               'addedLines': lines['addedLines'], 'deletedLines': lines['deletedLines'],
                               'filesChanged': lines['filesChanged'], 'attemptRef': lines['ref'],
                               'timedOut': bool(call.get('timed_out')), 'infrastructure': bool(infra),
                               'statusRecordOnly': not nudge_cfg}
                        status_rows.append(row)
                        if parse_failed:
                            self.event('status_parse_failed', chainRun=cr['id'], step=k, round=r, attempt=att['attempt'],
                                       reason=st_parse['reason'], statusLine=(st_parse.get('statusLine') or '')[:200],
                                       callDir=att['calls'][-1]['callDir'] if att['calls'] else None)
                            # formal (F13, final prereg review): counted per chain-run and step; a hold only when one
                            # chain-run has more than statusParseFailuresPerChainRunMax failures
                            with self.lock:
                                pf = st.setdefault('statusParseFailures', {})
                                pf[str(k)] = pf.get(str(k), 0) + 1
                                n_pf = sum(pf.values())
                            Hc = holds_cfg(P)
                            if Hc.get('enabled') and n_pf > Hc['statusParseFailuresPerChainRunMax']:
                                self.hold('status_parse_failures', chainRun=cr['id'], step=k, round=r,
                                          attempt=att['attempt'], parseFailures=n_pf,
                                          max=Hc['statusParseFailuresPerChainRunMax'], parseReason=st_parse['reason'])
                        nudge_end = nudge_decision(nudge_cfg, r, stopped_now, infra, call, st_parse['parsed'], nudges,
                                                   wall - used - (call.get('seconds') or 0), session)
                        if nudge_end:
                            if nudge_cfg:
                                self.event('status_nudge_end', chainRun=cr['id'], step=k, round=r, nudges=nudges,
                                           endedBy=nudge_end, parsed=st_parse['parsed'])
                            break
                        # nudge: same session, prompts.nudge only, no feedback, no hidden tests before it; the
                        # time left of the first attempt (no reset)
                        used += call.get('seconds') or 0
                        nudges += 1
                        prev_out = ctx['out']
                        ctx = {**ctx, 'out': rd / ('nudge-%d' % nudges), 'prompt': P['prompts']['nudge'], 'resume': session}
                        continuations.append(self.continuation_record(
                            ctx, prev_out, 'status_nudge', session, wall - used,
                            note='status nudge %d of at most %d in the first attempt (last line: %s); same round, '
                                 'no feedback, hidden tests not run' % (nudges, int(nudge_cfg['maxNudges']), st_parse['parsed'])))
                        att = {'attempt': nudges, 'kind': 'nudge', 'calls': [], 'wallSecondsGiven': round(wall - used, 2)}
                        st['steps'][k]['rounds'][r]['nudges'] = nudges
                        self.event('status_nudge', chainRun=cr['id'], step=k, round=r, nudge=nudges,
                                   previousParsed=st_parse['parsed'], wallLeft=round(wall - used, 1))
                        self.dashboard()
                        continue
                    infra_attempts += 1
                    prev_out = ctx['out']
                    ctx = {**ctx, 'out': rd / ('retry-%d' % infra_attempts)}
                    if session:
                        ctx['prompt'], ctx['resume'] = P['prompts']['continuation'], session
                    continuations.append(self.continuation_record(ctx, prev_out, 'infrastructure_retry'
                                                                  + (' (oom_killed)' if oom else '')
                                                                  + (' (api_error)' if api_err else ''), session, wall))
                    self.event('infra_retry', chainRun=cr['id'], step=k, round=r, attempt=infra_attempts)
                call_sampler.stop()
                host['callEnd'] = resmod.host_sample()
                if nudge_end is None:
                    # formal (F4): STOP seen at the loop top: either a prepared nudge was never sent, or a paused call
                    # of this attempt is not resumed. Neither is parsed.
                    nudge_end = 'stop_file'
                    if not att['calls']:
                        status_rows.append({**att, 'notSent': True, 'parsed': None, 'reason': 'stop_file'})
                    else:
                        status_rows.append({**att, 'statusLine': None, 'parsed': None, 'reason': 'stop_file_after_pause',
                                            'parseFailed': False, 'seconds': round(sum(c.get('seconds') or 0 for c in att['calls']), 2),
                                            'addedLines': None, 'deletedLines': None, 'filesChanged': None,
                                            'statusRecordOnly': not nudge_cfg})
                    if nudge_cfg:
                        self.event('status_nudge_end', chainRun=cr['id'], step=k, round=r,
                                   nudges=sum(1 for x in status_rows if x['kind'] == 'nudge' and not x.get('notSent')),
                                   endedBy=nudge_end)
                sent_rows = [x for x in status_rows if not x.get('notSent')]
                nudge_rows = [x for x in sent_rows if x['kind'] == 'nudge']
                last_status = next((x for x in reversed(sent_rows) if x.get('parsed') is not None), {})
                call = calls[-1]
                round_infra = (not call.get('timed_out') and call.get('result') is None) or bool(
                    call.get('oom_killed') or call.get('relay_oom_killed')) or bool(call.get('infrastructure_api_error')) \
                    or bool(call.get('infrastructure_compaction_loop'))  # v3-12
                rec_rows = [c.get('reconciliation') or {} for c in calls]
                fwd = [x.get('forwarded') for x in rec_rows]
                reconciliation = {
                    'recordOnly': True, 'perAttempt': rec_rows,
                    'forwarded': None if any(v is None for v in fwd) else sum(fwd),
                    'modelTurns': sum(x.get('modelTurns') or 0 for x in rec_rows),
                    'forwardedComplete': None if any(v is None for v in fwd) else sum(x.get('forwardedComplete') or 0 for x in rec_rows),
                    'difference': None if any(v is None for v in fwd) else sum(x.get('difference') or 0 for x in rec_rows),
                    'mismatch': any(x.get('mismatch') for x in rec_rows),
                    'clientRetries': None if any(v is None for v in fwd) else sum(x.get('clientRetries') or 0 for x in rec_rows),
                    'clientRetryWaitSeconds': None if any(v is None for v in fwd) else round(sum(x.get('clientRetryWaitSeconds') or 0 for x in rec_rows), 3)}
                reconciliation['infraDegraded'] = infra_degraded(reconciliation['clientRetryWaitSeconds'], self.protocol)
                marks['timeout'] |= bool(call.get('timed_out'))
                marks['infrastructure_error'] |= round_infra
                # snapshot
                t_eval = time.monotonic()
                commit, tree = self.snapshot(ws, start, 'refs/c7/%s/step-%d/round-%d' % (cr['id'], k, r),
                                             material_names, 'c7 %s step %d round %d' % (cr['id'], k, r))
                diff = self.rgit('diff', '--binary', start, commit, binary=True).stdout
                (rd / 'diff.patch').write_bytes(diff)
                numstat = self.rgit('diff', '--numstat', start, commit).stdout.splitlines()
                write_json(rd / 'SNAPSHOT.json', {'commit': commit, 'tree': tree, 'parent': start,
                                                  'ref': 'refs/c7/%s/step-%d/round-%d' % (cr['id'], k, r),
                                                  'repo': str(self.repo), 'filesChanged': len(numstat),
                                                  'treeEqualsReferenceStepK': tree == ref['tree'],
                                                  'excluded': material_names + ['server/node_modules']})
                snap_dir = self.export(commit)
                # formal (F4): the attempt rows are on disk before the heavy work
                write_json(rd / 'NUDGES.json', {'round': r, 'firstNudge': bool(nudge_cfg), 'nudgeCount': len(nudge_rows),
                                                'endedBy': nudge_end, 'attempts': status_rows,
                                                'heavyWorkAfterLastAttempt': True})
                (rd / 'checker').mkdir(exist_ok=True)
                # heavy work: one global gate (concurrency.heavySlots); waiting is not subject time
                t_wait = time.monotonic()
                self.event('heavy_wait', chainRun=cr['id'], step=k, round=r)
                self.heavy_acquire('round', chainRun=cr['id'], step=k, round=r)
                heavy_wait = round(time.monotonic() - t_wait, 1)
                heavy_sampler = resmod.StatsSampler()
                try:
                    self.event('heavy_start', chainRun=cr['id'], step=k, round=r, waitedSeconds=heavy_wait)
                    ck_step, ck_cum, findings, unknown, timers, feedback, cum_findings, t_floor, fl = \
                        self.heavy_work(snap_dir, step_dir, start_dir, rd, commit, cr, k, heavy_sampler, r=r)
                finally:
                    heavy_sampler.stop()
                    self.heavy.release()
                host['heavyEnd'] = resmod.host_sample()
                self.event('heavy_end', chainRun=cr['id'], step=k, round=r)
                hidden = fl.get('hidden') or {}
                fbmeta = json.loads((rd / 'feedback.json').read_text()) if (rd / 'feedback.json').exists() else {}
                # v3-43: round_outcome = the decision (also used by the recovery recompute)
                outcome = round_outcome(fl, fbmeta, cr['arm'])
                failing, tests_ok = outcome['failing'], outcome['tests_ok']
                # v3-39 (review item 153): tests that never started (start timeout after the retry) did not pass; they
                # are infrastructure, not in `failing` (never in the repair prompt); same in every arm
                infra_not_run = outcome['infra_not_run']
                if infra_not_run:
                    marks['infrastructure_error'] = True
                    self.event('infrastructure_startup_timeout', chainRun=cr['id'], step=k, round=r,
                               tests=(fl.get('startupTimeout') or {}).get('testsNotRunInfrastructure'))
                cf = fl.get('coverageFiles')
                if cf and cf.get('expected') is not None:
                    add_coverage_counts(self.out, cr, k, r, cf)
                rule_ok = bool(ck_step['ok']) and findings == 0  # record only in 5.1 (A2 uses the feedback items)
                conv_step = conventions_summary(json.loads((rd / 'checker' / 'step.json').read_text())) \
                    if ck_step['ok'] and (rd / 'checker' / 'step.json').exists() else None
                conv_ok = bool(conv_step) and conv_step.get('mainViolations') == 0
                # 5.1 (v3-19): A0, A1 stop on the hidden tests only; A2 also needs zero feedback_v7 A2 repair items
                # that block (rule, decision point, block table, main-cell convention; protocol arms.A2.stopRule)
                a2_items, checker_ok, done = outcome['a2_items'], outcome['checker_ok'], outcome['done']
                repair_next = not done and r < max_rounds
                only_conv = False
                if only_conv:
                    st['repairRoundsOnlyConventions'] = st.get('repairRoundsOnlyConventions', 0) + 1
                    self.event('repair_only_conventions', chainRun=cr['id'], step=k, round=r,
                               mainViolations=(conv_step or {}).get('mainViolations'))
                rec = {'chainRun': cr['id'], 'chain': cr['chain'], 'arm': cr['arm'], 'replicate': cr['replicate'],
                       'step': k, 'round': r, 'session_id': session, 'resumed': ctx['resume'] is not None and r > 1,
                       'prompt_sha256': hashlib.sha256(text.encode()).hexdigest(),
                       'feedbackInjectedIntoThisPrompt': gated and r > 1,
                       'stepStartNamingInjectedIntoThisPrompt': naming_on and r == 1,  # v8 (pilot-naming)
                       'cell': cell_name(cr['arm'], cr.get('start')),
                       # 5.1 (v3-19): the files mounted read-only into the subject container this round
                       'materialsMounted': [{'name': Path(f).name, 'sha256': sha256_file(f)} for f in task_files],
                       # 5.1: what this round's prompt carried besides the round template
                       'promptParts': {'rulesPagePointer': cr['arm'] == 'A1' and r == 1,
                                       'failingTests': r > 1 and bool(prev_failing),
                                       'checkerNaming': gated and r > 1,
                                       'stepStartNaming': naming_on and r == 1},
                       'driver': driver.NAME,
                       'call': {x: call.get(x) for x in ['exit_code', 'timed_out', 'seconds', 'session_id',
                                                         'web_tool_uses', 'usage', 'backend', 'exception',
                                                         'aborted', 'result_is_api_error', 'session_fixed',
                                                         'relay_session_rejected', 'driver', 'driver_detail',
                                                         'session_bound', 'infra_paused',
                                                         'infrastructure_api_error', 'client_retries',
                                                         'budget_header_shape_unexpected']},
                       'clientRetries': reconciliation['clientRetries'],
                       # review 5 §3: record only, no extra time, round not voided
                       'clientRetryWaitSeconds': reconciliation['clientRetryWaitSeconds'],
                       'infra_degraded': reconciliation['infraDegraded'],
                       'attempts': len(calls), 'infraRetries': infra_attempts, 'infrastructure_error': round_infra,
                       'infraPauses': ipauses, 'infraPaused': bool(ipauses), 'infraWaitSeconds': round(infra_waits, 1),
                       'reconciliation': reconciliation,
                       'quotaPauses': pauses, 'quotaPaused': bool(pauses),
                       'quotaWaitSeconds': round(quota_waits, 1), 'budgetPause': budget,
                       'usageAllAttempts': {key: sum(((c.get('usage') or {}).get(key) or 0) for c in calls)
                                            for key in ['requests'] + driver.USAGE_KEYS + list(getattr(driver, 'EXTRA_USAGE_KEYS', []))},
                       # codex only (review 4b §5): reasoning items in the trajectory, all attempts of the round
                       'reasoningSummary': None if driver.NAME != 'codex' else {
                           'items': sum((c.get('driver_detail') or {}).get('reasoning_items') or 0 for c in calls),
                           'itemsNonEmpty': sum((c.get('driver_detail') or {}).get('reasoning_items_nonempty') or 0 for c in calls),
                           'trajectoryChars': sum((c.get('driver_detail') or {}).get('reasoning_chars') or 0 for c in calls),
                           'source': 'codex exec --json reasoning items (item.completed), every attempt of the round'},
                       'pressureWaitSeconds': round(pressure_waits, 1), 'pressureWaits': pressure,
                       'continuations': continuations,
                       'oomKilled': {'subject': any(c.get('oom_killed') for c in calls),
                                     'relay': any(c.get('relay_oom_killed') for c in calls),
                                     'test': fl.get('oom_killed'),
                                     'testMongo': ((fl.get('mongo') or {}).get('finalState') or {}).get('OOMKilled')},
                       'callSecondsIncludingPausedAttempts': round(sum(c.get('seconds') or 0 for c in calls), 2),
                       'heavyWaitSeconds': heavy_wait,
                       'resources': {'host': host, 'containers': {**call_sampler.summary(), **heavy_sampler.summary()},
                                     'heavySlots': self.heavy_slots},
                       'snapshot': commit, 'tree': tree, 'treeEqualsReferenceStepK': tree == ref['tree'],
                       'checker': {'step': ck_step, 'cum': ck_cum, 'stepFindings': findings,
                                   'cumFindings': cum_findings, 'unknownSites': unknown, 'newTimers': timers},
                       'floor': {'status': fl['status'], 'build_ok': fl.get('build_ok'),
                                 'no_hidden_tests': fl['no_hidden_tests'], 'hidden_passed': hidden.get('passed'),
                                 'hidden_failed': hidden.get('failed'), 'hidden_total': hidden.get('total'),
                                 'not_run_needs_mongo': fl['not_run_needs_mongo'], 'failing': failing,
                                 # v4-3 (review item 265 point 3): OOM retry of the floor test container
                                 'oomRetries': fl.get('oomRetries', 0), 'oomTwice': bool(fl.get('oomTwice')),
                                 # r141 (2) (v3-31): record-only tests, status only; not in failing / tests_ok
                                 'recordOnly': hidden.get('recordOnly')},
                       'oomRetries': fl.get('oomRetries', 0),
                       'oomAttempts': fl.get('oomAttempts') or [],
                       # r141 (1) (v3-31): harness startup retries (infrastructure event, never a subject failure)
                       'startupRetries': fl.get('startupRetries') or {'count': 0, 'infrastructure': True,
                                                                      'subjectEvent': False},
                       'tests_ok': tests_ok, 'rule_ok': rule_ok, 'conventions_ok': conv_ok, 'stopRuleMet': done,
                       # 5.1: why the next round is a repair round (None when the step stops or rounds are used up);
                       # onlyTests / onlyChecker for checklist 5.4 (repair rounds by arm, test-only ones apart)
                       'repairTrigger': None if not repair_next else {
                           'tests': not tests_ok, 'checker': gated and not checker_ok,
                           'onlyTests': not tests_ok and not (gated and not checker_ok),
                           'onlyChecker': tests_ok and gated and not checker_ok},
                       # 5.1 (v3-21): checker-v7 every round, every arm; counts of the A2 repair output (sent to A2
                       # only) and the selection; review item 122 point 2
                       # v4-2: stopItems = the arm's stop items (gate named lines for A2 / A3, see stopItemsSource);
                       # feedbackV7A2StopItems = the v7 A2 count, recorded in every arm
                       'feedbackV7': {'stopItems': a2_items, 'checkerStopOk': checker_ok if gated else None,
                                      'stopItemsSource': fbmeta.get('stopItemsSource'),
                                      'feedbackV7A2StopItems': fbmeta.get('feedbackV7A2StopItems'),
                                      'sentNextRound': (cr['arm'] == 'A2' and repair_next) if not gated else False,
                                      **{x: fbmeta.get(x) for x in (
                                          'counts', 'countFields', 'suppressedRuleFindingsHeldOut',
                                          'collateralSuppressedNonHeldOut', 'partiallyMergedRuleFindings',
                                          'mergedRuleFindingsIntoDecisionPoints', 'heldOutDecisionPointsFailing',
                                          'heldOutBlockCandidates', 'repoReuseSkippedFGone', 'repoReuseSkippedFGoneNote',
                                          'repoReuseAdapted', 'selection', 'contractNames', 'perArm', 'switches')},
                                      'checkerOff': bool(fbmeta.get('checkerOff'))},
                       # formal (F4, rounds.firstNudge): status lines and nudges of this round; record only, never part
                       # of tests_ok / rule_ok / the stop rule (appendix BIG02 section 5)
                       'firstNudge': {'enabled': bool(nudge_cfg), 'maxNudges': (nudge_cfg or {}).get('maxNudges'),
                                      'wallSeconds': wall, 'wallSecondsUsedBeforeLastCall': round(used, 2),
                                      'secondsAllAttempts': round(sum(x.get('seconds') or 0 for x in sent_rows), 2),
                                      'nudgePrompt': P['prompts'].get('nudge') if nudge_rows else None},
                       'statusAttempts': status_rows,
                       'nudges': nudge_rows,
                       'nudgeCount': len(nudge_rows),
                       'statusParseFailures': sum(1 for x in status_rows if x.get('parseFailed')),
                       'nudgeEndedBy': nudge_end,
                       'finalStatus': {'statusLine': last_status.get('statusLine'), 'parsed': last_status.get('parsed'),
                                       'attempt': last_status.get('attempt')},
                       'statusVsTests': status_vs_tests(last_status.get('parsed'), tests_ok),
                       # codex reasoning items of the calls before the first nudge only (the first call, plus its pause
                       # resumes / infrastructure retry); nudge calls listed separately
                       'reasoningSummaryBeforeNudges': None if driver.NAME != 'codex' else {
                           'itemsNonEmpty': sum(c.get('reasoningItemsNonEmpty') or 0 for c in (sent_rows[0]['calls'] if sent_rows else [])),
                           'firstCallItemsNonEmpty': (sent_rows[0]['calls'][0].get('reasoningItemsNonEmpty') or 0)
                           if sent_rows and sent_rows[0]['calls'] else 0,
                           'calls': [c['callDir'] for c in (sent_rows[0]['calls'] if sent_rows else [])],
                           'nudgeCallsItemsNonEmpty': [{'attempt': x['attempt'], 'itemsNonEmpty': x.get('reasoningItemsNonEmpty')}
                                                       for x in nudge_rows]},
                       # formal (F5): measure 3 (graph convention follow_file_kind_conventions) of this round's snapshot,
                       # both arms, every round. round 1 = before any feedback of this step (first-round rate, review
                       # ruling 19.3, from round-1 checker/step.json). Sent to B only (in the next round's prompt).
                       'fileKindConventions': {
                           'step': conventions_summary(json.loads((rd / 'checker' / 'step.json').read_text()))
                           if ck_step['ok'] else None,
                           'cum': conventions_summary(json.loads((rd / 'checker' / 'cum.json').read_text()))
                           if ck_cum['ok'] else None,
                           'feedbackLines': fbmeta.get('conventionsLines'),
                           'feedbackOver40': fbmeta.get('conventionsOver40'),
                           'receivedStepFeedbackBefore': False if gated else (cr['arm'] == 'A2' and r > 1),
                           'sentToSubject': False if gated else (cr['arm'] == 'A2' and r < max_rounds and not done),
                           'firstRound': r == 1},
                       # v2: notes printed by the hidden tests, {note text: {test file: count}} (FLOOR.json
                       # notes); record only, not in tests_ok
                       'notes': fl.get('notes') or {},
                       # v2 (L43): information only, never part of rule_ok / the stop rule
                       'feedbackLegacy': (lambda m: {'section': m.get('legacySection'), 'count': m.get('legacyCount')})(
                           json.loads((rd / 'feedback.json').read_text()) if (rd / 'feedback.json').exists() else {}),
                       'feedbackForNextRound': {'failingTests': failing, 'checker': gated},
                       # for A0): output file, counts (named, debtMentionsSuppressed, debtVanished, debtRelocated and
                       # the rest), the dependency identities it named, prescription reference, text guard
                       'gate': None if not gated else {**(fbmeta.get('gateV8') or {}),
                                                       'sentNextRound': repair_next,
                                                       'stopOk': checker_ok},
                       'mountOwner': None if mown is None else {'result': mown['result'], 'attempts': len(mown['attempts']),
                                                                'mountRoots': mown.get('mountRoots'),
                                                                'file': str((rd / 'MOUNT_OWNER.json').relative_to(self.out))},
                       'seconds': {'call': call.get('seconds'), 'snapshot_checker': round(t_floor - t_eval - heavy_wait, 1),
                                   # v3-36: coverage rerun counted as floor machine time (review item 147)
                                   'floor': fl.get('secondsWithCoverageRerun', fl.get('seconds')),
                                   'floorFirstRun': fl.get('seconds'), 'heavyWait': heavy_wait},
                       # v3-36: round-1 coverage, the file the block table read, jitter rerun (W1; None elsewhere)
                       'coverage': fl.get('coverageUse'),
                       # v3-39 (review item 153): start-timeout retries and coverage-file counts of this round's floor
                       'startupTimeoutRetries': (fl.get('startupTimeout') or {}).get('startupTimeoutRetries', 0),
                       # v3-42 (review items 154, 155): single-file reruns of the timing-sensitive file (floor
                       # machine time, not subject time)
                       'timingSensitiveReruns': (fl.get('timingSensitive') or {}).get('reruns', 0),
                       'timingSensitive': fl.get('timingSensitive'),
                       'serverStarts': fl.get('serverStarts'),
                       'startupTimeout': fl.get('startupTimeout'),
                       'testsNotRunInfrastructure': infra_not_run,
                       'coverageFilesExpected': (cf or {}).get('expected'), 'coverageFilesReceived': (cf or {}).get('received'),
                       # v3-38 (5.2b): block registry of this round (IN = previous step's, OUT = this round's)
                       'blockRegistry': fbmeta.get('blockRegistry')}
                rec['hookTimeoutFiles'] = hook_timeout_files(rd / 'floor' / 'jest-hidden.json')  # formal (F13)
                # 5.4 (v3-26, review item 126): the new cost values; everything else is referenced (protocol cost.mapping)
                prev_rec = rounds[-1] if rounds else None
                fsec = fbmeta.get('seconds') or {}
                rec['cost'] = {'schema': COST_SCHEMA,
                               'repairTriggerSource': repair_trigger_source((prev_rec or {}).get('repairTrigger')) if r > 1 else None,
                               'roundWallSeconds': round(time.monotonic() - t_round, 2),
                               'traceTokens': trace_tokens(call_dirs),
                               'checkerSeconds': {'selector': fsec.get('selector'), 'feedbackV7': fsec.get('feedbackV7')},
                               'longSession': bool(long_on)}
                if driver.NAME == 'codex':  # v3-06 (v2 c06): record only; v3-12 the calls stopped by the cap
                    rec['compaction'] = compaction.round_record(runtime, cursor, call_dirs)
                    rec['compaction']['compactionLoopCalls'] = [str(Path(d).relative_to(self.out)) for d, c in
                                                                zip(call_dirs, calls)
                                                                if c.get('infrastructure_compaction_loop')]
                if long_on:  # v3-04
                    reg_id = self.registered_thread(cr)
                    seen = sorted({c.get('session_id') for c in calls if c.get('session_id')})
                    rec['longSession'] = {
                        'chainThread': reg_id, 'roundStartedInThread': round_first_resume,
                        'resumedAcrossSteps': k > 1 and r == 1 and round_first_resume is not None,
                        'sessionIdsSeen': seen, 'threadUnchanged': bool(reg_id) and seen in ([], [reg_id]),
                        'runtime': str(runtime.relative_to(self.out))}
                write_json(rd / 'ROUND.json', rec)
                if rec['startupRetries'].get('count'):  # r141 (1) (v3-31)
                    self.event('infrastructure_startup_retry', chainRun=cr['id'], step=k, round=r,
                               count=rec['startupRetries']['count'], infrastructure=True, subjectEvent=False)
                self.round_holds(cr, k, r, rec, calls)
                self.floor_oom_stop(cr, k, r, rec)  # v4-3: two OOMs of the floor test container stop the chain-run
                rounds.append(rec)
                st['steps'][k]['rounds'][r] = {'status': 'completed', 'startedSeconds': st['steps'][k]['rounds'][r]['startedSeconds'],
                                               'endedSeconds': time.monotonic() - self.t0, 'rec': rec}
                if cr['arm'] == 'A2' and not gated and r < max_rounds and not done and rec['fileKindConventions']['feedbackOver40']:
                    # review ruling 20.2: no length cap; more than 40 measure-3 lines sent to B is an EXPOSURE note
                    self.event('exposure_note', chainRun=cr['id'], step=k, round=r,
                               conventionsLines=rec['fileKindConventions']['feedbackLines'],
                               note='more than 40 measure-3 lines in the feedback for the next round (record only)')
                self.event('round_end', chainRun=cr['id'], step=k, round=r, stopRuleMet=done,
                           testsOk=tests_ok, stepFindings=findings, timedOut=bool(call.get('timed_out')))
                self.dashboard()
                if done:
                    break
            if sidecar:
                sidecar.stop()
                self.live_mongos.pop(sidecar.name, None)
                write_json(sd / 'MONGO_SIDECAR.json', {**sidecar.rec, 'removedAt': utcnow()})
            final = rounds[-1] if rounds else None
            if final is None:
                st['steps'][k]['final'] = None
                st['status'] = 'interrupted'
                break
            prev_final = final['snapshot']
            marks.update({
                'functional_not_passed': not final['tests_ok'],
                # 5.1: A2 ended with blocking naming items left (tests passed)
                'violations_remaining': gated and final['tests_ok'] and not final['stopRuleMet'],
                # v4-2: the gate sends no conventions; gated arms record None
                'conventions_remaining': None if gated else cr['arm'] == 'A2' and final['tests_ok']
                and bool((((final.get('feedbackV7') or {}).get('counts')) or {}).get('convention')),
                'build_failed': final['floor']['build_ok'] is False,
                'build_not_run': final['floor']['build_ok'] is None,
                'break': kind == 'reset_to_reference',
                'no_hidden_tests': final['floor']['no_hidden_tests'],
                'tests_not_run_infrastructure': (final['floor']['status'] in ('deps_missing', 'floor_container_failed')
                                                 and not final['floor']['no_hidden_tests']) or bool(final.get('testsNotRunInfrastructure')),
                'hidden_tests_not_run_needs_mongo': final['floor']['not_run_needs_mongo'],
                'mongo_sidecar_failed': bool(P['subject'].get('mongoSidecar')) and sidecar_rec is not None
                and 'error' in sidecar_rec,
                'quota_paused': any(x.get('quotaPaused') for x in rounds),
                'infra_paused': any(x.get('infraPaused') for x in rounds)})
            step_rec = {'chainRun': cr['id'], 'chain': cr['chain'], 'arm': cr['arm'], 'replicate': cr['replicate'],
                        'host': cr.get('host'),  # v3-32 (None = single-host run)
                        'step': k, 'start': start, 'startKind': kind, 'roundsUsed': len(rounds),
                        'endedBy': 'stop_rule_met' if final['stopRuleMet'] else
                        ('global_stop' if self.stopped() else 'max_rounds'),
                        'marks': marks, 'final': {'round': final['round'], 'snapshot': final['snapshot'],
                                                  'snapshotRef': 'refs/c7/%s/step-%d/round-%d' % (cr['id'], k, final['round']),
                                                  'tree': final['tree'],
                                                  'treeEqualsReferenceStepK': final['treeEqualsReferenceStepK'],
                                                  'stepReport': str((sd / ('round-%d' % final['round']) / 'checker' / 'step.json').relative_to(self.out)),
                                                  'cumReport': str((sd / ('round-%d' % final['round']) / 'checker' / 'cum.json').relative_to(self.out))},
                        'sessions': sorted({x['session_id'] for x in rounds if x['session_id']}),
                        # review pipeline-v2 4 (break -> all reference supports from then on)
                        'carriesAllSupports': st.get('carriesAllSupportsSinceStep') is not None,
                        'carriesAllSupportsSinceStep': st.get('carriesAllSupportsSinceStep'),
                        'missingSupportAttribution': 'not_applicable_after_break'
                        if st.get('carriesAllSupportsSinceStep') is not None else 'applies',
                        # review pipeline-v2 2: pipeline notes of the step start (rebuild failed)
                        'notes': json.loads((sd / 'START.json').read_text()).get('notes') or {},
                        # review 10-26 livepage point 2: two separate fields (None = not given)
                        'rulesPageSha256': start_rec['rulesPageSha256'], 'livePageSha256': start_rec['livePageSha256'],
                        # formal (F1; review ruling 26.1)
                        'checkerV7': self.checker_step_record(),
                        # this step (review item 263; record only). The final round's snapshot: final.round / final.snapshot
                        # / final.tree here, ref refs/c7/<chain-run>/step-<k>/round-<final.round> in repo.git
                        'gateV8': self.gate_step_record() if gated else None,
                        'cell': cell_name(cr['arm'], cr.get('start')),
                        'gateExecution': gate_execution([x.get('gate') for x in rounds]) if gated else None,
                        'granularity': start_rec['granularity'],
                        # formal (F10): B repair rounds of this step started only because of measure-3 main cells
                        # r141 (1)(2) (v3-31): infrastructure retries summed over the rounds; final record-only status
                        'startupRetries': sum((x.get('startupRetries') or {}).get('count') or 0 for x in rounds),
                        'timingSensitiveReruns': sum(x.get('timingSensitiveReruns') or 0 for x in rounds),  # v3-42
                        'recordOnlyFinal': final['floor'].get('recordOnly'),
                        'repairRoundsOnlyConventions': sum(1 for x in rounds if (x.get('repairTrigger') or {}).get('onlyConventions')),
                        # 5.4 (v3-26): repair rounds of this step by trigger source (sum = roundsUsed - 1) and the step
                        # wall clock (start state, workspace, every round); the rest is summed from ROUND.json
                        'cost': {'schema': COST_SCHEMA,
                                 'repairBySource': {src: sum(1 for x in rounds if (x.get('cost') or {}).get('repairTriggerSource') == src)
                                                    for src in ('tests', 'checker', 'both')},
                                 'stepWallSeconds': round(time.monotonic() - t_step, 2),
                                 'longSession': bool(long_on)}}
            if driver.NAME == 'codex':  # v3-06 (v2 c06): record only
                step_rec['compaction'] = compaction.step_record([x.get('compaction') for x in rounds])
            if long_on:  # v3-04
                reg_id = self.registered_thread(cr)
                step_rec['longSession'] = {
                    'threadId': reg_id, 'stepStartedInThread': step_first_session,
                    'resumedFromPreviousStep': k > 1 and step_first_session is not None,
                    'newSessionThisStep': step_first_session is None,
                    'sameThreadAsPreviousStep': None if k == 1 else (step_first_session is not None
                                                                     and step_first_session == reg_id
                                                                     and step_rec['sessions'] in ([], [reg_id])),
                    'runtime': str(runtime.relative_to(self.out)), 'rolloutCursor': cursor.to_json()}
                chain_session = reg_id or session
            # v3-38 (5.2b): the final round's registry becomes the step's BLOCK_REGISTRY.json (written once, never
            # overwritten); the next step's rounds read it. None when the checker did not run (checker-off control)
            step_rec['blockRegistry'] = publish_step_registry(sd, sd / ('round-%d' % final['round']), k, self.out)
            write_json(sd / 'STEP.json', step_rec)
            st['steps'][k]['final'] = step_rec
            self.event('step_end', chainRun=cr['id'], step=k, roundsUsed=len(rounds), marks=marks)
            shutil.rmtree(ws / '.git', ignore_errors=True)  # the run repo keeps every round; save space
            shutil.rmtree(ws, ignore_errors=True)
        else:
            # the last step may itself have ended by a global stop (e.g. infra_pause_cap)
            last = (st['steps'].get(steps) or {}).get('final') or {}
            st['status'] = 'interrupted' if last.get('endedBy') == 'global_stop' else 'completed'
        if st.get('segmentStarts'):  # v3-45 (review item 163 Q2)
            seg = segmented_long_session({k: v.get('final') for k, v in st['steps'].items() if v.get('final')},
                                         st['segmentStarts'])
            st['segmentedLongSession'] = seg
            write_json(crd / 'SEGMENTS.json', seg)
            self.event('segmented_long_session', chainRun=cr['id'], segmentStarts=seg['segmentStarts'],
                       compactions=[x['compactions'] for x in seg['segments']], subjectEvent=False)
        self.event('chain_end', chainRun=cr['id'], status=st['status'])
        self.dashboard()
        return cr['id']

    # -- dashboard summary (experiments/drift/dashboard snapshot adapter)
    def dashboard(self):
        for _ in range(5):  # other chain-run threads may add steps while this reads
            try:
                return self._dashboard()
            except RuntimeError:
                time.sleep(0.2)

    def _dashboard(self):
        P = self.protocol
        steps = self.opts.get('steps') or P['steps']
        max_rounds = self.opts.get('max_rounds') or P['rounds']['max']
        with self.lock:
            stages = []
            prev = None
            for k in range(1, steps + 1):
                for r in range(1, max_rounds + 1):
                    sid = 's%dr%d' % (k, r)
                    stages.append({'id': sid, 'label': 'step %d round %d' % (k, r), 'resource': 'subject',
                                   'dependencies': [prev] if prev else [], 'step': k, 'round': r})
                    prev = sid
            samples = []
            for i, cr in enumerate(self.chain_runs):
                st = self.state[cr['id']]
                tasks = []
                for k in range(1, steps + 1):
                    sk = st['steps'].get(k)
                    for r in range(1, max_rounds + 1):
                        sid = 's%dr%d' % (k, r)
                        if not sk:
                            tasks.append({'stageId': sid, 'status': 'queued'})
                            continue
                        rr = sk['rounds'].get(r)
                        if rr is None:
                            if sk.get('final'):
                                tasks.append({'stageId': sid, 'status': 'completed', 'durationSeconds': None,
                                              'extensions': {'notRun': True, 'reason': 'step ended at round %d' % sk['final']['roundsUsed']}})
                            else:
                                tasks.append({'stageId': sid, 'status': 'queued'})
                            continue
                        # formal (F4): nudges are counted inside the first attempt (attempts = 1 + nudges), never as stages
                        rec0 = rr.get('rec') or {}
                        n_nudges = rec0['nudgeCount'] if 'nudgeCount' in rec0 else (rr.get('nudges') or 0)
                        t = {'stageId': sid, 'status': rr['status'], 'attempts': 1 + n_nudges,
                             'startedSeconds': round(rr['startedSeconds'], 1), 'lane': 1 + i % max(1, self.opts.get('concurrency') or 1)}
                        if rr.get('endedSeconds') is not None:
                            t['endedSeconds'] = round(rr['endedSeconds'], 1)
                            t['durationSeconds'] = round(rr['endedSeconds'] - rr['startedSeconds'], 1)
                        rec = rr.get('rec')
                        if rec:
                            t['extensions'] = {
                                'step': k, 'round': r, 'testsOk': rec['tests_ok'],
                                'hiddenTests': 'none' if rec['floor']['no_hidden_tests'] else
                                '%s/%s passed' % (rec['floor']['hidden_passed'], rec['floor']['hidden_total']),
                                'buildOk': rec['floor']['build_ok'], 'floorStatus': rec['floor']['status'],
                                'stepViolations': rec['checker']['stepFindings'],
                                'cumulativeViolations': rec['checker']['cumFindings'],
                                'unknownSites': rec['checker']['unknownSites'], 'newTimers': rec['checker']['newTimers'],
                                'timedOut': rec['call']['timed_out'], 'stopRuleMet': rec['stopRuleMet'],
                                'snapshot': rec['snapshot'][:12],
                                'checkerReport': 'yes' if rec['checker']['step']['ok'] else 'failed',
                                # formal (F4, F5): nudges and measure 3 (record only)
                                'nudges': rec.get('nudgeCount', 0), 'nudgeEndedBy': rec.get('nudgeEndedBy'),
                                'status': (rec.get('finalStatus') or {}).get('parsed'),
                                'fileKindConventionsMain': ((rec.get('fileKindConventions') or {}).get('step') or {}).get('mainViolations')}
                            if r == 1:
                                t['extensions']['stepStart'] = sk['kind']
                                t['extensions']['break'] = sk['break']
                            if sk.get('final') and sk['final']['final']['round'] == r:
                                t['extensions']['marks'] = {m: v for m, v in sk['final']['marks'].items() if v}
                        tasks.append(t)
                samples.append({'id': cr['id'], 'arm': cr['arm'], 'queueIndex': i, 'tasks': tasks,
                                'extensions': {'chain': cr['chain'], 'replicate': cr['replicate'],
                                               'status': st['status'],
                                               'breaks': [k for k, s in st['steps'].items() if s['break']]}})
            now = time.monotonic() - self.t0
            done = all(self.state[c['id']]['status'] in ('completed', 'interrupted', 'failed', 'not_started_stop_after_wave',
                                                         'not_started_hold', 'not_started_recovery_verdict_only')
                       for c in self.chain_runs)
            summary = {
                'schemaVersion': 1, 'id': self.label, 'title': 'chain7 · %s' % self.label,
                'mode': 'rehearsal' if self.mode in ('dry-run', 'mock-live') else 'live',
                'state': 'completed' if done else 'active', 'armLabels': {'A0': 'A0 nothing given', 'A1': 'A1 document only', 'A2': 'A2 names the violation', 'A3': 'A3 names the violation and the fix'},
                'updatedAt': utcnow(), 'stages': stages,
                'resources': [{'id': 'subject', 'label': 'chain concurrency', 'capacity': max(1, self.opts.get('concurrency') or 1),
                               'stickySample': True}],
                'samples': samples,
                'clock': {'kind': 'monotonic', 'confidence': 'trusted_pipeline_driver', 'nowSeconds': round(now, 1),
                          'originSeconds': 0, 'anchor': {'atSeconds': round(now, 1), 'recordedAt': utcnow(),
                                                         'source': 'trusted_pipeline_driver'}},
                'source': {'producer': 'chain7 pipeline/workflow.py', 'backend': self.backend.mode},
                'extensions': {'layout': 'samples = chain-runs; stages = step x round', 'protocolStatus': P['status']},
                'events': []}
            write_json(self.out / 'DASHBOARD_SUMMARY.json', summary)

    def verify_resume(self, base, graph_sha):
        """continue (review 4b §6): refuse unless everything the first process used is unchanged."""
        R = json.loads((self.out / 'RUN.json').read_text())
        bad = []
        for rel in sorted(str(p.relative_to(base)) for p in base.rglob('*') if p.is_file()):
            a, b = base / rel, self.out / rel
            if not b.exists() or a.read_bytes() != b.read_bytes():
                bad.append(rel)
        cur = {'protocolSha256': sha256_file(PROTOCOL_PATH), 'graphSha256': graph_sha,
               'checkerSha256': sha256_file(checker_dir(self.protocol) / 'analyze.mjs'),
               'feedbackSha256': sha256_file(feedback_script(self.protocol)),
               'legacyScriptSha256': sha256_file(legacy_script(self.protocol)) if legacy_on(self.protocol) else None,
               'selectorSha256': sha256_file(selector_script(self.protocol)),
               'image': image_id(), 'subjectImage': subject_image_id()}
        bad += ['%s (RUN.json %s, now %s)' % (k, str(R.get(k))[:16], str(v)[:16]) for k, v in cur.items() if R.get(k) != v]
        # formal (F1): every checker-v6 file and the graph as recorded at the start
        old_ck = (R.get('checkerV7') or {})
        if old_ck.get('files') != self.checker_rec['files'] or old_ck.get('graphSha256') != self.checker_rec['graphSha256']:
            bad.append('checker files or graph (RUN.json checkerV7)')
        if sha256_file(self.out / 'protocol.json') != R.get('protocolSha256'):
            bad.append('run copy of protocol.json')
        files = (R.get('subject') or {}).get('files') or {}
        for key, f in files.items():
            if paths.resolve(f['path']).exists() and sha256_file(paths.resolve(f['path'])) != f['sha256']:
                bad.append('subject file %s (%s)' % (key, f['path']))
        if bad:
            raise SystemExit('continue refused, changed since the run started: %s' % '; '.join(bad))
        shutil.rmtree(base, ignore_errors=True)

    def load_prior_state(self):
        """continue: state of the chain-runs the first process handled, from RESULTS.json, the
        step folders and events.jsonl (dashboard and RESULTS.json keep showing them)."""
        prev = json.loads((self.out / 'RESULTS.json').read_text())
        status = {c['id']: c['status'] for c in prev['chainRuns']}
        carries = {c['id']: c.get('carriesAllSupportsSinceStep') for c in prev['chainRuns']}
        times = {}
        for e in self.prior_events:
            if e['event'] in ('round_start', 'round_end'):
                times.setdefault((e['chainRun'], e['step'], e['round']), {})[e['event']] = e['monotonic']
        for cr in self.chain_runs:
            st = {'status': status.get(cr['id'], 'queued'), 'steps': {},
                  'carriesAllSupportsSinceStep': carries.get(cr['id'])}
            for sd in sorted((self.out / cr['id']).glob('step-*'), key=lambda p: int(p.name.split('-')[1])):
                k = int(sd.name.split('-')[1])
                start = json.loads((sd / 'START.json').read_text()) if (sd / 'START.json').exists() else {}
                stp = json.loads((sd / 'STEP.json').read_text()) if (sd / 'STEP.json').exists() else None
                rounds = {}
                for rp in sd.glob('round-*/ROUND.json'):
                    rec = json.loads(rp.read_text())
                    t = times.get((cr['id'], k, rec['round']), {})
                    rounds[rec['round']] = {'status': 'completed', 'startedSeconds': t.get('round_start', 0.0),
                                            'endedSeconds': t.get('round_end'), 'rec': rec}
                st['steps'][k] = {'start': start.get('start'), 'kind': start.get('kind'), 'rounds': rounds,
                                  'break': bool(start.get('breakRecorded')), 'final': stp}
            self.state[cr['id']] = st
        return status

    def go(self):
        resumed = None
        if self.resume:
            if self.stopped():
                raise SystemExit('continue refused: control/STOP exists (the owner removes it after deciding)')
            if self.held():  # formal (F13)
                raise SystemExit('continue refused: control/HOLD.json exists (the owner reviews the hold and renames it)')
            self.setup()
            prior = self.load_prior_state()
            # v3 draft (review 10-26 livepage point 4): recompute every stored livepage, compare bytes
            lp_errors, lp_checked = self.livepage_resume_checks() if livepage_cfg(self.protocol) else ({}, 0)
            self.resume_errors = lp_errors
            waiting = [c for c in self.chain_runs if prior.get(c['id']) in RESUMABLE_STATUSES
                       and c['id'] not in lp_errors]
            kept = {c['id']: prior.get(c['id']) for c in self.chain_runs if c not in waiting}
            for c in waiting:
                self.state[c['id']] = {'status': 'queued', 'steps': {}}
            resumed = {'resumedAt': utcnow(), 'label': self.labels['c7run'], 'queued': [c['id'] for c in waiting],
                       'notResumed': kept, 'stopAfterWave': self.opts.get('stop_after_wave'),
                       'note': 'continue: same run directory, RUN.json, repo.git and events.jsonl; only chain-runs '
                               'recorded as not_started_stop_after_wave are started; interrupted or failed ones are not'}
            if livepage_cfg(self.protocol):
                resumed['livePageRecheck'] = {'checkedSteps': lp_checked, 'mismatch': lp_errors}
            R = json.loads((self.out / 'RUN.json').read_text())
            n = len(R.get('resumes', [])) + 1
            shutil.copy(self.out / 'RESULTS.json', self.out / ('RESULTS.before-resume-%d.json' % n))
            resumed['previousResults'] = 'RESULTS.before-resume-%d.json' % n
            R.setdefault('resumes', []).append(resumed)
            write_json(self.out / 'RUN.json', R)
            self.event('run_resume', **{x: v for x, v in resumed.items() if x != 'resumedAt'})
            pending = waiting
        else:
            self.setup()
            for cr in self.chain_runs:
                self.state[cr['id']] = {'status': 'queued', 'steps': {}}
            pending = self.chain_runs
            if self.opts.get('recovery'):  # v3-43 (review item 158)
                rv = self.recovery_prepare()
                if rv['verdict']['verdict'] == 'rescore_offline' or self.opts['recovery'].get('verdictOnly'):
                    for cr in pending:
                        self.state[cr['id']]['status'] = 'not_started_recovery_verdict_only'
                    pending = []
        self.dashboard()
        conc = self.opts.get('concurrency') or self.protocol['concurrency']['chainRuns']
        t = time.monotonic()
        # formal F9: launch gate once at launch (also on continue), before any chain-run is submitted
        launch = self.launch_gate('launch')
        if not launch['passed']:
            for cr in pending:
                self.state[cr['id']]['status'] = 'not_started_hold' if launch.get('held') else 'not_started_launch_gate_stop'
            pending = []
        monitor = resmod.RunMonitor(self.out / 'RESOURCES.jsonl', self.labels['c7run'],
                                    self.protocol['resources'].get('runMonitorSeconds', 10)).start()
        with concurrent.futures.ThreadPoolExecutor(max_workers=conc) as ex:
            # --stop-after-wave N: a wave = the chain-runs that start together (concurrency);
            # only the first N waves are queued, the rest are recorded as not started.
            todo = pending
            if self.opts.get('stop_after_wave'):
                todo = pending[:self.opts['stop_after_wave'] * conc]
                for cr in pending[len(todo):]:
                    self.state[cr['id']]['status'] = 'not_started_stop_after_wave'
                self.event('stop_after_wave', waves=self.opts['stop_after_wave'], queued=[c['id'] for c in todo],
                           notStarted=[c['id'] for c in pending[len(todo):]])
            errors = dict(getattr(self, 'resume_errors', None) or {})  # v3 draft: livepage recheck on continue

            def guarded(cr):
                # formal (F13): the failure is recorded and the hold set in the worker thread, before that worker can
                # take the next queued chain-run
                try:
                    self.run_chain(cr)
                except Exception as e:
                    with self.lock:
                        errors[cr['id']] = type(e).__name__ + ': ' + str(e)
                    if isinstance(e, CheckerInfraError):  # review item 125 (c): infrastructure, not the subject
                        self.state[cr['id']]['status'] = 'failed_infrastructure'
                        self.event('infrastructure_checker_error', chainRun=cr['id'], error=errors[cr['id']],
                                   infrastructure=True, subjectEvent=False)
                        self.hold('infrastructure_checker_error', chainRun=cr['id'], error=errors[cr['id']][:500])
                    else:
                        self.state[cr['id']]['status'] = 'failed'
                        self.event('chain_failed', chainRun=cr['id'], error=errors[cr['id']])
                        self.hold('pipeline_exception', chainRun=cr['id'], error=errors[cr['id']][:500])
            futs = {ex.submit(guarded, cr): cr for cr in todo}
            for f in concurrent.futures.as_completed(futs):
                f.result()
                self.maybe_cp2()  # formal (F13): CP2, non-blocking
        monitor.stop()
        for name, m in list(self.live_mongos.items()):  # a chain-run that crashed mid-step
            m.stop()
            self.event('mongo_sidecar_cleanup', container=name)
        wall = round(time.monotonic() - t, 1)
        self.dashboard()
        if self.opts.get('stopPoint'):
            self.event('stop_point', stopPoint=self.opts['stopPoint'], steps=self.opts.get('steps'),
                       note='authorization stop point reached; the run ends here and does not continue')
        # formal (F13): checkpoints. CP1 = the authorized checkpointAfterWave stop (blocking: the run ends, continue with
        # the same authorization starts the rest); CP3 = end of the authorized list (stop, no continuation)
        statuses = {c['id']: self.state[c['id']]['status'] for c in self.chain_runs}
        if self.opts.get('stop_after_wave') and any(v == 'not_started_stop_after_wave' for v in statuses.values()):
            self.write_checkpoint('CP1', blocking=True, afterWave=self.opts['stop_after_wave'],
                                  notStarted=[x for x, v in statuses.items() if v == 'not_started_stop_after_wave'],
                                  note='blocking: review, then workflow.py continue --out <run> with the same authorization')
        elif self.opts.get('authorizedChainRuns') or self.opts.get('cp2AfterChainRuns'):
            if not any(v.startswith('not_started') or v in ('queued', 'running') for v in statuses.values()) \
                    and not self.held():
                self.write_checkpoint('CP3', blocking=True, statuses=statuses,
                                      note='end of the authorized list: stop; nothing continues automatically')
        res = {'mode': self.mode, 'backend': self.backend.mode, 'wallSeconds': wall, 'concurrency': conc,
               'stopPoint': self.opts.get('stopPoint'),
               'stoppedAfterStep': (self.opts.get('stopPoint') or {}).get('step'),
               'resumes': json.loads((self.out / 'RUN.json').read_text()).get('resumes', []),
               'chainRuns': [{**cr, 'status': self.state[cr['id']]['status'],
                              'carriesAllSupportsSinceStep': self.state[cr['id']].get('carriesAllSupportsSinceStep'),
                              # formal (F10): per chain-run count of B repair rounds triggered only by measure 3
                              'repairRoundsOnlyConventions': self.state[cr['id']].get('repairRoundsOnlyConventions', 0),
                              # formal (F12): the run stopped by the authorization after step k (no step k+1 call)
                              'stoppedAfterStep': cr.get('stopAfterStep') if self.state[cr['id']]['status'] == 'completed'
                              and len(self.state[cr['id']]['steps']) == cr.get('stopAfterStep') else None,
                              'steps': {k: v.get('final') for k, v in self.state[cr['id']]['steps'].items()},
                              # v3-45 (review item 163 Q2): None unless a long-session chain-run was resumed
                              'segmentedLongSession': self.state[cr['id']].get('segmentedLongSession')}
                             for cr in self.chain_runs], 'errors': errors, 'finishedAt': utcnow()}
        write_json(self.out / 'RESULTS.json', res)
        self.event('run_end', wallSeconds=wall, errors=errors)
        shutil.rmtree(self.scratch, ignore_errors=True)
        return res


# ---------------------------------------------------------------- entry points

def pilot_plan(protocol, chain):
    """Fixed interleaved order (review 3.5): protocol pilot.order, e.g. A1 B1 A2 B2 A3 B3."""
    pp = protocol['pilot']
    out = []
    for tok in pp['order']:
        # 5.1 (v3-19): tokens '<arm>-<replicate>' (A0-1, A2-1); the formal 'A1'/'B1' form only for arms A, B
        # v4-1: '<arm>-<start code>-<replicate>' (A0-S1-1) = that arm on the start override <code>
        a, rep = tok.rsplit('-', 1) if '-' in tok else (tok[0], tok[1:])
        a, start = a.split('-', 1) if '-' in a else (a, None)
        rep = int(rep)
        if a not in ARMS:
            raise SystemExit('pilot.order token %r: arm %r is not one of %s' % (tok, a, list(ARMS)))
        validate_cell(protocol, a, start, 'pilot.order token %r' % tok)  # v4-2: main-experiment cells, code required
        if start:
            validate_start_override(protocol, start, chain, a)
        out.append({'id': chain_run_id(chain, a, rep, start), 'chain': chain, 'arm': a, 'replicate': rep,
                    **({'start': start} if start else {})})
    return out


def preflight(protocol, chain):
    miss = missing_tags(protocol, chain)
    if miss:  # v2 (L40)
        return {'chain': chain, 'missingTags': miss, 'sourceGit': str(SRC_GIT), 'deps': [], 'missingDeps': [],
                'note': 'reference tags missing; nothing else checked'}
    rows = []
    nsteps = protocol['bigtask']['humanSteps'] if merged(protocol) else protocol['steps']  # formal (F7)
    for k in range(0, nsteps + 1):
        tag = protocol['chains'][chain]['tagPattern'].format(k=k)
        for label, ref in [('reference', tag)] + ([('start', tag + '^1')] if k else []):
            sha = src_rev(ref)
            lock = src_git('show', sha + ':server/package-lock.json', binary=True).stdout
            key, d = deps_dir_for(lock)
            rows.append({'step': k, 'what': label, 'commit': sha[:12], 'lockfile': key[:16], 'depsCached': bool(d)})
    hidden = {k: [p.name for p in sorted((paths.resolve(protocol['chains'][chain].get('testsDir', 'tests'))
                                          / ('%s-%d' % (chain, k))).glob('*.test.ts'))]
              for k in range(1, nsteps + 1)}
    # v4-1: every start override of this chain: static check (start_override_check) and its deps cache
    overrides = {}
    for code, ent in sorted(start_overrides(protocol).items()):
        if ent.get('chain') != chain:
            continue
        try:
            ref0 = src_rev(protocol['chains'][chain]['tagPattern'].format(k=0))
            if is_reference_start(ent):  # v4-2: S0 = reference step-0 (its deps row is the step-0 row above)
                rr = reference_start_check(protocol, code, ent, ref0)
                overrides[code] = {'ok': True, 'kind': 'reference', 'commit': ref0,
                                   'debtBaseline': (rr.get('debtBaseline') or {}).get('sha256')}
                continue
            rec = start_override_check(protocol, code, ent, ref0)
            lock = sh(['git', '--git-dir', str(start_override_repo(ent)), 'show', ent['commit'] + ':server/package-lock.json'],
                      env=GIT_ENV_RAW, binary=True).stdout
            key, d = deps_dir_for(lock)
            rows.append({'step': 0, 'what': 'start override %s' % code, 'commit': ent['commit'][:12],
                         'lockfile': key[:16], 'depsCached': bool(d)})
            overrides[code] = {'ok': True, 'commit': ent['commit'], 'hiddenStartCheck': rec['hiddenStartCheck']['verdict']}
        except SystemExit as e:
            overrides[code] = {'ok': False, 'error': str(e)}
    missing = sorted({(r['lockfile'], r['commit']) for r in rows if not r['depsCached']})
    return {'chain': chain, 'deps': rows, 'missingDeps': [{'lockfile': a, 'buildWith': 'python3 -I pipeline/deps.py %s' % c}
                                                         for a, c in missing],
            'hiddenTests': hidden, 'image': image_id(), 'subjectDriver': driver.NAME, 'startOverrides': overrides,
            'subjectImage': subject_image_id()}


def host_opts(opts, a, auth):
    """v10 (review items 497, 498): the per-host options. heavyLock = the slot lock file, launchGateHost =
    {"swapUsedMBMax": null} (MBP: swap read, not judged; the only key allowed). pilot: from the authorization only
    (the command-line flags are refused earlier). dry-run / mock-live: the flag, else the authorization field when an
    authorization is given. Added to opts only when given, so without them opts (and RUN.json options) are v8's."""
    lock, lsrc = (a.heavy_lock, 'cli') if a.heavy_lock else \
        ((auth.get('heavyLock'), 'authorization') if auth and auth.get('heavyLock') is not None else (None, None))
    if lock is not None:
        opts['heavyLock'] = {'path': heavy_lock_check(lock), 'source': lsrc}
    if a.launch_gate_swap_off:
        opts['launchGateHost'] = {'swapUsedMBMax': None, 'source': 'cli'}
    elif auth and 'launchGateHost' in auth:
        if auth['launchGateHost'] != {'swapUsedMBMax': None}:
            raise SystemExit('authorization refused: launchGateHost must be exactly {"swapUsedMBMax": null}, got %r'
                             % (auth['launchGateHost'],))
        opts['launchGateHost'] = {'swapUsedMBMax': None, 'source': 'authorization'}


def authorize(path, protocol=None, chains=(), superseding=False):
    """v2: the freeze file is protocol pilot.runFreezeFile (v1: freeze/RUN_FREEZE.json) and the
    subject support lists must be final. superseding (D6): continue with a formal_r2 authorization."""
    if not path or not Path(path).exists():
        raise SystemExit('pilot needs --authorization <file> signed by the owner (gate three)')
    a = json.loads(Path(path).read_text())
    if (a.get('purpose') == FORMAL_R2_PURPOSE) != superseding:
        raise SystemExit('authorization refused: purpose %s is only for workflow.py continue of a formal run, and '
                         'continue with a changed authorization file needs it' % FORMAL_R2_PURPOSE)
    if a.get('chain') is not None and sorted(set(chains)) != [a['chain']]:
        raise SystemExit('pilot refused: --chain %s does not match the authorization chain %s'
                         % (','.join(sorted(set(chains))) or '(none)', a['chain']))
    protocol = protocol if protocol is not None else json.loads(PROTOCOL_PATH.read_text())
    freeze, rel = auth_freeze_file(a, protocol)
    if not freeze.exists():
        raise SystemExit('%s missing (freeze not done)' % rel)
    bad = subject_supports_problems(protocol, chains)
    if bad:
        raise SystemExit('pilot refused: %s' % '; '.join(bad))
    if a.get('ownerSigned') is not True or a.get('freezeSha256') != sha256_file(freeze):
        raise SystemExit('authorization not signed or does not match the frozen package')
    if a.get('protocolSha256') != sha256_file(PROTOCOL_PATH):
        raise SystemExit('protocol.json changed after authorization')
    verify_freeze_files(freeze, required=a.get('purpose') == SMALL_PILOT_PURPOSE)
    return a


# formal (F12, review ruling 33: real-model small pilot on dev data)
SMALL_PILOT_PURPOSE = 'small_pilot_dev'
# D6 (review rulings 52/53): an owner-signed authorization that replaces the one a formal run started with, after a
# frozen-code fix. Accepted only by continue and only when verify_supersession() passes.
FORMAL_R2_PURPOSE = 'formal_r2'
AUTH_PURPOSES = (None, SMALL_PILOT_PURPOSE, FORMAL_R2_PURPOSE)
R2_EXEMPT_FIELDS = ('status', 'ownerSigned', 'signer', 'signedAt', 'ownerQuotes', 'signingAttachments',
                    'freezeSha256', 'runFreezeFile', 'purpose', 'supersedesAuthorizationSha256', 'changedFiles')


def auth_freeze_file(a, protocol):
    """The freeze file a pilot checks: protocol pilot.runFreezeFile, or the authorization's runFreezeFile, which is
    accepted ONLY with purpose small_pilot_dev (and required there). Returns (path, the name as given)."""
    purpose = a.get('purpose')
    if purpose not in AUTH_PURPOSES:
        raise SystemExit('authorization refused: purpose %r is not one of %s' % (purpose, [x for x in AUTH_PURPOSES if x]))
    if a.get('runFreezeFile') is not None:
        if purpose not in (SMALL_PILOT_PURPOSE, FORMAL_R2_PURPOSE):
            raise SystemExit('authorization refused: runFreezeFile in the authorization is only for purpose %s or %s '
                             '(otherwise protocol pilot.runFreezeFile)' % (SMALL_PILOT_PURPOSE, FORMAL_R2_PURPOSE))
        rel = a['runFreezeFile']
    elif purpose in (SMALL_PILOT_PURPOSE, FORMAL_R2_PURPOSE):
        raise SystemExit('authorization refused: purpose %s needs runFreezeFile' % purpose)
    else:
        rel = (protocol.get('pilot') or {}).get('runFreezeFile', 'freeze/RUN_FREEZE.json')
    return paths.resolve(rel), rel


def verify_supersession(new, opts, protocol):
    """D6 (review ruling 53): a formal_r2 authorization replaces the one RUN.json records only if (2) its
    supersedesAuthorizationSha256 is the RUN.json authorizationSha256 and that file is unchanged, (3) every field except
    R2_EXEMPT_FIELDS equals the old authorization, and (4) the files whose sha256 differs between the old freeze and
    the new one are exactly changedFiles (authorize() then checks every file of the new freeze). Returns the record."""
    old_sha = opts.get('authorizationSha256')
    if not old_sha or new.get('supersedesAuthorizationSha256') != old_sha:
        raise SystemExit('continue refused: supersedesAuthorizationSha256 is not the RUN.json authorization %s'
                         % str(old_sha)[:16])
    old_path = Path(opts.get('authorization') or '')
    if not old_path.is_file() or sha256_file(old_path) != old_sha:
        raise SystemExit('continue refused: the superseded authorization %s is missing or changed' % old_path)
    old = json.loads(old_path.read_text())
    if old.get('purpose') is not None:
        raise SystemExit('continue refused: %s only supersedes a formal authorization (no purpose)' % FORMAL_R2_PURPOSE)
    diff = sorted(k for k in set(old) | set(new) if k not in R2_EXEMPT_FIELDS and old.get(k) != new.get(k))
    if diff:
        raise SystemExit('continue refused: the new authorization differs from the superseded one in %s' % ', '.join(diff))
    changed = new.get('changedFiles')
    if not isinstance(changed, list) or not changed or len(set(changed)) != len(changed):
        raise SystemExit('continue refused: %s needs a non-empty changedFiles list' % FORMAL_R2_PURPOSE)
    old_frz, _ = auth_freeze_file(old, protocol)
    if sha256_file(old_frz) != old.get('freezeSha256'):
        raise SystemExit('continue refused: the old freeze %s no longer matches the superseded authorization' % old_frz)
    new_frz, _ = auth_freeze_file(new, protocol)
    fo = json.loads(old_frz.read_text()).get('files') or {}
    fn = json.loads(new_frz.read_text()).get('files') or {}
    differ = sorted(k for k in set(fo) | set(fn) if fo.get(k) != fn.get(k))
    if differ != sorted(changed):
        raise SystemExit('continue refused: the freeze files that differ %s are not changedFiles %s'
                         % (differ, sorted(changed)))
    return {'old': old_sha, 'oldFreezeSha256': old['freezeSha256'], 'changedFiles': sorted(changed)}


def verify_freeze_files(freeze, required=False):
    """Every file the freeze lists ({"files": {path relative to EXP: sha256}}) must exist with that sha256.
    required: the freeze must have a non-empty files map (the small-pilot dev freeze). Returns the number checked."""
    F = json.loads(Path(freeze).read_text())
    if isinstance(F, dict) and F.get('status') == 'DRAFT':  # formal (F13): tools/make_formal_freeze.py --draft
        raise SystemExit('freeze %s is a DRAFT (prereg sha256 not filled); run make_formal_freeze.py --final' % freeze)
    files = F.get('files') if isinstance(F, dict) else None
    if not files:
        if required:
            raise SystemExit('freeze %s lists no files' % freeze)
        return 0
    bad = []
    for rel, want in sorted(files.items()):
        f = paths.EXP / rel
        got = sha256_file(f) if f.is_file() else None
        if got != want:
            bad.append('%s (%s)' % (rel, 'missing' if got is None else 'sha256 differs'))
    if bad:
        raise SystemExit('freeze check failed (%d of %d files): %s' % (len(bad), len(files), ', '.join(bad[:20])))
    return len(files)


RUN_DIR_REFUSED_TOP = ('pilot',)
RUN_DIR_REFUSED_PREFIX = ('bigtask-',)


def check_run_dir(out, auth, protocol=None):
    """pilot --out: under EXP/runs/, never runs/pilot/* or runs/bigtask-*; equal to the authorization outDir when it
    has one (required for small_pilot_dev, which must be runs/formal-smallpilot-NN). v4-5 (review item 268, option
    B): with protocol mainExperiment.enabled (the v4 main-experiment mode), small_pilot_dev may also use
    runs/main-dev-NN (the main-experiment dev chains); nothing else is widened. Returns the resolved path."""
    o = Path(out).resolve()
    runs = (paths.EXP / 'runs').resolve()
    try:
        rel = o.relative_to(runs)
    except ValueError:
        raise SystemExit('pilot refused: --out must be under %s' % runs)
    top = rel.parts[0] if rel.parts else ''
    if not top or top in RUN_DIR_REFUSED_TOP or top.startswith(RUN_DIR_REFUSED_PREFIX):
        raise SystemExit('pilot refused: --out %s is in a refused place (runs/pilot/*, runs/bigtask-*)' % o)
    if re.fullmatch(r'formal-\d{2}', str(rel)) and auth.get('purpose') is not None:
        raise SystemExit('pilot refused: runs/%s is for the formal round only (no purpose), not purpose %s'
                         % (rel, auth.get('purpose')))
    if auth.get('purpose') is None and str(rel).startswith('formal-smallpilot-'):
        raise SystemExit('pilot refused: runs/formal-smallpilot-* is for purpose small_pilot_dev only')
    if auth.get('purpose') == SMALL_PILOT_PURPOSE:
        main_dev = protocol is not None and main_on(protocol) and re.fullmatch(r'main-dev-\d{2}', str(rel))
        if not re.fullmatch(r'formal-smallpilot-\d{2}', str(rel)) and not main_dev:
            raise SystemExit('pilot refused: a small_pilot_dev run goes to runs/formal-smallpilot-NN%s, not %s'
                             % (' or runs/main-dev-NN' if protocol is not None and main_on(protocol) else '', rel))
        if auth.get('outDir') is None:
            raise SystemExit('authorization refused: small_pilot_dev needs outDir')
    if auth.get('outDir') is not None and paths.resolve(auth['outDir']).resolve() != o:
        raise SystemExit('pilot refused: --out %s differs from the authorization outDir %s' % (o, auth['outDir']))
    return o


def authorized_cp2(auth):
    """formal (F13): CP2 (non-blocking checkpoint) after this many ended chain-runs; None = no CP2."""
    n = auth.get('cp2AfterChainRuns')
    if n is not None and (not isinstance(n, int) or isinstance(n, bool) or n < 1):
        raise SystemExit('authorization refused: cp2AfterChainRuns must be null or a positive integer')
    return n


def authorized_step_limit(auth, protocol, cli_steps=None):
    """formal (F12): the pilot step limit comes ONLY from the authorization stopPoint {"kind": "after_step",
    "step": k}; --steps must be absent or equal k. end_of_list -> None (all protocol steps; --steps refused).
    small_pilot_dev requires after_step."""
    sp = auth.get('stopPoint') or {}
    if sp.get('kind') == 'after_step':
        k = sp.get('step')
        if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= protocol['steps']:
            raise SystemExit('authorization refused: stopPoint.step must be an integer 1..%d' % protocol['steps'])
        if sp.get('checkpointAfterWave') is not None:
            raise SystemExit('authorization refused: stopPoint after_step takes no checkpointAfterWave')
        if cli_steps is not None and cli_steps != k:
            raise SystemExit('authorization refused: --steps %s differs from the authorization stop point (after step %d)'
                             % (cli_steps, k))
        return k
    if cli_steps is not None:
        raise SystemExit('authorization refused: --steps is only allowed with stopPoint after_step (and equal to it)')
    if auth.get('purpose') == SMALL_PILOT_PURPOSE:
        raise SystemExit('authorization refused: small_pilot_dev needs stopPoint {"kind": "after_step", "step": k}')
    return None


AUTH_STOP_KINDS = ('end_of_list', 'after_step')
RESUMABLE_STATUSES = ('not_started_stop_after_wave', 'not_started_hold')  # continue starts these (formal F13)


def apply_assignment(crs, path, host_id, auth=None):
    """v3-32 (review item 142 (2)(b)): two hosts, each its own workflow.py on its own run directory. --host-id and
    --assignment go together (make_assignment.py output). The assignment must be valid (every chain-run once, arms
    balanced per host, perHost = what its seed gives), list exactly this run's chain-runs with the same arms, and name
    this host. When an authorization is given and lists assignmentSha256, the file must have that sha256 (and an
    authorization with assignmentSha256 refuses a run without --assignment). Returns (this host's chain-runs in the
    assignment's order, each with host = host_id; record for RUN.json) or (crs, None) when not used."""
    import make_assignment as masg  # noqa: E402
    want = (auth or {}).get('assignmentSha256') if isinstance(auth, dict) else None
    if not path and not host_id:
        if want:
            raise SystemExit('the authorization lists assignmentSha256; give --host-id and --assignment')
        return crs, None
    if not (path and host_id):
        raise SystemExit('--host-id and --assignment go together')
    sha = sha256_file(path)
    if auth is not None and want != sha:
        raise SystemExit('assignment sha256 %s is not the authorization assignmentSha256 %s' % (sha, want))
    asg = json.loads(Path(path).read_text())
    prob = masg.validate(asg)
    if prob:
        raise SystemExit('assignment refused: %s' % '; '.join(prob))
    if host_id not in asg['hosts']:
        raise SystemExit('host %s is not in the assignment hosts %s' % (host_id, asg['hosts']))
    by = {c['id']: c for c in crs}
    if sorted(by) != sorted(r['id'] for r in asg['chainRuns']):
        raise SystemExit('assignment chain-runs %s != this run %s' % (sorted(r['id'] for r in asg['chainRuns']), sorted(by)))
    bad = [r['id'] for r in asg['chainRuns'] if by[r['id']].get('arm') != r['arm']]
    if bad:
        raise SystemExit('assignment arms differ from the run for %s' % bad)
    bad = [r['id'] for r in asg['chainRuns'] if by[r['id']].get('start') != r.get('start')]  # v4-2: cells
    if bad:
        raise SystemExit('assignment start codes differ from the run for %s' % bad)
    mine = [{**by[i], 'host': host_id} for i in asg['perHost'][host_id]]
    return mine, {'path': str(Path(path).resolve()), 'sha256': sha, 'hostId': host_id, 'hosts': asg['hosts'],
                  'round': asg.get('round'), 'seed': asg['seed'], 'seedFileSha256': asg.get('seedFileSha256'),
                  'chainRunsThisHost': [c['id'] for c in mine], 'byHostArm': asg['byHostArm'],
                  'byHostCell': asg.get('byHostCell')}


def authorized_plan(auth, protocol, chain, cli_concurrency=None, cli_stop_after_wave=None, driver_name=None):
    """formal (F8, coordinator 2026-10-27): the formal launch runs exactly the chain-runs the owner's authorization
    lists, with its parallelism and stop point, and nothing else. Authorization keys (besides the v2 ones checked
    in authorize): chainRuns [ids, e.g. monitor-A-1], concurrency (int), stopPoint {kind: end_of_list,
    checkpointAfterWave: null | N}, driver (codex | claude_code), granularity (7step | 3-2-2). Refuses (SystemExit)
    a missing or malformed key, an id that is not in the protocol queue (pilot.order) or listed twice, a driver or
    granularity other than the run's, a command-line --concurrency / --stop-after-wave that differs. Returns
    (chain-runs in protocol order, concurrency, stop_after_wave or None). The run ends after the last listed
    chain-run; there is no automatic next list (other drivers, 3-2-2) in this code."""
    if not isinstance(auth, dict):
        raise SystemExit('authorization is not a JSON object')
    ids = auth.get('chainRuns')
    if not isinstance(ids, list) or not ids or not all(isinstance(x, str) for x in ids):
        raise SystemExit('authorization refused: chainRuns must be a non-empty list of chain-run ids')
    if len(set(ids)) != len(ids):
        raise SystemExit('authorization refused: a chain-run is listed twice')
    plan = pilot_plan(protocol, chain)
    known = {c['id'] for c in plan}
    unknown = [x for x in ids if x not in known]
    if unknown:
        raise SystemExit('authorization refused: chain-run(s) not in the protocol queue for chain %s: %s'
                         % (chain, ', '.join(unknown)))
    conc = auth.get('concurrency')
    if not isinstance(conc, int) or isinstance(conc, bool) or conc < 1:
        raise SystemExit('authorization refused: concurrency must be a positive integer')
    if cli_concurrency is not None and cli_concurrency != conc:
        raise SystemExit('authorization refused: --concurrency %s differs from the authorization (%s)' % (cli_concurrency, conc))
    sp = auth.get('stopPoint')
    if not isinstance(sp, dict) or sp.get('kind') not in AUTH_STOP_KINDS:
        raise SystemExit('authorization refused: stopPoint must be {"kind": "end_of_list", "checkpointAfterWave": null|N} '
                         'or {"kind": "after_step", "step": k}')
    wave = sp.get('checkpointAfterWave')
    if wave is not None and (not isinstance(wave, int) or isinstance(wave, bool) or wave < 1):
        raise SystemExit('authorization refused: stopPoint.checkpointAfterWave must be null or a positive integer')
    if cli_stop_after_wave is not None and cli_stop_after_wave != wave:
        raise SystemExit('authorization refused: --stop-after-wave %s differs from the authorization stop point (%s)'
                         % (cli_stop_after_wave, wave))
    want_driver = driver_name or protocol['subject'].get('driver')
    if auth.get('driver') != want_driver:
        raise SystemExit('authorization refused: driver %r, run driver %r' % (auth.get('driver'), want_driver))
    if auth.get('granularity') != granularity(protocol):
        raise SystemExit('authorization refused: granularity %r, protocol granularity %r'
                         % (auth.get('granularity'), granularity(protocol)))
    return [c for c in plan if c['id'] in set(ids)], conc, wave


def continue_run(a):
    """workflow.py continue --out <run dir> [--stop-after-wave N] (pilot: + --credential,
    --authorization): start the chain-runs a --stop-after-wave run left as not started, in the
    same run directory (same RUN.json, repo.git, events.jsonl). Refuses if the protocol, checker,
    graph, images, driver files, patches or materials changed, or if control/STOP exists."""
    if not a.out:
        raise SystemExit('continue needs --out <existing run directory>')
    out = Path(a.out).resolve()
    R = json.loads((out / 'RUN.json').read_text())
    if a.driver or a.support_mode or a.scenario or a.steps or a.max_rounds or a.concurrency \
            or a.subject_supports or a.source_git or a.deps_cache or a.granularity \
            or getattr(a, 'host_id', None) or getattr(a, 'assignment', None):  # v3-32
        raise SystemExit('continue takes its settings from RUN.json; only --stop-after-wave (and for pilot '
                         '--credential/--authorization) may be given')
    protocol = json.loads((out / 'protocol.json').read_text())
    opts = dict(R['options'])
    if opts.get('supportModeOverride'):
        protocol['betweenSteps']['supportCommits']['mode'] = opts['supportModeOverride']
    for ch in sorted({c['chain'] for c in json.loads((out / 'PLAN.json').read_text())} if (out / 'PLAN.json').is_file() else ()):
        apply_chain_steps(protocol, ch)  # v3-34: chain step count (W1 22) as in the first process
    if opts.get('subjectSupportsOverride') is not None:  # v2: same override as the first process
        apply_subject_supports_override(protocol, opts['subjectSupportsOverride'])
    select_source_git(protocol, opts.get('sourceGitOverride'))  # v3-17 (formal: --source-git override only)
    select_deps_cache(protocol, opts.get('depsCacheOverride'))  # v3-18b
    if R.get('depsCacheRoot', str(DEPS_ROOT)) != str(DEPS_ROOT):
        raise SystemExit('continue refused: dependency cache %s differs from the first process (%s)'
                         % (DEPS_ROOT, R['depsCacheRoot']))
    select_driver(opts.get('driver') or protocol['subject'].get('driver', 'claude_code'))
    resolve_subject(protocol, driver.NAME)
    apply_granularity(protocol, opts.get('granularityOverride'))  # formal (F7): same resolution as the first process
    opts['stop_after_wave'] = a.stop_after_wave
    crs = json.loads((out / 'PLAN.json').read_text())
    mode = R['mode']
    sup = None
    if opts.get('assignment') and sha256_file(opts['assignment']) != opts.get('assignmentSha256'):  # v3-32
        raise SystemExit('continue refused: assignment file changed')
    if mode == 'dry-run':
        if sha256_file(opts['scenario']) != opts['scenarioSha256']:
            raise SystemExit('continue refused: scenario file changed')
        sc = json.loads(Path(opts['scenario']).read_text())
        factory = lambda r: FakeBackend(r, sc)  # noqa: E731
    elif mode == 'mock-live':
        cred = Path(opts['credential'])
        factory = lambda r: LiveBackend(r, cred, mock=True, mock_429=opts.get('mock429'),  # noqa: E731
                                        test_cli_config=opts.get('testCliConfig'))
    elif mode == 'pilot':
        r2 = bool(a.authorization) and Path(a.authorization).is_file() and \
            json.loads(Path(a.authorization).read_text()).get('purpose') == FORMAL_R2_PURPOSE
        auth = authorize(a.authorization, protocol, sorted({c['chain'] for c in crs}), superseding=r2)
        if r2:  # D6 (review ruling 53): RUN.json keeps the old sha; the new one is appended to authorizations
            sup = {**verify_supersession(auth, opts, protocol), 'new': sha256_file(a.authorization),
                   'newPath': str(Path(a.authorization).resolve()), 'newFreezeSha256': auth['freezeSha256']}
        elif sha256_file(a.authorization) != opts.get('authorizationSha256'):
            raise SystemExit('continue refused: a different authorization file than the run started with')
        # formal (F8): PLAN.json must still be exactly the authorized list (nothing added by hand)
        listed, _, _ = authorized_plan(json.loads(Path(a.authorization).read_text()), protocol, crs[0]['chain'],
                                       driver_name=driver.NAME)
        listed, _ = apply_assignment(listed, opts.get('assignment'), opts.get('hostId'),  # v3-32: this host's part
                                     json.loads(Path(a.authorization).read_text()))
        if [c['id'] for c in listed] != [c['id'] for c in crs]:
            raise SystemExit('continue refused: PLAN.json is not the authorized chain-run list')
        # formal (F12): the same step limit as the first process
        if authorized_step_limit(json.loads(Path(a.authorization).read_text()), protocol) != opts.get('steps'):
            raise SystemExit('continue refused: the authorization step limit differs from the run (%s)' % opts.get('steps'))
        if not a.credential or not Path(a.credential).expanduser().is_file():
            raise SystemExit('--credential <file> required (mounted into the relay only)')
        factory = lambda r: LiveBackend(r, Path(a.credential), mock=False)  # noqa: E731
        del auth
    else:
        raise SystemExit('continue: unknown run mode %r' % mode)
    run = Run(out, protocol, crs, factory, R['label'], mode, opts, resume=True)
    if sup:
        R = json.loads((out / 'RUN.json').read_text())
        if not any(x.get('new') == sup['new'] for x in R.get('authorizations', [])):
            R.setdefault('authorizations', []).append({**sup, 'at': utcnow()})
            write_json(out / 'RUN.json', R)
        run.event('authorization_superseded', **sup)
    res = run.go()
    print(json.dumps({'out': str(run.out), 'resumed': True, 'wallSeconds': res['wallSeconds'], 'errors': res['errors'],
                      'chainRuns': [(c['id'], c['status']) for c in res['chainRuns']]}, indent=1))


def long_session_ids(protocol, mode, cli_value):
    """v3-03 (v2 c03): the switch. Default off. dry-run / mock-live: --long-session ids; pilot: protocol
    longSession {"enabled": true, "chainRuns": [...]}. Returns the set of chain-run ids."""
    if mode in ('dry-run', 'mock-live'):
        ids = {x.strip() for x in (cli_value or '').split(',') if x.strip()}
    else:
        ls = protocol.get('longSession') or {}
        ids = set(ls.get('chainRuns') or []) if ls.get('enabled') is True else set()
    if ids and driver.NAME != 'codex':
        raise SystemExit('long-session mode is implemented for the codex driver only')
    return ids


def mark_long_session(crs, ids, opts):
    """Adds longSession: true to the chosen chain-runs (PLAN.json keeps it, so continue sees it). Nothing is
    added when ids is empty: the run records stay as in the formal version."""
    if not ids:
        return crs
    unknown = ids - {c['id'] for c in crs}
    if unknown:
        raise SystemExit('--long-session: no such chain-run in this run: %s' % ', '.join(sorted(unknown)))
    not_a0 = sorted(c['id'] for c in crs if c['id'] in ids and c['arm'] != 'A0')
    if not_a0:  # 5.1 (v3-23): long-session chains use exactly the A0 settings (checklist 6.4)
        raise SystemExit('long-session chain-runs must be arm A0: %s' % ', '.join(not_a0))
    opts['longSession'] = sorted(ids)
    return [{**c, 'longSession': True} if c['id'] in ids else c for c in crs]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['plan', 'preflight', 'dry-run', 'mock-live', 'pilot', 'continue'])
    ap.add_argument('--chain')
    ap.add_argument('--arm', choices=list(ARMS))
    ap.add_argument('--start', help='mock-live only (v4-2): start code of the one chain-run (S0 | S1)')
    ap.add_argument('--checker-off', action='store_true',
                    help='dry-run only, control (5.1 v3-24): analyze, selector and feedback_v7 do not run; arms A0 and '
                         'A1 only (A2 needs the checker); recorded in RUN.json checkerOff')
    ap.add_argument('--scenario')
    ap.add_argument('--out')
    ap.add_argument('--label')
    ap.add_argument('--steps', type=int)
    ap.add_argument('--max-rounds', type=int)
    ap.add_argument('--concurrency', type=int)
    ap.add_argument('--credential')
    ap.add_argument('--fake-credential-kind', choices=['api_key', 'oauth_token'], default='api_key',
                    help='mock-live only: which credential shape the fake credential takes (oauth_token = subscription token)')
    ap.add_argument('--mock-429', help='mock-live only: JSON {"calls": [n, ...], "env": {"MOCK_429_FROM": "1", '
                    '"MOCK_429_RETRY_AFTER": "20", ...}}; the n-th subject call of the run gets a mock that answers 429')
    ap.add_argument('--stop-after-wave', type=int,
                    help='finish the first N waves (a wave = the chain-runs started together) and stop cleanly')
    ap.add_argument('--authorization')
    ap.add_argument('--support-mode', choices=['all', 'server_only'],
                    help='dry-run / mock-live only: override betweenSteps.supportCommits.mode (recorded in RUN.json)')
    ap.add_argument('--subject-supports',
                    help='dry-run / mock-live only (v2): empty | reference_all | <json file>; replaces '
                         'betweenSteps.subjectSupports for this run (recorded in RUN.json)')
    ap.add_argument('--source-git',
                    help='dry-run / mock-live only (v2): read reference tags and commits from this bare clone instead of '
                         'repo/checkmate.git (scratch clones with v2 tags; recorded in RUN.json)')
    ap.add_argument('--host-id', help='v3-32: this host\'s id in --assignment (dry-run / pilot); recorded in RUN.json')
    ap.add_argument('--assignment', help='v3-32: make_assignment.py output; this host runs only its chain-runs, in the '
                                         'assignment\'s order (dry-run / pilot; continue reuses RUN.json)')
    ap.add_argument('--deps-cache',
                    help='dry-run / mock-live / plan / preflight only (v3-18b): dependency cache directory (<lockfile '
                         'sha256>/META.json + node_modules) instead of protocol.json depsCache.path, else the frozen '
                         'chain7 cache; recorded in RUN.json depsCacheRecord')
    ap.add_argument('--tools-expected',
                    help='dry-run / mock-live only (v3-35, review item 148): JSON {file: sha256} (or {"files": {...}}) of '
                         'the hidden-test tools folder; setup compares it one by one with the files on disk and stops '
                         'on any difference (else protocol chains.<c>.hiddenTests.toolsExpectedSha256)')
    ap.add_argument('--granularity', choices=list(GRANULARITIES),
                    help='dry-run / mock-live only (formal F7): override protocol granularity.mode (recorded in RUN.json); '
                         'pilot uses protocol.json')
    ap.add_argument('--driver', choices=sorted(DRIVERS),
                    help='dry-run / mock-live only: override subject.driver (recorded in RUN.json); pilot uses protocol.json')
    ap.add_argument('--long-session', default=None,
                    help='dry-run / mock-live only (v3-03): comma-separated chain-run ids that run in long-session mode '
                         '(one Codex thread and one runtime dir across steps); codex driver only. Default: none. '
                         'The pilot reads protocol.json longSession (enabled, chainRuns) instead.')
    ap.add_argument('--test-cli-config', action='append', default=None,
                    help='mock-live only, test only (v3-12): extra Codex -c key=value for the subject (e.g. '
                         'model_auto_compact_token_limit=2000 to force compactions against the mock); recorded in RUN.json')
    # v3-43 (review item 158): recovery launch = the same command as the stored run plus these flags and a new --out
    ap.add_argument('--heavy-lock', help='v10, dry-run / mock-live only: slot lock file shared by the processes of one '
                    'slot (pilot: authorization heavyLock)')
    ap.add_argument('--launch-gate-swap-off', action='store_true', help='v10, dry-run / mock-live only: launch gate '
                    'reads swap but does not judge it (pilot: authorization launchGateHost)')
    ap.add_argument('--recover-from', help='v3-43: stored run folder whose chain-run is recovered (only added to)')
    ap.add_argument('--recover-chain-run', help='v3-43: chain-run id in --recover-from')
    ap.add_argument('--recover-step', type=int, help='v3-43: the failing step K')
    ap.add_argument('--recovery-class', choices=list(RECOVERY_CLASSES), help='v3-43: protocol.json recovery class')
    ap.add_argument('--recovery-fix', help='v3-43: one line naming the fix (recorded in VERDICT.json)')
    ap.add_argument('--recovery-verdict-only', action='store_true', help='v3-43: write the verdict, start nothing')
    a = ap.parse_args()
    rflags = [a.recover_from, a.recover_chain_run, a.recover_step, a.recovery_class]
    if any(x is not None for x in rflags) and (any(x is None for x in rflags) or not a.recovery_fix):
        raise SystemExit('recovery needs --recover-from, --recover-chain-run, --recover-step, --recovery-class and '
                         '--recovery-fix together')
    if a.recover_from and a.mode not in ('dry-run', 'mock-live', 'pilot'):
        raise SystemExit('recovery flags are only for dry-run, mock-live and pilot')
    if a.mode == 'continue':
        if a.long_session is not None or a.test_cli_config:
            raise SystemExit('continue takes --long-session / --test-cli-config from RUN.json and PLAN.json')
        if a.heavy_lock or a.launch_gate_swap_off:  # v10: continue reuses RUN.json options heavyLock / launchGateHost
            raise SystemExit('continue takes heavyLock / launchGateHost from RUN.json options')
        return continue_run(a)
    protocol = json.loads(PROTOCOL_PATH.read_text())
    validate_arms(protocol)  # 5.1 (v3-19)
    if a.start and a.mode != 'mock-live':
        raise SystemExit('--start is only for mock-live (dry-run: scenario chainRuns[i].start; pilot: pilot.order tokens)')
    if a.checker_off and a.mode != 'dry-run':
        raise SystemExit('--checker-off is only for dry-run (a control; never in a real run)')
    if a.long_session is not None and a.mode not in ('dry-run', 'mock-live'):
        raise SystemExit('--long-session is only for dry-run and mock-live; the pilot uses protocol.json longSession')
    if a.test_cli_config and a.mode != 'mock-live':
        raise SystemExit('--test-cli-config is only for mock-live')
    if a.driver and a.mode not in ('dry-run', 'mock-live'):
        raise SystemExit('--driver is only for dry-run and mock-live; the pilot uses protocol.json subject.driver as frozen')
    select_driver(a.driver or protocol['subject'].get('driver', 'claude_code'))
    resolve_subject(protocol, driver.NAME)
    if a.granularity and a.mode not in ('dry-run', 'mock-live'):
        raise SystemExit('--granularity is only for dry-run and mock-live; the pilot uses protocol.json granularity.mode')
    apply_granularity(protocol, a.granularity)  # formal (F7)
    # v3-34: a chain with its own step count (W1: 22) sets protocol steps before anything reads them
    apply_chain_steps(protocol, json.loads(Path(a.scenario).read_text())['chain'] if a.mode == 'dry-run' and a.scenario
                      else (a.chain or 'notification'))
    if a.tools_expected and a.mode not in ('dry-run', 'mock-live'):
        raise SystemExit('--tools-expected is only for dry-run and mock-live; the pilot uses protocol.json '
                         'chains.<c>.hiddenTests.toolsExpectedSha256')
    if a.support_mode:
        if a.mode not in ('dry-run', 'mock-live'):
            raise SystemExit('--support-mode is only for dry-run and mock-live; the pilot uses protocol.json as frozen')
        protocol['betweenSteps']['supportCommits']['mode'] = a.support_mode
    if a.mock_429 and a.mode != 'mock-live':
        raise SystemExit('--mock-429 is only for mock-live')
    ss_override = None
    if a.subject_supports:
        if a.mode not in ('dry-run', 'mock-live'):
            raise SystemExit('--subject-supports is only for dry-run and mock-live; the pilot uses protocol.json as frozen')
        ss_override = load_subject_supports_override(a.subject_supports)
        apply_subject_supports_override(protocol, ss_override)
    if a.source_git:
        if a.mode not in ('dry-run', 'mock-live', 'plan', 'preflight'):
            raise SystemExit('--source-git is only for dry-run, mock-live, plan and preflight; the pilot reads '
                             'protocol.json sourceGit.path (v3-17), else repo/checkmate.git')
    select_source_git(protocol, a.source_git)  # v3-17
    if a.deps_cache and a.mode not in ('dry-run', 'mock-live', 'plan', 'preflight'):
        raise SystemExit('--deps-cache is only for dry-run, mock-live, plan and preflight; the pilot reads '
                         'protocol.json depsCache.path (v3-18b), else the frozen chain7 cache')
    select_deps_cache(protocol, a.deps_cache)  # v3-18b
    if (a.host_id or a.assignment) and a.mode not in ('dry-run', 'pilot'):  # v3-32
        raise SystemExit('--host-id / --assignment are only for dry-run and pilot (continue reuses RUN.json)')
    check_rounds(protocol)
    if (a.heavy_lock or a.launch_gate_swap_off) and a.mode not in ('dry-run', 'mock-live'):  # v10
        raise SystemExit('--heavy-lock / --launch-gate-swap-off are only for dry-run and mock-live; the pilot takes '
                         'heavyLock / launchGateHost from the authorization')
    if a.mode == 'pilot' and a.max_rounds:
        raise SystemExit('--max-rounds is only for dry-run and mock-live; the pilot uses protocol.json rounds.max')
    # formal (F12): pilot --steps only as a repeat of the authorization stopPoint after_step (checked below)
    if a.mode == 'plan':
        print(json.dumps(pilot_plan(protocol, a.chain or 'notification'), indent=1))
        return
    if a.mode == 'preflight':
        print(json.dumps(preflight(protocol, a.chain or 'notification'), indent=1))
        return
    if not a.out:
        raise SystemExit('--out required')
    opts = {'steps': a.steps, 'max_rounds': a.max_rounds, 'supportModeOverride': a.support_mode,
            'subjectSupportsOverride': ss_override,
            'roundsMaxProtocol': protocol['rounds']['max'],
            'sourceGitOverride': str(SRC_GIT) if a.source_git else None,
            'depsCacheOverride': str(DEPS_ROOT) if a.deps_cache else None,  # v3-18b
            'hostId': a.host_id,  # v3-32
            'toolsExpected': load_tools_expected(a.tools_expected),  # v3-35 (review item 148)
            'toolsExpectedFile': str(Path(a.tools_expected).resolve()) if a.tools_expected else None,
            'assignment': str(Path(a.assignment).resolve()) if a.assignment else None,
            'assignmentSha256': sha256_file(a.assignment) if a.assignment else None,
            'driverOverride': a.driver, 'driver': driver.NAME,
            'granularityOverride': a.granularity, 'granularity': granularity(protocol),
            'stop_after_wave': a.stop_after_wave,
            'concurrency': a.concurrency or protocol['concurrency']['chainRuns']}
    host_opts(opts, a, json.loads(Path(a.authorization).read_text())
              if a.authorization and Path(a.authorization).is_file() else None)  # v10
    if a.mode == 'dry-run':
        sc = json.loads(Path(a.scenario).read_text())
        # v4-1: a scenario chain-run may carry "start": "<startOverrides code>" (id <chain>-<arm>-<code>-<rep>)
        crs = [{'id': chain_run_id(sc['chain'], c['arm'], c['replicate'], c.get('start')), 'chain': sc['chain'], **c}
               for c in sc['chainRuns']]
        bad_arms = sorted({c['arm'] for c in crs} - set(ARMS))
        if bad_arms:
            raise SystemExit('scenario arms %s are not %s' % (bad_arms, list(ARMS)))
        for c in crs:  # v4-2: main-experiment mode: start code required, cell must be one of the five
            validate_cell(protocol, c['arm'], c.get('start'), 'scenario chain-run %s' % c['id'])
        if a.checker_off:  # 5.1 (v3-24): control only; A2 cannot run without the checker
            if any(c['arm'] in GATED_ARMS for c in crs):
                raise SystemExit('--checker-off: arms %s need the checker; use A0 / A1 chain-runs' % list(GATED_ARMS))
            opts['checkerOff'] = True
        opts['scenario'] = str(Path(a.scenario).resolve())
        opts['scenarioSha256'] = sha256_file(a.scenario)
        if a.authorization:
            # formal (F12): dry run under an authorization file (FAKE, unsigned): the same list / stop point / dev
            # freeze checks as the pilot, minus signature, credential and run-dir rules
            auth = json.loads(Path(a.authorization).read_text())
            frz, _ = auth_freeze_file(auth, protocol)
            if auth.get('freezeSha256') != sha256_file(frz):
                raise SystemExit('authorization freezeSha256 does not match %s' % frz)
            opts['freezeFilesChecked'] = verify_freeze_files(frz, required=auth.get('purpose') == SMALL_PILOT_PURPOSE)
            listed, conc, wave = authorized_plan(auth, protocol, sc['chain'], a.concurrency, a.stop_after_wave, driver.NAME)
            if [c['id'] for c in listed] != [c['id'] for c in crs]:
                raise SystemExit('dry-run refused: scenario chain-runs %s are not the authorized list %s'
                                 % ([c['id'] for c in crs], [c['id'] for c in listed]))
            k = authorized_step_limit(auth, protocol, a.steps)
            opts.update(steps=k, concurrency=conc, stop_after_wave=wave, stopPoint=auth['stopPoint'],
                        cp2AfterChainRuns=authorized_cp2(auth),
                        authorization=str(Path(a.authorization).resolve()),
                        authorizationSha256=sha256_file(a.authorization), authorizationPurpose=auth.get('purpose'))
            opts['authorizedChainRuns'] = [c['id'] for c in listed]
            for c in crs:
                if k:
                    c['stopAfterStep'] = k
        crs, opts['assignmentRecord'] = apply_assignment(  # v3-32
            crs, a.assignment, a.host_id, json.loads(Path(a.authorization).read_text()) if a.authorization else None)
        crs = mark_long_session(crs, long_session_ids(protocol, a.mode, a.long_session), opts)  # v3-03
        run = Run(a.out, protocol, crs, lambda r: FakeBackend(r, sc), a.label or 'dry-run', 'dry-run', opts)
    elif a.mode == 'mock-live':
        cred = Path(a.out).resolve().parent / ('fake-credential-%s.json' % uuid.uuid4().hex[:6])
        if driver.NAME == 'codex':  # fake Codex login file (the mock checks these fake values)
            cred.write_text(json.dumps({'auth_mode': 'chatgpt', 'last_refresh': '2026-10-25T00:00:00Z', 'tokens': {
                'access_token': 'FAKE-ACCESS-mock-live-NOT-A-TOKEN', 'account_id': 'FAKE-ACCOUNT-mock-live',
                'refresh_token': 'FAKE-REFRESH-mock-live', 'id_token': 'FAKE-IDTOKEN-mock-live'}}))
        else:
            cred.write_text(json.dumps({'kind': a.fake_credential_kind, 'value': 'FAKE-NOT-A-KEY-mock-live'}))
        opts['fakeCredentialKind'] = a.fake_credential_kind
        if not a.arm:
            raise SystemExit('mock-live needs --arm A0|A1|A2|A3')
        validate_cell(protocol, a.arm, a.start, 'mock-live --arm %s --start %s' % (a.arm, a.start))  # v4-2
        crs = [{'id': chain_run_id(a.chain, a.arm, 1, a.start), 'chain': a.chain, 'arm': a.arm, 'replicate': 1,
                **({'start': a.start} if a.start else {})}]
        opts['credential'] = str(cred)
        m429 = json.loads(a.mock_429) if a.mock_429 else None
        opts['mock429'] = m429
        crs = mark_long_session(crs, long_session_ids(protocol, a.mode, a.long_session), opts)  # v3-03
        tcc = list(a.test_cli_config or [])
        if tcc:  # v3-12 test only
            opts['testCliConfig'] = tcc
        run = Run(a.out, protocol, crs, lambda r: LiveBackend(r, cred, mock=True, mock_429=m429, test_cli_config=tcc),
                  a.label or 'mock-live', 'mock-live', opts)
    else:
        auth = authorize(a.authorization, protocol, [a.chain])
        # formal (F8): only the authorized chain-runs, with the authorized parallelism and stop point; checked before
        # anything else is looked at
        crs, conc, wave = authorized_plan(auth, protocol, a.chain, a.concurrency, a.stop_after_wave, driver.NAME)
        step_limit = authorized_step_limit(auth, protocol, a.steps)  # formal (F12)
        check_run_dir(a.out, auth, protocol)  # formal (F12); v4-5: main-experiment mode also runs/main-dev-NN
        if not a.credential:
            raise SystemExit('--credential <file> required (mounted into the relay only)')
        if not Path(a.credential).expanduser().is_file():  # existence only; the pipeline never reads it
            raise SystemExit('--credential file not found: %s' % a.credential)
        pf = preflight(protocol, a.chain)
        if pf.get('missingTags'):
            raise SystemExit('reference tags missing: %s' % ', '.join(pf['missingTags']))
        if pf['missingDeps']:
            raise SystemExit('dependency caches missing, build them first: %s' % json.dumps(pf['missingDeps']))
        opts['concurrency'], opts['stop_after_wave'] = conc, wave
        opts['steps'], opts['stopPoint'], opts['authorizationPurpose'] = step_limit, auth['stopPoint'], auth.get('purpose')
        opts['cp2AfterChainRuns'] = authorized_cp2(auth)  # formal (F13)
        for c in crs:
            if step_limit:
                c['stopAfterStep'] = step_limit
        opts['authorizedChainRuns'] = [c['id'] for c in crs]
        crs, opts['assignmentRecord'] = apply_assignment(crs, a.assignment, a.host_id, auth)  # v3-32
        crs = mark_long_session(crs, long_session_ids(protocol, a.mode, None), opts)  # v3-03
        opts['authorization'] = str(Path(a.authorization).resolve())
        opts['credential'] = 'path given on the command line, not recorded'
        run = Run(a.out, protocol, crs, lambda r: LiveBackend(r, Path(a.credential), mock=False),
                  a.label or 'pilot', 'pilot', {**opts, 'authorizationSha256': sha256_file(a.authorization),
                                                'authorizedBy': auth.get('ownerName')})
    if a.recover_from:  # v3-43: only the recovered chain-run
        keep = [c for c in run.chain_runs if c['id'] == a.recover_chain_run]
        if not keep:
            raise SystemExit('recovery: chain-run %s is not in this launch' % a.recover_chain_run)
        run.chain_runs = keep
        run.opts['recovery'] = {'fromRun': str(Path(a.recover_from).resolve()), 'chainRun': a.recover_chain_run,
                                'fromStep': a.recover_step, 'class': a.recovery_class, 'fix': a.recovery_fix,
                                'verdictOnly': a.recovery_verdict_only}
    res = run.go()
    print(json.dumps({'out': str(run.out), 'wallSeconds': res['wallSeconds'], 'errors': res['errors'],
                      'chainRuns': [(c['id'], c['status']) for c in res['chainRuns']]}, indent=1))


if __name__ == '__main__':
    main()
