import hashlib
import json
import random
from fractions import Fraction
from math import lcm

from common import DATA, main

D = DATA / "fig3_anchors"
RESULTS = D / "RESULTS_ANCHOR3_AST.v1.json"
PLAN = D / "PLAN_ANCHOR3.v1.json"
RESULTS_SHA256 = "f2a93198921c78f8b26d2104feac544d3b78a7ea4fbf9da4847e8f9cc3252898"
FIG = "Fig 3"
KINDS = ("repository", "controller", "service")


def load_runs():
    plan = json.loads(PLAN.read_text())
    res = json.loads(RESULTS.read_text())
    cell_of = {r["runId"]: (r["cell"], int(r["round"])) for r in plan["rows"]}
    runs = []
    for r in res["rows"]:
        cell, rnd = cell_of[r["runId"]]
        by = {k: [0, 0] for k in KINDS}
        for c in r["classes"]:
            by[c["role"]][1] += 1
            by[c["role"]][0] += bool(c["implements"])
        n = sum(v[1] for v in by.values())
        yes = sum(v[0] for v in by.values())
        runs.append({
            "cell": cell,
            "round": rnd,
            "by": by,
            "share": Fraction(yes, n) if n else Fraction(0),
            "all01": Fraction(1 if n and yes == n else 0),
        })
    return plan, runs


def paired_diffs(runs, key):
    by_round = {}
    for r in runs:
        by_round.setdefault(r["round"], {})[r["cell"]] = r[key]
    return [v["WXA3"] - v["WX0"] for _, v in sorted(by_round.items())]


def monte_carlo_p(diffs, perms, rng):
    diffs = [float(d) for d in diffs]
    obs = sum(diffs) / len(diffs)
    hit = 0
    for _ in range(perms):
        s = sum(d if rng.random() < 0.5 else -d for d in diffs) / len(diffs)
        if abs(s) >= abs(obs) - 1e-12:
            hit += 1
    return (hit + 1) / (perms + 1)


def exact_p(diffs):
    scale = lcm(*[d.denominator for d in diffs])
    ints = [int(d * scale) for d in diffs]
    sums = [0]
    for d in ints:
        sums = [s + d for s in sums] + [s - d for s in sums]
    obs = abs(sum(ints))
    return sum(1 for s in sums if abs(s) >= obs) / len(sums)


def holm(ps):
    out, prev = {}, 0.0
    order = sorted(ps, key=lambda k: ps[k])
    for i, k in enumerate(order):
        prev = min(1.0, max(prev, (len(order) - i) * ps[k]))
        out[k] = prev
    return out


def checks():
    plan, runs = load_runs()
    cells = {c: [r for r in runs if r["cell"] == c] for c in ("WX0", "WXA3")}
    mean = lambda xs: sum(xs) / len(xs)
    share = {c: mean([r["share"] for r in rs]) for c, rs in cells.items()}
    d_share = paired_diffs(runs, "share")
    d_all01 = paired_diffs(runs, "all01")

    # The stored p is only reproduced when the share test draws from the seeded
    # generator before the all01 test; analyze_anchor3.v1.py draws all01 first.
    rng = random.Random(int(plan["permSeed"]))
    perms = int(plan["perms"])
    ps = {"share": monte_carlo_p(d_share, perms, rng), "all01": monte_carlo_p(d_all01, perms, rng)}
    adj = holm(ps)

    rng2 = random.Random(int(plan["permSeed"]))
    p_all01_first = monte_carlo_p(d_all01, perms, rng2)
    adj2 = holm({"all01": p_all01_first, "share": monte_carlo_p(d_share, perms, rng2)})

    kind = lambda c, k: "%d/%d" % (sum(r["by"][k][0] for r in cells[c]), sum(r["by"][k][1] for r in cells[c]))
    all01 = lambda c: "%d/%d" % (sum(r["all01"] for r in cells[c]), len(cells[c]))
    wtl = "%d/%d/%d" % (sum(d > 0 for d in d_share), sum(d == 0 for d in d_share), sum(d < 0 for d in d_share))
    sha = hashlib.sha256(RESULTS.read_bytes()).hexdigest()

    return [
        (FIG, "sha256 of RESULTS_ANCHOR3_AST.v1.json (first 16)", RESULTS_SHA256[:16], sha[:16]),
        (FIG, "paired rounds", "20", str(len(d_share))),
        (FIG, "share, no anchors (WX0)", "0.150", "%.3f" % share["WX0"]),
        (FIG, "share, three anchors kept (WXA3)", "0.400", "%.3f" % share["WXA3"]),
        (FIG, "share difference", "+0.250", "%+.3f" % mean(d_share)),
        (FIG, "wins/ties/losses", "13/5/2", wtl),
        (FIG, "sign-flip p, 10,000 draws, recorded seed", "0.0052", "%.4f" % ps["share"]),
        (FIG, "Holm p", "0.0104", "%.4f" % adj["share"]),
        (FIG, "Holm p with the draw order of analyze_anchor3.v1.py (artifact check)", "0.0108", "%.4f" % adj2["share"]),
        (FIG, "sign-flip p, exact over 2^20, unadjusted (artifact check)", "0.00433", "%.5f" % exact_p(d_share)),
        (FIG, "repository classes, WX0", "9/20", kind("WX0", "repository")),
        (FIG, "repository classes, WXA3", "16/20", kind("WXA3", "repository")),
        (FIG, "controllers, WX0", "0/20", kind("WX0", "controller")),
        (FIG, "controllers, WXA3", "6/20", kind("WXA3", "controller")),
        (FIG, "services, WX0", "0/19", kind("WX0", "service")),
        (FIG, "services, WXA3", "2/20", kind("WXA3", "service")),
        (FIG, "all three compliant in one run, WX0", "0/20", all01("WX0")),
        (FIG, "all three compliant in one run, WXA3", "0/20", all01("WXA3")),
    ]


if __name__ == "__main__":
    main(checks)
