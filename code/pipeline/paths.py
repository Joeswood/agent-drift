"""Where the pipeline finds the experiment root, the source repository and the dependency cache.

v1 had EXP = the folder above pipeline/. The v2 draft lives in v2-drafts/pipeline/, one level
deeper, and must keep reading the same repo/, checker/, graph/, tasks/, tests/ and the same
dependency cache (pipeline/cache, 1.5 GB, not copied). When v2 replaces pipeline/ after the
second freeze, the first branch applies and nothing changes.

  EXP         the folder that holds repo/checkmate.git and checker/ (the pipeline's parent, else
              its grandparent)
  CACHE_ROOT  pipeline/cache next to this file if it exists, else EXP/pipeline/cache (read only
              from the v2 draft: dry runs never build caches)
  resolve()   a protocol path such as 'pipeline/driver_claude.py' -> the file next to this module
              (so RUN.json hashes the files that actually run), anything else -> EXP/<path>
"""
from pathlib import Path

PIPE = Path(__file__).resolve().parent


# v3 (CHANGES.json v3-01, from v2 c01): pipeline-v3 lives in next-round/; the experiment root
# (repo/checkmate.git, checker-v6, graph-v6, v2 tasks/tests, freeze, the formal pipeline's frozen
# copies) is the frozen chain7-2026-10 tree, read only. Checked first so a stray repo/ above
# next-round/ can never be picked up.
FROZEN_EXP = PIPE.parent.parent / 'chain7-2026-10'


def _find_exp():
    for cand in (FROZEN_EXP, PIPE.parent, PIPE.parent.parent):
        if (cand / 'repo' / 'checkmate.git').is_dir() and (cand / 'checker').is_dir():
            return cand
    raise SystemExit('cannot find the experiment root (repo/checkmate.git and checker/) above %s' % PIPE)


EXP = _find_exp()
CACHE_ROOT = PIPE / 'cache' if (PIPE / 'cache').is_dir() else EXP / 'pipeline' / 'cache'
# v3 (v3-02, from v2 c02): the cache is the frozen v1 one; pipeline-v3 never builds or writes it
CACHE_READ_ONLY = CACHE_ROOT.resolve().is_relative_to(FROZEN_EXP.resolve()) if FROZEN_EXP.exists() else False


def resolve(rel):
    rel = str(rel)
    if Path(rel).is_absolute():
        return Path(rel)
    if rel.startswith('pipeline/'):
        return PIPE / rel[len('pipeline/'):]
    return EXP / rel
