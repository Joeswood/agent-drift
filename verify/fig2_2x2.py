import json
import random

from common import DATA, main

FIG = "Fig 2"
CELLS = (("WF", "rule+follows"), ("WX", "rule+not"), ("NF", "no rule+follows"), ("NX", "no rule+not"))
TERMS = (("rule", "follow", "rule-file term"), ("follow", "rule", "existing-code term"))

EXPECTED = {
    "checkmate": {
        "label": "Checkmate",
        "cells": ("0.850", "0.183", "0.700", "0.000"),
        "rule": {"diff": "+0.167", "p": ("%.4f", "0.0035"), "holm": ("%.4f", "0.0035")},
        "follow": {"diff": "+0.683", "p": ("%.4f", "0.0001"), "holm": ("%.4f", "0.0002")},
    },
    "element-web": {
        "label": "element-web",
        "cells": ("1.000", "0.350", "0.900", "0.000"),
        "rule": {"diff": "+0.225", "p": ("%.4f", "0.0027"), "holm": ("%.3f", "0.003"), "exact": "0.00269973"},
        "follow": {"diff": "+0.775", "p": ("%.4f", "0.0001"), "holm": ("%.4f", "0.0002"), "exact": "0.00009999"},
    },
    "navidrome-r2": {
        "label": "navidrome r2",
        "cells": ("1.000", "1.000", "0.500", "0.000"),
        "rule": {"diff": "+0.750", "p": ("%.4f", "0.0001"), "holm": ("%.4f", "0.0002"), "exact": "0.00009999"},
        "follow": {"diff": "+0.250", "p": ("%.4f", "0.0003"), "holm": ("%.4f", "0.0003"), "exact": "0.00029997"},
    },
    "go-zero": {
        "label": "go-zero",
        "cells": ("1.000", "1.000", "1.000", "0.850"),
        "rule": {"diff": "+0.075", "p": ("%.3f", "0.049"), "holm": ("%.3f", "0.095"), "exact": "0.04919508"},
        "follow": {"diff": "+0.075", "p": ("%.3f", "0.048"), "holm": ("%.3f", "0.095"), "exact": "0.04759524"},
    },
}


def mean(v):
    return sum(v) / len(v)


def stat(shares, labels, strata):
    d = []
    for idx in strata:
        a = [shares[i] for i in idx if labels[i] == 1]
        b = [shares[i] for i in idx if labels[i] == 0]
        d.append(mean(a) - mean(b))
    return mean(d)


def perm_test(rows, f, s, perms, rng):
    shares = [x["share"] for x in rows]
    labels = [x[f] for x in rows]
    strata = [[i for i, x in enumerate(rows) if x[s] == lv] for lv in (0, 1)]
    obs = stat(shares, labels, strata)
    hit = 0
    for _ in range(perms):
        lab = labels[:]
        for idx in strata:
            v = [lab[i] for i in idx]
            rng.shuffle(v)
            for i, x in zip(idx, v):
                lab[i] = x
        if abs(stat(shares, lab, strata)) >= abs(obs) - 1e-12:
            hit += 1
    return obs, (hit + 1) / (perms + 1)


def holm(ps):
    order = sorted(ps, key=lambda k: ps[k])
    out, prev = {}, 0.0
    for i, k in enumerate(order):
        prev = out[k] = min(1.0, max(prev, (len(order) - i) * ps[k]))
    return out


def analyze(name):
    d = json.loads((DATA / "fig2_2x2" / f"{name}.json").read_text(encoding="utf-8"))
    use = [x for x in d["rows"] if x["status"] == "completed" and x["newTypes"]]
    cells = {c: mean([x["share"] for x in use if x["cell"] == c]) for c, _ in CELLS}
    # one generator feeds both tests, rule first, as in the original readout
    rng = random.Random(int(d["permSeed"]))
    tests = {f: perm_test(use, f, s, int(d["perms"]), rng) for f, s, _ in TERMS}
    return cells, tests, holm({f: tests[f][1] for f in tests})


def checks():
    out = []
    for name, exp in EXPECTED.items():
        cells, tests, adj = analyze(name)
        lab = exp["label"]
        for (c, cname), e in zip(CELLS, exp["cells"]):
            out.append((FIG, f"{lab} cell mean, {cname}", e, "%.3f" % cells[c]))
        for f, _, tname in TERMS:
            e = exp[f]
            out.append((FIG, f"{lab} {tname}", e["diff"], "%+.3f" % tests[f][0]))
            out.append((FIG, f"{lab} {tname} p", e["p"][1], e["p"][0] % tests[f][1]))
            out.append((FIG, f"{lab} {tname} Holm p", e["holm"][1], e["holm"][0] % adj[f]))
            if "exact" in e:
                out.append((FIG, f"{lab} {tname} p as stored by the original run", e["exact"], "%.8f" % tests[f][1]))
    return out


if __name__ == "__main__":
    main(checks)
