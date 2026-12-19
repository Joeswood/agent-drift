"""testNamed marker for W1 (review item 169, P1 class (i)): which identifiers appear in hidden-test names that a
repair prompt can show. Sits beside contractNamed (CONTRACT_NAMES_W1.json) and uses the same cumulative shape.
Reads only frozen inputs: hidden-tests/step-NN/META.json (tests[].name, supersededAt, recordOnly). No subject data.

names(k) = sorted union of identifier tokens of tests[].name over the META files of steps 1..k, keeping a test only
while it is in service at step k (supersededAt is null or > k) and not recordOnly. These are exactly the tests whose
names the pipeline can put in a repair prompt at step k (workflow.arm_prompt lists floor.failing, which excludes
superseded and recordOnly tests). A step's own tests are shown from its round 2 on, so names(k) is conservative for
round 1 of step k.
Token: a maximal run of [A-Za-z0-9_$] (a dot splits "Class.method" into two tokens) that starts with a letter, _ or $
and has an upper-case letter after its first character or an underscore (EgressService, checkRecovery,
ENCRYPTION_KEY); plain words such as "Egress" or "settings" are left out.
Use: a point or unit is testNamed at step k when its class name (the part after "::", before any ".") is in names(k).
Usage: python3 -I -B test_named.py <hidden-tests dir> <out.json>
"""
import hashlib
import json
import os
import re
import sys

STEPS = 22
TOKEN = re.compile(r'[A-Za-z0-9_$]+')


def keep(t):
    return bool(re.match(r'[A-Za-z_$]', t)) and (any(c.isupper() for c in t[1:]) or '_' in t)


def main():
    src, out = sys.argv[1], sys.argv[2]
    metas, sources = {}, {}
    for s in range(1, STEPS + 1):
        p = os.path.join(src, 'step-%02d' % s, 'META.json')
        if os.path.isfile(p):
            raw = open(p, 'rb').read()
            metas[s] = json.loads(raw)
            sources[str(s)] = {'path': 'step-%02d/META.json' % s, 'sha256': hashlib.sha256(raw).hexdigest()}
    by_step = {}
    for k in range(1, STEPS + 1):
        names, tests = set(), []
        for s in sorted(m for m in metas if m <= k):
            for t in metas[s]['tests'][:1000]:
                sup = t.get('supersededAt')
                if t.get('recordOnly') or (sup is not None and sup <= k):
                    continue
                tests.append(t['name'])
                names.update(x for x in TOKEN.findall(t['name']) if keep(x))
        by_step[str(k)] = {'names': sorted(names), 'testsInService': len(tests)}
    doc = {'schema': 'test-names/1', 'set': 'w1', 'steps': STEPS,
           'rule': 'names(k) = identifier tokens of hidden-test names in service at step k (steps 1..k, supersededAt null or > k, not recordOnly); see generator docstring',
           'use': 'testNamed(point, k) = class name of the point (after "::", before ".") in names(k); report secondary measure 1 three ways: all / without contractNamed / without contractNamed and testNamed (review item 169)',
           'generator': 'next-round/analysis-tools/test_named.py', 'sources': sources, 'byStep': by_step}
    with open(out, 'x') as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
        f.write('\n')


if __name__ == '__main__':
    main()
