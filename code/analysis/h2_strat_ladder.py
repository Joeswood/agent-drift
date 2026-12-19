"""h2_strat_ladder.py: DRAFT, NOT LOCKED, NOT CROSS-CHECKED (formal ladder, 2026-11-11). Copy of
stage4/h2-strat-v2/h2_strat.py (48184e68, LOCKS item 53) with three changes only, everything else byte-equal:
  (1) chain names: the two groups are both arm A0 and differ by start code: w1-A0-T1-<n> (rule group) and
      w1-A0-P1-<n> (naming group). The internal labels stay A0 / A2 so the algorithm and output fields are
      unchanged: config "arm" "A0" = rule group T1, "A2" = naming group P1 (checked against the name). The
      statistic mean(A2) - mean(A0) is therefore mean(naming group) - mean(rule group).
  (2) blinding guard: formal ladder run / analysis paths (runs/formal-ladder*, runs-mini-copy/formal-ladder*,
      stop-judgment/formal-ladder*) are refused unless --allow-formal-ladder; B2 and B3 formal paths are refused
      always (this copy is not for them).
  (3) the switch --allow-formal-b3 is renamed --allow-formal-ladder (same rule: needs an assignment table); the output
      key allowFormalB3 keeps its name and holds the new switch.
Original docstring of v2 follows.
h2_strat.py v2 (2026-11-04): stratified exact permutation test for H2 with configurable strata, for B3
(model gpt-6.1-sol, 22 steps, 32 chains; strata by batch or by block, not decided yet).

Same measure, statistic, exact method and output numbers as stage4/h2-strat-v1/h2_strat.py (65048bd1, locked);
only the strata and the chain-name check are configurable. Copied unchanged from v1:
  s_c = y_c / m_c from cprime chain.key.ownClass.{laterKeySites, main.numerator, validChain}; valid chain: m_c >= 3;
  statistic mean(A2) - mean(A0) of s_c over all valid chains (not weighted by stratum); two-sided; exact enumeration;
  lower empirical quantile (smallest value with at least q of the mass at or below it), q = 2.5 %, 97.5 %;
  floor reading per arm cell (all strata merged), not per stratum; unstratified test as sensitivity; direction field.
Stratified test (main, testStratified): strata from the config; each stratum keeps the number of valid chains of each
arm, arm labels are permuted only inside the stratum; the full null distribution is computed exactly.
Review item 409: one run gives three tests in one output: main strata (by batch, 3 strata 6+6, 6+6, 4+4),
sensitivity 1 unstratified (testUnstratified, as v1), sensitivity 2 secondary strata (testSecondaryStratified, by
block, 8 strata 2+2), the last only when the config has secondaryStrata. Both layouts are checked as v1 checks one.

Exact method (--method fast, default), as v1. With L the lcm of the denominators of the valid s_c, every s_c*L is an
integer v_c; d(S) = (S*N - T*n2) / (n0*n2*L), S the integer sum of the chains labelled A2, T the total, N = n0 + n2.
d is strictly increasing in S, so the null distribution of d is the distribution of S (with multiplicity). It is held
as the union of blocks A (+) B, A and B exact {sum: count} maps, (+) the sum-set with multiplied counts:
  stratified, any number of strata (1..16): every stratum s gives D_s = {sum of k2_s of its values: count};
  B = the D_s with the most keys (ties: first in sorted stratum order); A = D_t1 * D_t2 * ... (exact convolution of
  all other D_t, in sorted stratum order). Union of one block. Stops if prod |D_t| over t != B exceeds A_CAP before
  convolving. Count over the smaller of A and B, bisect in the larger.
  one stratum of more than 16 chains (unstratified case): halves, all subsets by size, block j = half1 size j (+)
  half2 size n2-j (unchanged from v1).
count_le, p, quantiles: unchanged from v1 (see README).
Standard library only, exact fractions, deterministic.
Usage:
  python3 -I -B h2_strat.py --config CONFIG.json --out OUT.json [--method fast|brute] [--allow-formal-ladder]
CONFIG: {"schema": "h2-strat-config/2",
         "strata": {"batch-1": {"A0": 6, "A2": 6}, ...},
         "secondaryStrata": {"block-1": {"A0": 2, "A2": 2}, ...},                                      (optional)
         "assignment": [{"path": "<assignment table>", "sha256": "<64 hex>",
                         "strata": {"batch-1": ["/json/pointer/to/list/of/chain/names", ...], ...},
                         "secondaryStrata": {"block-1": ["/pointer", ...], ...}}],          (optional; per entry)
         "chains": [{"chain": "w1-A0-S0-1", "arm": "A0", "stratum": "batch-1", "secondaryStratum": "block-1",
                     "cprime": "<path>"}, ...]}
Without assignment only the counts are checked and the output says assignmentChecked: false.
"""
import argparse
import bisect
import hashlib
import itertools
import json
import math
import os
import re
import sys
from fractions import Fraction

ARMS = ('A0', 'A2')
STRATUM_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,31}')
MAX_STRATA = 16
# blinding guards. B2 and B3 formal data: always refused in this copy. Formal ladder data: refused unless --allow-formal-ladder.
FORMAL_B2_RE = re.compile(r'(^|/)(runs/formal-03|runs-mini-copy/formal-03|stop-judgment/formal-03)')
FORMAL_B3_RE = re.compile(r'(^|/)(runs|runs-mini-copy|stop-judgment)/formal-0[456]')
FORMAL_LADDER_RE = re.compile(r'(^|/)(runs|runs-mini-copy|stop-judgment)/formal-ladder')
GROUP_ARM = {'T1': 'A0', 'P1': 'A2'}  # ladder: rule group T1 -> internal A0, naming group P1 -> internal A2
BRUTE_CAP = 3000000
HALF_MAX = 16
A_CAP = 3000000          # most keys allowed in the convolved A of the stratified block
ASSIGN_MAX_BYTES = 10000000
POINTERS_MAX = 64


def stop(msg):
    sys.stderr.write('STOP: %s\n' % msg)
    sys.exit(2)


# ---- copied from h2_interim.py (40034d29), unchanged ----
def median(xs):
    xs = sorted(xs)
    n = len(xs)
    if n == 0:
        return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def mean(xs):
    return sum(xs, Fraction(0)) / len(xs) if xs else None


def f(x):
    return None if x is None else round(float(x), 6)


def quantile(sorted_xs, q):
    # lower empirical quantile: smallest value with at least q of the mass at or below it
    k = max(0, min(len(sorted_xs) - 1, -(-len(sorted_xs) * q.numerator // q.denominator) - 1))
    return sorted_xs[k]
# ---- end copy ----


def qindex(total, q):
    # the same index as quantile() above, for a list of length total
    return max(0, min(total - 1, -(-total * q.numerator // q.denominator) - 1))


Q_LO, Q_HI = Fraction(25, 1000), Fraction(975, 1000)


def sums_by_size(vals):
    """all subsets of vals: list over size k of {integer sum: number of subsets}"""
    dist = [{0: 1}]
    for v in vals:
        new = [dict(d) for d in dist] + [{}]
        for k, d in enumerate(dist):
            t = new[k + 1]
            for s, c in d.items():
                t[s + v] = t.get(s + v, 0) + c
        dist = new
    return dist


def convolve(d1, d2):
    out = {}
    for a, ca in d1.items():
        for b, cb in d2.items():
            out[a + b] = out.get(a + b, 0) + ca * cb
    return out


class Block:
    def __init__(self, a, b):
        if len(a) > len(b):
            a, b = b, a
        self.a = sorted(a.items())
        self.bkeys = sorted(b)
        cum, run = [0], 0
        for k in self.bkeys:
            run += b[k]
            cum.append(run)
        self.bcum = cum
        self.total = sum(c for _, c in self.a) * run
        self.lo = self.a[0][0] + self.bkeys[0] if self.total else None
        self.hi = self.a[-1][0] + self.bkeys[-1] if self.total else None

    def count_le(self, x):
        n, bk, bc, br = 0, self.bkeys, self.bcum, bisect.bisect_right
        for a, ca in self.a:
            n += ca * bc[br(bk, x - a)]
        return n


def build_blocks(strata):
    """strata: list of (vals, k2) with integer vals, in sorted stratum order; returns blocks whose union is the null
    distribution of S"""
    if len(strata) == 1 and len(strata[0][0]) > HALF_MAX:
        vals, k2 = strata[0]
        h = len(vals) // 2
        if len(vals) - h > HALF_MAX:
            stop('more than %d chains in one half' % HALF_MAX)
        d1, d2 = sums_by_size(vals[:h]), sums_by_size(vals[h:])
        return [Block(d1[j], d2[k2 - j]) for j in range(len(d1)) if 0 <= k2 - j < len(d2)]
    dists = []
    for vals, k2 in strata:
        if len(vals) > HALF_MAX:
            stop('stratum with more than %d valid chains next to other strata' % HALF_MAX)
        dists.append(sums_by_size(vals)[k2])
    big = max(range(len(dists)), key=lambda i: (len(dists[i]), -i))
    bound = math.prod(len(d) for i, d in enumerate(dists) if i != big)
    if bound > A_CAP:
        stop('convolved strata could have %d sums > cap %d' % (bound, A_CAP))
    a = {0: 1}
    for i, d in enumerate(dists):
        if i != big:
            a = convolve(a, d)
    return [Block(a, dists[big])]


def exact_test(strata_s, obs):
    """strata_s: list of (list of Fraction s for valid chains, list of booleans isA2); exact, via blocks"""
    allv = [s for ss, _ in strata_s for s in ss]
    L = 1
    for s in allv:
        L = L * s.denominator // math.gcd(L, s.denominator)
    n2 = sum(sum(1 for x in lab if x) for _, lab in strata_s)
    N = len(allv)
    n0 = N - n2
    strata = []
    sobs = 0
    for ss, lab in strata_s:
        vals = [int(s * L) for s in ss]
        strata.append((vals, sum(1 for x in lab if x)))
        sobs += sum(v for v, x in zip(vals, lab) if x)
    T = sum(int(s * L) for s in allv)
    blocks = [b for b in build_blocks(strata) if b.total]
    total = sum(b.total for b in blocks)
    lo, hi = min(b.lo for b in blocks), max(b.hi for b in blocks)

    def count_le(x):
        return sum(b.count_le(x) for b in blocks)

    def d_of(S):
        return Fraction(S, n2 * L) - Fraction(T - S, n0 * L)

    assert d_of(sobs) == obs
    G = abs(sobs * N - T * n2)
    if G == 0:
        ge = total
    else:
        up = -(-(T * n2 + G) // N)      # smallest S with S*N - T*n2 >= G
        dn = (T * n2 - G) // N          # largest S with S*N - T*n2 <= -G
        ge = (total - count_le(up - 1)) + count_le(dn)

    def kth(k):
        a, b = lo, hi
        while a < b:
            m = (a + b) // 2
            if count_le(m) >= k + 1:
                b = m
            else:
                a = m + 1
        return d_of(a)

    return total, ge, kth(qindex(total, Q_LO)), kth(qindex(total, Q_HI)), len(blocks)


def brute_test(strata_s, obs):
    """reference: every label assignment, list of d built the h2_interim way"""
    allv = [s for ss, _ in strata_s for s in ss]
    tot = sum(allv, Fraction(0))
    n2 = sum(sum(1 for x in lab if x) for _, lab in strata_s)
    n0 = len(allv) - n2
    total = 1
    for ss, lab in strata_s:
        total *= math.comb(len(ss), sum(1 for x in lab if x))
    if total > BRUTE_CAP:
        stop('brute: %d assignments > cap %d' % (total, BRUTE_CAP))
    per = [list(itertools.combinations(range(len(ss)), sum(1 for x in lab if x))) for ss, lab in strata_s]
    diffs = []
    for pick in itertools.product(*per):
        s2 = Fraction(0)
        for (ss, _), g2 in zip(strata_s, pick):
            s2 += sum((ss[i] for i in g2), Fraction(0))
        diffs.append(s2 / n2 - (tot - s2) / n0)
    diffs.sort()
    ge = sum(1 for d in diffs if abs(d) >= abs(obs))
    return len(diffs), ge, quantile(diffs, Q_LO), quantile(diffs, Q_HI), None


def test_block(strata_s, obs, method, mdiff, label):
    fn = exact_test if method == 'fast' else brute_test
    total, ge, q_lo, q_hi, _ = fn(strata_s, obs)
    comb = [math.comb(len(ss), sum(1 for x in lab if x)) for ss, lab in strata_s]
    if math.prod(comb) != total:
        stop('assignment count disagrees with product of binomials')
    return {'statistic': 'mean(A2) - mean(A0) of s_c, valid chains', 'pooling': 'all valid chains of all strata, not weighted by stratum', 'permutation': label,
            'observed': f(obs), 'observedExact': str(obs), 'splits': total, 'splitsPerStratum': comb,
            'atLeastAsExtreme': ge, 'pTwoSided': f(Fraction(ge, total)), 'pTwoSidedExact': str(Fraction(ge, total)),
            'medianDiff': f(mdiff), 'nullDist2.5': f(q_lo), 'nullDist97.5': f(q_hi),
            'nullDist2.5Exact': str(q_lo), 'nullDist97.5Exact': str(q_hi)}


def cell(rows):
    v = [x['s'] for x in rows if x['valid']]
    return {'n': len(rows), 'nValid': len(v), 'sValidSorted': [f(s) for s in sorted(v)],
            'sValidExactSorted': [str(s) for s in sorted(v)],
            'invalidChains': sorted(x['chain'] for x in rows if not x['valid']),
            'mean': f(mean(v)), 'median': f(median(v)),
            'sumM': sum(x['m'] for x in rows), 'sumY': sum(x['y'] for x in rows)}


def resolve(base, p):
    p = p if os.path.isabs(p) else os.path.join(base, p)
    return os.path.normpath(os.path.abspath(p))


def guard(p, allow_b3):
    """blinding guard on a resolved path, before it is opened"""
    for q in (p, os.path.realpath(p)):
        if FORMAL_B2_RE.search(q):
            stop('batch-2 formal path (always refused in v2): %s' % p)
        if FORMAL_B3_RE.search(q):
            stop('B3 formal path (always refused in the ladder copy): %s' % p)
        if FORMAL_LADDER_RE.search(q) and not allow_b3:
            stop('formal ladder path without --allow-formal-ladder: %s' % p)


def json_pointer(doc, ptr):
    """RFC 6901 pointer into parsed JSON; stops on any miss"""
    if not isinstance(ptr, str) or not ptr.startswith('/'):
        stop('assignment pointer must start with /: %r' % (ptr,))
    cur = doc
    for tok in ptr[1:].split('/'):
        tok = tok.replace('~1', '/').replace('~0', '~')
        if isinstance(cur, dict) and tok in cur:
            cur = cur[tok]
        elif isinstance(cur, list) and re.fullmatch(r'0|[1-9][0-9]*', tok) and int(tok) < len(cur):
            cur = cur[int(tok)]
        else:
            stop('assignment pointer does not resolve: %r' % ptr)
    return cur


def assignment_strata(cfg, base, exp, allow_b3, key):
    """reads the assignment tables (sha256 checked); key 'strata' or 'secondaryStrata' names the pointer map of each
    entry. Returns ({stratum: set of chains}, summary for the output)"""
    entries = cfg['assignment']
    if not isinstance(entries, list) or not entries:
        stop('assignment must be a non-empty list')
    got, owner, summary = {}, {}, []
    for e in entries:
        if not (isinstance(e, dict) and {'path', 'sha256', 'strata'} <= set(e)
                and set(e) <= {'path', 'sha256', 'strata', 'secondaryStrata'} and isinstance(e['path'], str)
                and isinstance(e['sha256'], str) and re.fullmatch(r'[0-9a-f]{64}', e['sha256'])
                and isinstance(e['strata'], dict) and e['strata']
                and isinstance(e.get('secondaryStrata', {}), dict)):
            stop('assignment entry needs path, sha256 (64 hex), strata and optionally secondaryStrata')
        p = resolve(base, e['path'])
        guard(p, allow_b3)
        if os.path.getsize(p) > ASSIGN_MAX_BYTES:
            stop('assignment table too large: %s' % p)
        b = open(p, 'rb').read()
        if hashlib.sha256(b).hexdigest() != e['sha256']:
            stop('assignment sha256 mismatch: %s' % p)
        doc = json.loads(b)
        for s, ptrs in sorted(e.get(key, {}).items()):
            if s not in exp:
                stop('assignment names a stratum not in %s: %r' % (key, s))
            if not isinstance(ptrs, list) or not ptrs or len(ptrs) > POINTERS_MAX:
                stop('assignment %s[%s] must be a list of 1..%d pointers' % (key, s, POINTERS_MAX))
            for ptr in ptrs:
                lst = json_pointer(doc, ptr)
                if not isinstance(lst, list):
                    stop('assignment pointer is not a list: %r' % ptr)
                for x in lst:
                    ch = x.get('chain') if isinstance(x, dict) else x
                    if not isinstance(ch, str):
                        stop('assignment list entry is not a chain name: %r' % ptr)
                    if ch in owner:
                        stop('chain %s twice in the assignment tables (%s)' % (ch, key))
                    owner[ch] = s
                    got.setdefault(s, set()).add(ch)
        summary.append({'path': p, 'sha256': e['sha256'], key: e.get(key, {})})
    for s in exp:
        if s not in got:
            stop('%s %s not covered by the assignment tables' % (key, s))
    return got, summary


def check_layout(cfg, key, field):
    """layout of one stratification: names, expected chains per stratum and arm, and the chain counts (as v1)"""
    exp = cfg.get(key)
    if not isinstance(exp, dict) or not exp or len(exp) > MAX_STRATA:
        stop('%s must name 1..%d strata' % (key, MAX_STRATA))
    for s, e in exp.items():
        if not STRATUM_RE.fullmatch(s):
            stop('stratum name %r' % s)
        if not (isinstance(e, dict) and set(e) == set(ARMS) and
                all(type(e[x]) is int and e[x] >= 1 for x in ARMS)):
            stop('%s[%s]' % (key, s))
    for c in cfg['chains']:
        if c.get(field) not in exp:
            stop('chain %s not in %s: %r' % (field, key, c))
    order = sorted(exp)
    for s in order:
        for arm in ARMS:
            got = sum(1 for c in cfg['chains'] if c[field] == s and c['arm'] == arm)
            if got != exp[s][arm]:
                stop('%s %s arm %s: %d chains, expected %d' % (field, s, arm, got, exp[s][arm]))
    return exp, order


def describe_strata(rows, order, field):
    out = {}
    for s in order:
        sc = {arm: cell([x for x in rows if x[field] == s and x['arm'] == arm]) for arm in ARMS}
        v = {arm: [x['s'] for x in rows if x[field] == s and x['arm'] == arm and x['valid']] for arm in ARMS}
        md = mean(v['A2']) - mean(v['A0']) if v['A0'] and v['A2'] else None
        out[s] = {'cells': sc, 'meanDiffA2minusA0': f(md), 'meanDiffExact': None if md is None else str(md),
                  'assignments': math.comb(len(v['A0']) + len(v['A2']), len(v['A2']))}
    return out


def strata_input(va, order, field):
    st = []
    for s in order:
        sv = [x for x in va if x[field] == s]
        if sv:
            st.append(([x['s'] for x in sv], [x['arm'] == 'A2' for x in sv]))
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--method', choices=('fast', 'brute'), default='fast')
    ap.add_argument('--allow-formal-ladder', action='store_true')
    a = ap.parse_args()
    if os.path.exists(a.out):
        stop('output exists: %s' % a.out)
    cfg_bytes = open(a.config, 'rb').read()
    cfg = json.loads(cfg_bytes)
    if cfg.get('schema') != 'h2-strat-config/2':
        stop('config schema')
    base = os.path.dirname(os.path.abspath(a.config))
    # 1. blinding guard, before any cprime or assignment table is opened
    paths = []
    for c in cfg['chains']:
        p = resolve(base, c['cprime'])
        guard(p, a.allow_formal_ladder)
        paths.append(p)
    if 'assignment' in cfg:
        for e in cfg['assignment'] if isinstance(cfg['assignment'], list) else []:
            if isinstance(e, dict) and isinstance(e.get('path'), str):
                guard(resolve(base, e['path']), a.allow_formal_ladder)
    # 2. layout: expected chains per stratum and arm (main strata, and secondary strata if given), checked before
    # valid chains are looked at
    has2 = 'secondaryStrata' in cfg
    names = [c['chain'] for c in cfg['chains']]
    if len(set(names)) != len(names):
        stop('duplicate chain name')
    for c in cfg['chains']:
        m = re.fullmatch(r'w1-A0-(T1|P1)-\d+', c['chain'])
        if not m or GROUP_ARM[m.group(1)] != c['arm'] or c['arm'] not in ARMS:
            stop('chain name and arm disagree: %r' % c)
        if not has2 and 'secondaryStratum' in c:
            stop('chain has secondaryStratum but the config has no secondaryStrata: %r' % c)
    exp, order = check_layout(cfg, 'strata', 'stratum')
    exp2, order2 = check_layout(cfg, 'secondaryStrata', 'secondaryStratum') if has2 else (None, None)
    assignment_checked = 'assignment' in cfg
    if a.allow_formal_ladder and not assignment_checked:
        stop('--allow-formal-ladder needs an assignment table with sha256')
    assignment_summary = None
    if assignment_checked:
        for key, field, e_, o_ in (('strata', 'stratum', exp, order),
                                   ('secondaryStrata', 'secondaryStratum', exp2, order2)):
            if e_ is None:
                if any(isinstance(x, dict) and 'secondaryStrata' in x for x in cfg['assignment']):
                    stop('assignment has secondaryStrata but the config has none')
                continue
            table, summ = assignment_strata(cfg, base, e_, a.allow_formal_ladder, key)
            if assignment_summary is None:
                assignment_summary = summ
            else:
                for x, y in zip(assignment_summary, summ):
                    x[key] = y[key]
            for s in o_:
                if {c['chain'] for c in cfg['chains'] if c[field] == s} != table[s]:
                    stop('%s %s: chains differ from the assignment table' % (key, s))
    # 3. read the cprime files (as h2_interim)
    rows, seen = [], set()
    for c, p in zip(cfg['chains'], paths):
        b = open(p, 'rb').read()
        h = hashlib.sha256(b).hexdigest()
        if h in seen:
            stop('two identical cprime files')
        seen.add(h)
        d = json.loads(b)
        if d.get('schema') != 'measure-v2-cprime/1':
            stop('cprime schema: %s' % p)
        oc = d['chain']['key']['ownClass']
        mc, yc, valid = oc['laterKeySites'], oc['main']['numerator'], oc['validChain']
        if not (isinstance(mc, int) and isinstance(yc, int) and isinstance(valid, bool) and 0 <= yc <= mc):
            stop('cprime fields: %s' % p)
        if valid != (mc >= 3):
            stop('validChain and laterKeySites >= 3 disagree: %s' % p)
        row = {'chain': c['chain'], 'arm': c['arm'], 'stratum': c['stratum'], 'cprimeSha256': h, 'm': mc,
               'y': yc, 'valid': valid, 's': Fraction(yc, mc) if mc else None}
        if has2:
            row['secondaryStratum'] = c['secondaryStratum']
        rows.append(row)
    cells = {arm: cell([x for x in rows if x['arm'] == arm]) for arm in ARMS}
    strata_out = describe_strata(rows, order, 'stratum')
    va = [x for x in rows if x['valid']]
    n0 = sum(1 for x in va if x['arm'] == 'A0')
    n2 = len(va) - n0
    # floor reading per arm cell with all strata merged (review item 370), not per stratum
    floor = any(2 * cells[arm]['nValid'] < cells[arm]['n'] for arm in ARMS)
    out = {'schema': 'h2-strat-out/2',
           'note': 'H2 test with configured strata: stratified exact permutation (main), unstratified (sensitivity 1), '
                   'secondary strata (sensitivity 2, when configured)',
           'method': a.method, 'strataExpected': exp, 'strataOrder': order,
           'assignmentChecked': assignment_checked, 'assignment': assignment_summary,
           'allowFormalB3': a.allow_formal_ladder,
           'scriptSha256': hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest(),
           'configSha256': hashlib.sha256(cfg_bytes).hexdigest(),
           'chains': [{k: (str(v) if isinstance(v, Fraction) else v) for k, v in x.items()} for x in rows],
           'cells': cells, 'strata': strata_out, 'floorRead': floor}
    if has2:
        out['secondaryStrataExpected'], out['secondaryStrataOrder'] = exp2, order2
        out['secondaryStrata'] = describe_strata(rows, order2, 'secondaryStratum')
        # True when every secondary stratum lies inside one main stratum (blocks inside batches)
        out['secondaryNestedInMain'] = all(len({x['stratum'] for x in rows if x['secondaryStratum'] == s}) == 1
                                           for s in order2)
    notes = []
    if floor:
        notes.append('read by the floor rule: H2 is descriptive only')
    if n0 < 2 or n2 < 2:
        notes.append('fewer than 2 valid chains in a cell: describe only')
        out['testStratified'] = out['testUnstratified'] = None
        if has2:
            out['testSecondaryStratified'] = None
    else:
        obs = mean([x['s'] for x in va if x['arm'] == 'A2']) - mean([x['s'] for x in va if x['arm'] == 'A0'])
        mdiff = (median([x['s'] for x in va if x['arm'] == 'A2']) -
                 median([x['s'] for x in va if x['arm'] == 'A0']))
        out['meanDiff'], out['meanDiffExact'], out['medianDiff'] = f(obs), str(obs), f(mdiff)
        out['direction'] = ('A2 lower than A0' if obs < 0 else
                            'A2 higher than A0 (reverse direction)' if obs > 0 else 'no difference')
        out['reverseDirection'] = obs > 0
        out['testStratified'] = test_block(strata_input(va, order, 'stratum'), obs, a.method, mdiff,
                                           'within stratum (%s)' % ', '.join(order))
        if has2:
            out['testSecondaryStratified'] = test_block(strata_input(va, order2, 'secondaryStratum'), obs, a.method,
                                                        mdiff, 'within secondary stratum (%s)' % ', '.join(order2))
        out['testUnstratified'] = test_block([([x['s'] for x in va], [x['arm'] == 'A2' for x in va])], obs,
                                             a.method, mdiff, 'all valid chains as one stratum')
    if notes:
        out['testNote'] = '; '.join(notes)
    s = json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + '\n'
    with open(a.out, 'x', encoding='utf-8') as fh:
        fh.write(s)
    print('wrote', a.out, hashlib.sha256(s.encode()).hexdigest())


if __name__ == '__main__':
    main()
