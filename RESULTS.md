# Where each number comes from

Each main number of the final report, the data file behind it, and the check that recomputes it. Run all checks with `./verify.sh`. Study letters follow Table 1 of the report. Rows marked *artifact check* are extra diagnostics of this repository; they are not numbers of the report.

**Language.** In the experiments the Checkmate task statements and the harness prompts were in Chinese; the element-web, navidrome and go-zero tasks, the rule sentences and the checker messages were in English. The files here are faithful English translations of the Chinese ones. No number below depends on the translation: every check reads recorded run data.

**What is scored.** Every count is a structural violation in a first draft, whether or not that draft passed its hidden tests.

## Study A, no checker: where the agent drifts (report Figure 2)

Data: `data/fig1_chains/`. Check: `python3 verify/fig1_chains.py`.

| Number | Value | File |
|---|---|---|
| Steps per model | 16 chains x 22 steps = 352 | `rule_findings_round1.csv` |
| Boundary breaks, Luna (layering / ownership / composition root / data access) | 2 / 3 / 3 / 22 | `rule_findings_round1.csv` |
| Boundary breaks, Sol | 0 / 5 / 0 / 0 | `rule_findings_round1.csv` |
| New classes failing the convention (all 16 chains) | Luna 54/56, Sol 50/79, human authors 0/6 new classes | `new_classes_round1.csv` |
| Later uses that bypass the interface, valid chains only | Luna 59/61 (16 of 16 chains), Sol 24/36 (12 of 16 chains) | `data/fig4_gate_notice/`, see below |
| Later uses that bypass the interface, human authors | 0/4 later uses | `later_use_sites_round1.csv` |
| Post hoc, all 16 chains: later uses of classes that failed the rule at creation | Luna 59/61, Sol 26/26 | both files, joined by chain and class |
| Post hoc, all 16 chains: later uses of classes that passed the rule at creation | Sol 0/16 | both files |

Populations. A *valid* chain has at least 3 later uses; only valid chains enter the tests of studies A and B. All ratios of later uses are pooled use sites; the tests compare chain rates. Sol's 24/36 (12 valid chains) and 26/42 (= 26/26 + 0/16, all 16 chains) are the same runs counted over different chains. The 80 sites that could not be judged (12 composition root, 68 data access) are an artifact check.

## Study C: rule file x existing code (report Table 2)

Data: `data/fig2_2x2/checkmate.json`, `element-web.json`, `navidrome-r2.json`, `go-zero.json`, one row per run; GPT-6 Luna only. Every eligible run counts, whether or not its first draft passed the hidden tests. Check: `python3 verify/fig2_2x2.py`.

| Repository | Neither | Rule only | Code only | Both | Rule term (Holm p) | Code term (Holm p) |
|---|---|---|---|---|---|---|
| Checkmate | 0.000 | 0.183 | 0.700 | 0.850 | +0.167 (0.0035) | +0.683 (0.0002) |
| element-web | 0.000 | 0.350 | 0.900 | 1.000 | +0.225 (0.003) | +0.775 (0.0002) |
| navidrome | 0.000 | 1.000 | 0.500 | 1.000 | +0.750 (0.0002) | +0.250 (0.0003) |
| go-zero | 0.850 | 1.000 | 1.000 | 1.000 | +0.075 (0.095) | +0.075 (0.095) |

The check reruns the permutation test (10,000 draws) with the seed stored in each file (`permSeed`) and gets the recorded p values. The go-zero p values are an artifact check; the report gives only its cell means.

## Study D: three examples kept (report section 4.2)

Data: `data/fig3_anchors/RESULTS_ANCHOR3_AST.v1.json` (per run, per class), `PLAN_ANCHOR3.v1.json` (arms, pairs, seed). Check: `python3 verify/fig3_anchors.py`.

| Number | Value |
|---|---|
| Mean share of new classes with an interface | 0.15 -> 0.40 |
| Holm p (paired sign-flip test, 10,000 draws, seed 207147758) | 0.0104 |
| Holm p with the other draw order (*artifact check*) | 0.0108 |
| Exact p over all 2^20 sign flips, unadjusted (*artifact check*) | 0.00433 |
| Repositories / controllers / services | 9 -> 16 of 20, 0 -> 6 of 20, 0/19 -> 2/20 |
| All new classes compliant in one run | 0/20 and 0/20 |

Two scripts, two draw orders. The reported value comes from the syntax-tree readout, which drew the share test from the seeded generator first: 0.0052 before Holm, 0.0104 after. The shipped original script `code/anchors/analyze_anchor3.v1.py` draws the all-compliant test first; with the same data and seed that order gives 0.0054 and 0.0108. `verify/fig3_anchors.py` computes both. The exact p does not depend on seed or order, and the conclusion is the same.

## Studies A and B: gate and notice (report Table 3)

Data: `data/fig4_gate_notice/` (`gate_luna/`, `gate_sol/`, `notice_luna/`, `notice_sol/`: per-chain use sites, arm and stratum of each chain). Check: `python3 verify/fig4_gate_notice.py`.

Pooled use sites from valid chains (at least 3 later uses); the p values compare chain rates. A and B are separate studies and are not compared.

| Study | GPT-6 Luna | GPT-6.1 Sol |
|---|---|---|
| A, no checker -> gate | 59/61 -> 6/62, p = 1/13,582,800 | 24/36 -> 0/35, p = 13/7,840 |
| B, rule only -> rule + notice | 43/55 -> 0/64, p = 1/93,312 | 0/57 -> 0/60, p = 1 |

The p values are exact: the check enumerates every relabelling of chains inside the strata. No seed is involved.

Gate cost for Luna (`gate_luna_cost/`, one file per chain): agent rounds 601 -> 630 (about 5% more), output tokens 6.31M -> 6.70M (about 6% more). Cost counts every round, repair rounds included; the rule counts above use first drafts only.

Across all chains of both studies and both models, 446 of 449 later uses (99.3%) fall in steps 2, 3 and 12 (check: `studies A and B, all chains: later uses in steps 2, 3, 12`).

## Numbers in the report that this repository does not recompute

These come from analysis outputs that are not shipped as per-run data. They are reported as in the report, not verified here.

- Study E (element-web long chain): 0 changes to `implements` on existing ViewModels in 300 steps.
- Study F (position): slope -0.141, corrected p = 0.41.
- Section 3 and Part 3, human authors: 0 breaks of the four module boundaries. It comes from running the checker on the human changes; `rule_findings_round1.csv` has no human rows.
- Gate details: named classes fixed on the spot (Luna 52/53, Sol 44/44); creation-time compliance with the gate (3/56 against 2/56); first-draft test pass rates (0.727 and 0.754).
- Checker calibration: 48 of 48 expected verdicts; an independent blind model judge agreed on all 39 judgeable class declarations (one of 40 unjudgeable); 73 of 74 existing classes follow the convention.
- Studies E and F: their task statements, configs and run data are outside this package.
- No scanner rerun on code. An earlier version rebuilt 12 first drafts from upstream Checkmate plus patches; the patches repeated upstream source lines, so they were removed. All checks start from recorded scanner output.
