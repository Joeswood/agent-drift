import json
from fractions import Fraction
from itertools import combinations
from math import lcm

from common import DATA, main

D = DATA / "fig4_gate_notice"
MIN_LATER_SITES = 3

EXPERIMENTS = {
    "gate_luna": ("H2_STRAT_B1B2.json", "config_h2_strat_b1b2.json"),
    "gate_sol": ("H2_B3_main.json", "config_h2_b3_main.json"),
    "notice_luna": ("H2_luna_main.json", "config_luna_main.json"),
    "notice_sol": ("H2_sol_main.json", "config_sol_main.json"),
}


def load(path):
    return json.loads((D / path).read_text(encoding="utf-8"))


def chain_rows(exp):
    h2_name, config_name = EXPERIMENTS[exp]
    h2 = load(f"{exp}/{h2_name}")
    original = {r["chain"]: r for r in h2["chains"]}
    sites = {r["chain"]: r["laterSites"] for r in load(f"{exp}/sites.json")["chains"]}
    rows = []
    for c in load(f"{exp}/{config_name}")["chains"]:
        later = sites[c["chain"]]
        m = len(later)
        y = sum(1 for s in later if s["concrete"])
        o = original[c["chain"]]
        if (m, y, c["arm"], c["stratum"]) != (o["m"], o["y"], o["arm"], o["stratum"]):
            raise ValueError(f"{exp} {c['chain']}: site-level recount disagrees with {h2_name}")
        rows.append({"arm": c["arm"], "stratum": c["stratum"], "m": m, "y": y, "valid": m >= MIN_LATER_SITES})
    return rows, h2


def pooled(rows, arm):
    valid = [r for r in rows if r["arm"] == arm and r["valid"]]
    return f"{sum(r['y'] for r in valid)}/{sum(r['m'] for r in valid)}"


def valid_chains(rows, arm):
    cell = [r for r in rows if r["arm"] == arm]
    return f"{sum(1 for r in cell if r['valid'])}/{len(cell)}"


def stratified_exact_p(rows):
    valid = [r for r in rows if r["valid"]]
    scale = lcm(*(r["m"] for r in valid))
    for r in valid:
        r["v"] = r["y"] * scale // r["m"]
    n2 = sum(1 for r in valid if r["arm"] == "A2")
    n0 = len(valid) - n2
    total = sum(r["v"] for r in valid)

    def statistic(sum_a2):
        return Fraction(sum_a2, n2) - Fraction(total - sum_a2, n0)

    null = {0: 1}
    for stratum in sorted({r["stratum"] for r in valid}):
        group = [r for r in valid if r["stratum"] == stratum]
        k = sum(1 for r in group if r["arm"] == "A2")
        within = {}
        for pick in combinations([r["v"] for r in group], k):
            within[sum(pick)] = within.get(sum(pick), 0) + 1
        merged = {}
        for a, ca in null.items():
            for b, cb in within.items():
                merged[a + b] = merged.get(a + b, 0) + ca * cb
        null = merged

    observed = abs(statistic(sum(r["v"] for r in valid if r["arm"] == "A2")))
    extreme = sum(count for s, count in null.items() if abs(statistic(s)) >= observed)
    return Fraction(extreme, sum(null.values()))


def experiment(exp):
    rows, h2 = chain_rows(exp)
    p = stratified_exact_p(rows)
    if str(p) != h2["testStratified"]["pTwoSidedExact"]:
        raise ValueError(f"{exp}: p {p} disagrees with the original script output")
    strata = len({r["stratum"] for r in rows})
    return rows, str(p), str(strata)


def gate_cost():
    arm_of = {c["chain"]: c["arm"] for c in load("gate_luna/config_h2_strat_b1b2.json")["chains"]}
    cost = {arm: {"chains": 0, "steps": set(), "rounds": 0, "output": 0} for arm in ("A0", "A2")}
    for chain, arm in arm_of.items():
        cells = load(f"gate_luna_cost/{chain}.json")["cells"]
        (cell,) = cells.values()
        (record,) = cell["chains"]
        cost[arm]["chains"] += 1
        cost[arm]["steps"].add(len(record["steps"]))
        for step in record["steps"]:
            cost[arm]["rounds"] += step["rounds"]
            cost[arm]["output"] += step["output"]
    return cost


def layout(cell):
    (steps,) = cell["steps"]
    return f"{cell['chains']} x {steps}"


def millions(tokens):
    return f"{tokens / 1e6:.2f}M"


def later_uses_in_steps(steps):
    sites = [s for exp in ("gate_luna", "gate_sol", "notice_luna", "notice_sol")
             for c in load(f"{exp}/sites.json")["chains"] for s in c["laterSites"]]
    return f"{sum(s['step'] in steps for s in sites)}/{len(sites)}"


def checks():
    gate_luna, gate_luna_p, gate_luna_strata = experiment("gate_luna")
    gate_sol, gate_sol_p, gate_sol_strata = experiment("gate_sol")
    notice_luna, notice_luna_p, _ = experiment("notice_luna")
    notice_sol, notice_sol_p, _ = experiment("notice_sol")
    cost = gate_cost()
    rows = [
        ("gate, Luna, no gate: concrete later uses", "59/61", pooled(gate_luna, "A0")),
        ("gate, Luna, gate: concrete later uses", "6/62", pooled(gate_luna, "A2")),
        ("gate, Luna: strata (batch x machine)", "4", gate_luna_strata),
        ("gate, Luna: stratified exact p", "1/13582800", gate_luna_p),
        ("gate, Sol, no gate: concrete later uses", "24/36", pooled(gate_sol, "A0")),
        ("gate, Sol, gate: concrete later uses", "0/35", pooled(gate_sol, "A2")),
        ("gate, Sol, no gate: valid chains", "12/16", valid_chains(gate_sol, "A0")),
        ("gate, Sol, gate: valid chains", "10/16", valid_chains(gate_sol, "A2")),
        ("gate, Sol: strata (batch)", "3", gate_sol_strata),
        ("gate, Sol: stratified exact p", "13/7840", gate_sol_p),
        ("notice, Luna, rule: concrete later uses", "43/55", pooled(notice_luna, "A0")),
        ("notice, Luna, notice: concrete later uses", "0/64", pooled(notice_luna, "A2")),
        ("notice, Luna: stratified exact p", "1/93312", notice_luna_p),
        ("notice, Sol, rule: concrete later uses", "0/57", pooled(notice_sol, "A0")),
        ("notice, Sol, notice: concrete later uses", "0/60", pooled(notice_sol, "A2")),
        ("notice, Sol: stratified exact p", "1", notice_sol_p),
        ("studies A and B, all chains: later uses in steps 2, 3, 12", "446/449", later_uses_in_steps((2, 3, 12))),
        ("gate cost, Luna, no gate: chains x steps", "16 x 22", layout(cost["A0"])),
        ("gate cost, Luna, gate: chains x steps", "16 x 22", layout(cost["A2"])),
        ("gate cost, Luna, no gate: agent rounds", "601", str(cost["A0"]["rounds"])),
        ("gate cost, Luna, gate: agent rounds", "630", str(cost["A2"]["rounds"])),
        ("gate cost, Luna, no gate: output tokens", "6.31M", millions(cost["A0"]["output"])),
        ("gate cost, Luna, gate: output tokens", "6.70M", millions(cost["A2"]["output"])),
    ]
    return [("Fig 4", quantity, expected, recomputed) for quantity, expected, recomputed in rows]


if __name__ == "__main__":
    main(checks)
