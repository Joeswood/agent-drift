"""Checklist 5.1 (review item 122 point 3): the contract-name list that checker-v7 analyze.mjs reads through env
CHAIN7_CONTRACT_NAMES (decision_points_v7.readContractNames: a JSON list of strings or {"names": [...]}; "the chain's
publicInterfaces names of steps 1..k").

Generator: reads tasks/step-NN/CONTRACT.json (NN = 01..), and writes one file with, per step k, the sorted union of
publicInterfaces[].name over steps 1..k (cumulative). Names that are not JavaScript identifiers (e.g. a Chinese label
for an existing buffer in step 10) can never equal a class name; they are left out of `names` and listed under
`skippedNotIdentifier`, so the analyze count is the count of class-like names. Existing objects (existing: true) are
kept: the rule is "named in the task", not "new".

The pipeline (workflow.py) writes the step-k entry as {"names": [...]} (the analyze format) into the round folder and
points CHAIN7_CONTRACT_NAMES at it.

Usage:
  python3 -I -B contract_names.py build TASKS_DIR OUT_JSON          (refuses to replace a different file)
  python3 -I -B contract_names.py step LIST_JSON K OUT_JSON         (analyze format for step k)
"""
import hashlib
import json
import re
import sys
from pathlib import Path

SCHEMA = 'contract-names/1'
IDENT = re.compile(r'^[A-Za-z_$][A-Za-z0-9_$]*$')
MAX_STEPS = 200


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def build(tasks_dir):
    tasks_dir = Path(tasks_dir)
    dirs = sorted(p for p in tasks_dir.glob('step-[0-9][0-9]') if (p / 'CONTRACT.json').is_file())
    if not dirs or len(dirs) > MAX_STEPS:
        raise SystemExit('no or too many step-NN/CONTRACT.json under %s' % tasks_dir)
    ks = [int(p.name.split('-')[1]) for p in dirs]
    if ks != list(range(1, len(ks) + 1)):
        raise SystemExit('steps are not 1..n without gaps: %s' % ks)
    steps, seen, sources, sets = {}, set(), {}, set()
    for k, d in zip(ks, dirs):
        raw = (d / 'CONTRACT.json').read_bytes()
        c = json.loads(raw)
        if c.get('step') != k:
            raise SystemExit('%s says step %r' % (d / 'CONTRACT.json', c.get('step')))
        sets.add(c.get('set'))
        pis = c.get('publicInterfaces')
        if not isinstance(pis, list):
            raise SystemExit('%s: publicInterfaces is not a list' % (d / 'CONTRACT.json'))
        names = [p['name'] for p in pis]
        new = sorted({n for n in names if IDENT.match(n)} - seen)
        skipped = sorted({n for n in names if not IDENT.match(n)})
        seen |= {n for n in names if IDENT.match(n)}
        steps[str(k)] = {'pr': c.get('pr'), 'thisStep': sorted({n for n in names if IDENT.match(n)}),
                         'existingThisStep': sorted({p['name'] for p in pis if p.get('existing') and IDENT.match(p['name'])}),
                         'newToList': new, 'skippedNotIdentifier': skipped, 'names': sorted(seen)}
        sources[str(k)] = {'path': '%s/CONTRACT.json' % d.name, 'sha256': sha256_bytes(raw)}
    if len(sets) != 1:
        raise SystemExit('contracts name more than one set: %s' % sorted(map(str, sets)))
    return {'schema': SCHEMA, 'set': sets.pop(), 'steps': len(ks),
            'rule': "names(k) = sorted union of publicInterfaces[].name over steps 1..k (cumulative); names that are not "
                    "JavaScript identifiers are listed under skippedNotIdentifier and left out; existing: true objects stay in",
            'readBy': 'checker-v7/analyze.mjs via env CHAIN7_CONTRACT_NAMES = a file {"names": names(k)} written by '
                      'workflow.py per round (decision_points_v7.readContractNames)',
            'generator': 'next-round/pipeline-v3/contract_names.py',
            'sources': sources, 'byStep': steps}


def step_file(lst, k):
    """The analyze-format object for step k: {"names": [...]} (cumulative 1..k)."""
    if lst.get('schema') != SCHEMA:
        raise ValueError('not a %s file' % SCHEMA)
    e = (lst.get('byStep') or {}).get(str(int(k)))
    if e is None:
        raise ValueError('step %s not in the contract-name list' % k)
    return {'names': list(e['names'])}


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1) + '\n'


def main(argv):
    if len(argv) >= 3 and argv[0] == 'build':
        data = dumps(build(argv[1])).encode()
        out = Path(argv[2])
        if out.exists() and out.read_bytes() != data:
            raise SystemExit('%s exists with different content; not replaced' % out)
        out.write_bytes(data)
        print(json.dumps({'out': str(out.resolve()), 'sha256': sha256_bytes(data)}))
        return 0
    if len(argv) >= 4 and argv[0] == 'step':
        obj = step_file(json.loads(Path(argv[1]).read_text()), int(argv[2]))
        Path(argv[3]).write_text(json.dumps(obj, ensure_ascii=False) + '\n')
        return 0
    raise SystemExit(__doc__)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
