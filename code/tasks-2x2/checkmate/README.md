# Checkmate task of studies C and D (share links)

The Checkmate runs of the single-step studies (study C, the 2x2; study D, three examples) all use one designed feature task: time-limited share links. It is not one of the 22 pull-request tasks in `code/tasks/tasks/`.

| File | What it is |
|---|---|
| `task/TASK.md` | The task statement. The agents received it in Chinese; this is a faithful English translation. The statement carries the public contract itself; this task has no separate `CONTRACT.json`. |
| `hidden-tests/share-links.test.ts` | The hidden test we wrote. It uses the harness in `code/tasks/hidden-tests/tools/`. |
| `tools/prep_noiface.v1.py` | The script that builds the "code does not follow" start state: it removes the interface from every controller, repository and service class (61 classes) of the "code follows" state. Usage is in its first lines. It needs `code/checkers/anchor-ast/`. |

Run order and seeds of study C on Checkmate: `code/analysis/fig2_2x2/checkmate/PLAN_2X2.v1.json` (`orderSeed` 1708880165, `permSeed` 1128022692). Study D: `data/fig3_anchors/PLAN_ANCHOR3.v1.json`. Rule sentence: `code/configs/checkmate/RULE_SENTENCE_CLAUDE_MD.txt`. Study D start states: `code/anchors/prep_anchor3.v1.py`.

## What is missing, and why

- **The "code follows" start state.** It is upstream Checkmate at the pinned commit plus 12 earlier designed feature steps with our reference solutions (the plan calls it `ref-c9 o4 step-12`). A diff of that state against upstream repeats upstream source lines, and this repository stores no upstream source, so the state is not shipped. Its git tree ids are recorded per run in the original run records; the 12 earlier task statements and reference solutions are available from the author on request.
- **The recorded output of `prep_noiface.v1.py`** (the diff and the scenario file), for the same reason.
- **Per-run code of the 80 + 40 runs.** Only the scanner verdicts are shipped (`data/fig2_2x2/checkmate.json`, `data/fig3_anchors/`).
