"""h2_strat.py (dispatch 40 T1, 2026-11-03): the two-batch H2 test of supplement C1 §2
(stage2/MAIN_PREREG_B2_SUPPLEMENT_C1_2026-11-03.md, f6355d41).

Main measure, valid chain and quantile are copied from stage4/h2-interim-v1/h2_interim.py (40034d29):
  s_c = y_c / m_c from cprime chain.key.ownClass.{laterKeySites, main.numerator, validChain}; valid chain: m_c >= 3;
  lower empirical quantile (smallest value with at least q of the mass at or below it).
Statistic: mean(A2) - mean(A0) of s_c over all valid chains of both batches (not weighted by stratum).
Stratified test (main): four strata b1-mbp, b1-mini, b2-mbp, b2-mini; each stratum keeps the number of valid chains of
each arm, arm labels are permuted only inside the stratum; the full null distribution over all label assignments is
computed exactly (27,165,600 assignments when all strata are full). Unstratified test (sensitivity, B2 §5 original):
all valid chains as one stratum, also exact (C(32,16) = 601,080,390 when full).
Floor reading (B2 §5, review item 370): per arm cell (both batches merged), any cell with fewer valid chains than half
its chains -> floorRead true, H2 describe only. Not per stratum.

Exact method (--method fast, default). With L the lcm of the denominators of the valid s_c, every s_c*L is an integer
v_c; the statistic is d(S) = (S*N - T*n2) / (n0*n2*L), S the integer sum of the chains labelled A2, T the total,
N = n0 + n2. d is strictly increasing in S, so the null distribution of d is the distribution of S (with multiplicity,
one entry per label assignment, like h2_interim's list). That distribution is held as the union of "blocks" A (+) B,
where A and B are exact {sum: count} maps and (+) is the sum-set with multiplied counts:
  stratified: B = the stratum with the most distinct sums, A = exact convolution of the other strata (<= 70*70*6 keys);
  one stratum of more than 16 chains (the unstratified case): split the chains into two halves, enumerate all subsets
  of each half by size (2**16 each), block j = (half1 subsets of size j) (+) (half2 subsets of size n2-j).
count_le(x) = sum over blocks, over keys a of A, of count(a) * (number of B entries <= x - a) by bisect on prefix sums.
p: |d| >= |d_obs|  <=>  |S*N - T*n2| >= G, G = |S_obs*N - T*n2|; two tail counts from count_le, no double count.
Quantile k (0-based, k = ceil(total*q) - 1 clamped): smallest integer S with count_le(S) >= k + 1, by integer bisection
between the smallest and largest attainable S; that S is attained. --method brute enumerates every assignment and
builds the sorted list of d exactly as h2_interim does (reference for the cross-check; refused above 3,000,000).
Standard library only, exact fractions, deterministic.
Usage:
  python3 -I -B h2_strat.py --config CONFIG.json --out OUT.json [--method fast|brute] [--allow-formal-b2]
CONFIG: {"schema": "h2-strat-config/1",
         "strataExpected": {"b1-mbp": {"A0": 4, "A2": 4}, ...},
         "chains": [{"chain": "w1-A0-S0-1", "arm": "A0", "stratum": "b1-mbp", "cprime": "<path>"}, ...]}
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
STRATA = ('b1-mbp', 'b1-mini', 'b2-mbp', 'b2-mini')
# supplement C1 §2 table
SUPPLEMENT_LAYOUT = {'b1-mbp': {'A0': 4, 'A2': 4}, 'b1-mini': {'A0': 4, 'A2': 4},
                     'b2-mbp': {'A0': 2, 'A2': 2}, 'b2-mini': {'A0': 6, 'A2': 6}}
# chain -> stratum, from pipeline-v4/assignments/HOST_ASSIGNMENT_FORMAL_B1_2026-11-02.json (2dca83f3, perHost) and
# freeze/formal-b2-c1/HOST_ASSIGNMENT_FORMAL_B2_C1_2026-11-03.json (f1f52260, perHost; mini-a, -b, -c -> b2-mini)
SUPPLEMENT_CHAINS = {
    'b1-mbp': {'w1-A2-S0-7', 'w1-A2-S0-3', 'w1-A0-S0-1', 'w1-A0-S0-8', 'w1-A0-S0-3', 'w1-A2-S0-6', 'w1-A2-S0-9',
               'w1-A0-S0-7'},
    'b1-mini': {'w1-A0-S0-2', 'w1-A2-S0-4', 'w1-A2-S0-10', 'w1-A0-S0-5', 'w1-A0-S0-4', 'w1-A2-S0-5', 'w1-A0-S0-6',
                'w1-A2-S0-8'},
    'b2-mbp': {'w1-A2-S0-14', 'w1-A0-S0-13', 'w1-A0-S0-10', 'w1-A2-S0-11'},
    'b2-mini': {'w1-A2-S0-17', 'w1-A2-S0-18', 'w1-A0-S0-11', 'w1-A0-S0-16', 'w1-A2-S0-12', 'w1-A0-S0-12',
                'w1-A2-S0-15', 'w1-A0-S0-9', 'w1-A0-S0-14', 'w1-A2-S0-13', 'w1-A2-S0-16', 'w1-A0-S0-15'}}
# blinding guard: batch-2 formal data (dispatch 40 T1)
FORMAL_B2_RE = re.compile(r'(^|/)(runs/formal-03|runs-mini-copy/formal-03|stop-judgment/formal-03)')
BRUTE_CAP = 3000000
HALF_MAX = 16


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
    """strata: list of (vals, k2) with integer vals; returns blocks whose union is the null distribution of S"""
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
    return {'statistic': 'mean(A2) - mean(A0) of s_c, valid chains', 'pooling': 'all valid chains of both batches, not weighted by stratum', 'permutation': label,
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--method', choices=('fast', 'brute'), default='fast')
    ap.add_argument('--allow-formal-b2', action='store_true')
    a = ap.parse_args()
    if os.path.exists(a.out):
        stop('output exists: %s' % a.out)
    cfg_bytes = open(a.config, 'rb').read()
    cfg = json.loads(cfg_bytes)
    if cfg.get('schema') != 'h2-strat-config/1':
        stop('config schema')
    base = os.path.dirname(os.path.abspath(a.config))
    # 1. blinding guard, before any cprime is opened
    paths = []
    for c in cfg['chains']:
        p = c['cprime'] if os.path.isabs(c['cprime']) else os.path.join(base, c['cprime'])
        p = os.path.normpath(os.path.abspath(p))
        if FORMAL_B2_RE.search(p) or FORMAL_B2_RE.search(os.path.realpath(p)):
            if not a.allow_formal_b2:
                stop('batch-2 formal path without --allow-formal-b2: %s' % p)
        paths.append(p)
    # 2. layout: expected chains per stratum and arm, checked before valid chains are looked at
    exp = cfg.get('strataExpected')
    if not isinstance(exp, dict) or not exp or any(s not in STRATA for s in exp):
        stop('strataExpected must name some of %s' % (STRATA,))
    for s, e in exp.items():
        if not (isinstance(e, dict) and set(e) == set(ARMS) and all(isinstance(e[x], int) and e[x] >= 1 for x in ARMS)):
            stop('strataExpected[%s]' % s)
    layout_is_supp = exp == SUPPLEMENT_LAYOUT
    if a.allow_formal_b2 and not layout_is_supp:
        stop('--allow-formal-b2 needs the supplement C1 §2 layout')
    names = [c['chain'] for c in cfg['chains']]
    if len(set(names)) != len(names):
        stop('duplicate chain name')
    for c in cfg['chains']:
        m = re.fullmatch(r'w1-(A0|A2)-S\d+-\d+', c['chain'])
        if not m or m.group(1) != c['arm'] or c['arm'] not in ARMS:
            stop('chain name and arm disagree: %r' % c)
        if c.get('stratum') not in exp:
            stop('chain stratum not in strataExpected: %r' % c)
    for s in exp:
        for arm in ARMS:
            got = sum(1 for c in cfg['chains'] if c['stratum'] == s and c['arm'] == arm)
            if got != exp[s][arm]:
                stop('stratum %s arm %s: %d chains, expected %d' % (s, arm, got, exp[s][arm]))
    if layout_is_supp:
        for s in STRATA:
            if {c['chain'] for c in cfg['chains'] if c['stratum'] == s} != SUPPLEMENT_CHAINS[s]:
                stop('stratum %s: chains differ from the host assignments' % s)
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
        rows.append({'chain': c['chain'], 'arm': c['arm'], 'stratum': c['stratum'], 'cprimeSha256': h, 'm': mc,
                     'y': yc, 'valid': valid, 's': Fraction(yc, mc) if mc else None})
    cells = {arm: cell([x for x in rows if x['arm'] == arm]) for arm in ARMS}
    strata_out = {}
    for s in [x for x in STRATA if x in exp]:
        sc = {arm: cell([x for x in rows if x['stratum'] == s and x['arm'] == arm]) for arm in ARMS}
        v = {arm: [x['s'] for x in rows if x['stratum'] == s and x['arm'] == arm and x['valid']] for arm in ARMS}
        md = mean(v['A2']) - mean(v['A0']) if v['A0'] and v['A2'] else None
        strata_out[s] = {'cells': sc, 'meanDiffA2minusA0': f(md), 'meanDiffExact': None if md is None else str(md),
                         'assignments': math.comb(len(v['A0']) + len(v['A2']), len(v['A2']))}
    va = [x for x in rows if x['valid']]
    n0 = sum(1 for x in va if x['arm'] == 'A0')
    n2 = len(va) - n0
    # B2 §5 floor reading, per arm cell with both batches merged (review item 370), not per stratum
    floor = any(2 * cells[arm]['nValid'] < cells[arm]['n'] for arm in ARMS)
    out = {'schema': 'h2-strat-out/1',
           'note': 'two-batch H2 test, supplement C1 §2: stratified exact permutation (main), unstratified (sensitivity)',
           'method': a.method, 'layoutIsSupplementC1': layout_is_supp, 'strataExpected': exp,
           'scriptSha256': hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest(),
           'configSha256': hashlib.sha256(cfg_bytes).hexdigest(),
           'chains': [{k: (str(v) if isinstance(v, Fraction) else v) for k, v in x.items()} for x in rows],
           'cells': cells, 'strata': strata_out, 'floorRead': floor}
    notes = []
    if floor:
        notes.append('read by the floor rule: H2 is descriptive only')
    if n0 < 2 or n2 < 2:
        notes.append('fewer than 2 valid chains in a cell: describe only')
        out['testStratified'] = out['testUnstratified'] = None
    else:
        obs = mean([x['s'] for x in va if x['arm'] == 'A2']) - mean([x['s'] for x in va if x['arm'] == 'A0'])
        mdiff = (median([x['s'] for x in va if x['arm'] == 'A2']) -
                 median([x['s'] for x in va if x['arm'] == 'A0']))
        out['meanDiff'], out['meanDiffExact'], out['medianDiff'] = f(obs), str(obs), f(mdiff)
        out['direction'] = ('A2 lower than A0' if obs < 0 else
                            'A2 higher than A0 (reverse direction)' if obs > 0 else 'no difference')
        out['reverseDirection'] = obs > 0
        st = []
        for s in [x for x in STRATA if x in exp]:
            sv = [x for x in va if x['stratum'] == s]
            if sv:
                st.append(([x['s'] for x in sv], [x['arm'] == 'A2' for x in sv]))
        out['testStratified'] = test_block(st, obs, a.method, mdiff, 'within stratum (%s)' % ', '.join(
            x for x in STRATA if x in exp))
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
