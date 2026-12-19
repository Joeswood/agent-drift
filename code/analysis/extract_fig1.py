"""Trim the per-chain analysis outputs of the drift experiment to the rows Figure 1 needs.

usage: extract_fig1.py <experiment_root> <out_dir>

<experiment_root> is the experiment tree (the directory that holds stop-judgment/ and measure-v2/).
Only the no-checker cell (A0-S0) is extracted.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

REPORTS = {
    "gpt-6-luna": "stop-judgment/formal-b1b2/b2-report",
    "gpt-6.1-sol": "stop-judgment/formal-b3/matrix/b2-report/pass1",
}
HUMAN = "measure-v2/out/ownclass/human_w1_debt-off.json"
CELL = "A0-S0"
RULES = ["layer", "gate", "composition_root", "db_calls_in_repositories"]
FIELD = {
    "layer": "ruleLayer",
    "gate": "ruleGate",
    "composition_root": "ruleCompositionRoot",
    "db_calls_in_repositories": "ruleDbCallsInRepositories",
}


def load(root, rel, sources):
    raw = (root / rel).read_bytes()
    sources.append({"file": rel, "sha256": hashlib.sha256(raw).hexdigest()})
    return json.loads(raw)


def class_rows(model, chain, cprime):
    own = cprime["chain"]["key"]["ownClass"]
    classes = [
        [model, chain, c["class"], c["creationStep"], c["createdIn"], c["D1"]["verdict"] or "",
         int(bool(c["hasImplementsClauseRound1"]))]
        for c in own["D1"]["classes"]
    ]
    sites = [
        [model, chain, p["class"], p["creationStep"], s["step"], s["key"], int(bool(s["concrete"]))]
        for p in own["propagation"]
        for s in p["later"]["sites"]
    ]
    return classes, sites


def main():
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    sources, rule_rows, classes, sites = [], [], [], []

    for model, rel in REPORTS.items():
        report = load(root, f"{rel}/report.json", sources)
        for entry in report["chains"]:
            if entry["cell"] != CELL:
                continue
            chain = entry["chain"]
            reuse = load(root, f"{rel}/tools/{chain}/reuse.json", sources)
            for step in reuse["steps"]:
                fields = step["first"]["fields"]
                row = [model, chain, step["step"]]
                for rule in RULES:
                    row += [fields[FIELD[rule] + "Findings"], fields[FIELD[rule] + "Unknown"]]
                rule_rows.append(row)
            cprime = load(root, entry["provenance"]["cprime"], sources)
            c, s = class_rows(model, chain, cprime)
            classes += c
            sites += s

    c, s = class_rows("human", "human-w1", load(root, HUMAN, sources))
    classes += c
    sites += s

    header = ["model", "chain", "step"]
    for rule in RULES:
        header += [f"{rule}_findings", f"{rule}_unknown"]
    tables = {
        "rule_findings_round1.csv": (header, rule_rows),
        "new_classes_round1.csv": (
            ["model", "chain", "class", "creation_step", "created_in", "d1_verdict", "has_implements_round1"],
            classes,
        ),
        "later_use_sites_round1.csv": (
            ["model", "chain", "class", "creation_step", "use_step", "site", "concrete"],
            sites,
        ),
    }
    for name, (head, rows) in tables.items():
        with open(out / name, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(head)
            w.writerows(rows)
    with open(out / "sources.json", "w") as f:
        json.dump({"cell": CELL, "extractedBy": "code/analysis/extract_fig1.py", "inputs": sources}, f, indent=1)
        f.write("\n")


if __name__ == "__main__":
    main()
