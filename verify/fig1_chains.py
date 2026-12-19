import csv

from common import DATA, main

DIR = DATA / "fig1_chains"
RULES = ["layer", "gate", "composition_root", "db_calls_in_repositories"]
LUNA, SOL, HUMAN = "gpt-6-luna", "gpt-6.1-sol", "human"


def rows(name, model):
    with open(DIR / name, newline="") as f:
        return [r for r in csv.DictReader(f) if r["model"] == model]


def size(model):
    steps = rows("rule_findings_round1.csv", model)
    chains = {r["chain"] for r in steps}
    per_chain = {sum(1 for r in steps if r["chain"] == c) for c in chains}
    return f"{len(chains)} x {'/'.join(str(n) for n in sorted(per_chain))} = {len(steps)}"


def breaks(model):
    steps = rows("rule_findings_round1.csv", model)
    return " / ".join(str(sum(int(r[f"{rule}_findings"]) for r in steps)) for rule in RULES)


def unjudged(model):
    steps = rows("rule_findings_round1.csv", model)
    return str(sum(int(r[f"{rule}_unknown"]) for r in steps for rule in RULES))


def interface(model, verdict):
    judged = [
        r for r in rows("new_classes_round1.csv", model)
        if r["created_in"] == "round1" and r["d1_verdict"] in ("pass", "fail")
    ]
    return f"{sum(1 for r in judged if r['d1_verdict'] == verdict)}/{len(judged)}"


def later_concrete(model):
    sites = rows("later_use_sites_round1.csv", model)
    return f"{sum(int(r['concrete']) for r in sites)}/{len(sites)}"


def later_by_verdict(model, verdict):
    verdict_of = {(r["chain"], r["class"]): r["d1_verdict"] for r in rows("new_classes_round1.csv", model)}
    sites = [r for r in rows("later_use_sites_round1.csv", model) if verdict_of.get((r["chain"], r["class"])) == verdict]
    return f"{sum(int(r['concrete']) for r in sites)}/{len(sites)}"


def checks():
    order = "layering / module ownership / composition root / data access"
    return [
        ("Fig 1", "Luna, no checker: chains x steps", "16 x 22 = 352", size(LUNA)),
        ("Fig 1", "Sol, no checker: chains x steps", "16 x 22 = 352", size(SOL)),
        ("Fig 1", f"Luna boundary breaks ({order})", "2 / 3 / 3 / 22", breaks(LUNA)),
        ("Fig 1", "Luna sites the checker could not judge", "80", unjudged(LUNA)),
        ("Fig 1", f"Sol boundary breaks ({order})", "0 / 5 / 0 / 0", breaks(SOL)),
        ("Fig 1", "Luna new classes that fail the interface rule", "54/56", interface(LUNA, "fail")),
        ("Fig 1", "Luna new classes that pass the interface rule", "2/56", interface(LUNA, "pass")),
        ("Fig 1", "Sol new classes that fail the interface rule", "50/79", interface(SOL, "fail")),
        ("Fig 1", "Sol new classes that pass the interface rule", "29/79", interface(SOL, "pass")),
        ("Fig 1", "Human new classes that pass the interface rule", "6/6", interface(HUMAN, "pass")),
        ("Fig 1", "Human later uses that bypass the interface", "0/4", later_concrete(HUMAN)),
        ("Fig 1", "Luna later uses that bypass, classes created without the interface", "59/61", later_by_verdict(LUNA, "fail")),
        ("Fig 1", "Sol later uses that bypass, classes created without the interface (all chains)", "26/26", later_by_verdict(SOL, "fail")),
        ("Fig 1", "Sol later uses that bypass, classes created with the interface (all chains)", "0/16", later_by_verdict(SOL, "pass")),
    ]


if __name__ == "__main__":
    main(checks)
