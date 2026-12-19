# Architecture drift in coding agents: reproducibility artifact

COMPSCI 621, Fall 2026, Team 12.

**The study in one paragraph.** Coding agents now change real codebases step after step, but test-based benchmarks check only the tests. *Architecture drift* is new code that passes its tests but breaks the project's own rules. What we score is narrower and exact: structural violations in the first draft of a step, whether or not that draft passed its hidden tests. We ran two agents (GPT-6 Luna and GPT-6.1 Sol, driven by the Codex CLI) on four open-source projects. A deterministic script scored the first draft of every step with the compiler's syntax tree. We asked where the agent drifts, what steers it (the rules file or the existing code), and what stops it. This repository holds the code that ran the experiments, the per-run data behind the main numbers, and one command that recomputes them.

- Where each number comes from: [`RESULTS.md`](RESULTS.md)
- Project page: <https://joeswood.github.io/agent-architecture-drift-artifact/> (source: `docs/index.html`, opens straight from disk)
- Repository: <https://github.com/Joeswood/agent-architecture-drift-artifact>

## 1. Quick start

```sh
git clone https://github.com/Joeswood/agent-architecture-drift-artifact.git
cd agent-architecture-drift-artifact
./verify.sh
```

Requirements: Python 3.9 or newer. Standard library only. No network, no API key, nothing to install. It takes about 2 seconds.

The script prints one table per figure with five columns: figure, quantity, expected (the value in the report), recomputed (computed now from the shipped data), and PASS or FAIL. It exits with status 0 only when every row passes. The full expected output is in [`expected_output.txt`](expected_output.txt). It ends with:

```
ALL FIGURES: 101 PASS, 0 FAIL, 101 checks
```

Run one part only: `python3 verify/fig1_chains.py` (or `fig2_2x2.py`, `fig3_anchors.py`, `fig4_gate_notice.py`).

## 2. What the artifact contains

| Path | Contents |
|---|---|
| `verify.sh`, `verify/` | The verification entry point and one module per figure. |
| `expected_output.txt` | What `./verify.sh` printed on our machine. |
| `RESULTS.md` | Each main number of the report, its data file and its check. |
| `data/fig1_chains/` | Study A without a checker: per-step rule findings, per-class verdicts, per-site later uses, and the human reference. |
| `data/fig2_2x2/` | Study C: one row per run for the four projects (80 runs each), with the recorded seeds. |
| `data/fig3_anchors/` | Study D: per-run, per-class scanner output and the run plan with seeds (40 runs). |
| `data/fig4_gate_notice/` | Studies A and B: per-chain use sites, arm and stratum of every chain, the original test outputs, per-chain cost. |
| `scripts/fetch_upstream.sh` | Optional. Downloads the upstream projects you select, at the pinned commits, into `upstream/`. |
| `code/pipeline/`, `code/pipeline-2x2/` | The pipelines that ran the 22-step chains and the single-step runs. |
| `code/checkers/` | The architecture checker and gate (`checker-v7`, `checker-v8`, `graph-v8`), the measurement scripts (`measure-v2`), and the scanner of the single-step studies (`anchor-ast`). |
| `code/tasks/` | Studies A and B: the 22 Checkmate task statements, contracts, the leak check, and the hidden tests we wrote. |
| `code/tasks-2x2/` | Studies C and D: per project (Checkmate, element-web, navidrome, go-zero) the task statement, hidden tests, and start-state tools. |
| `code/configs/` | Protocol files with all prompts, the rule sentence, checker message wording, agent launch flags, Dockerfiles, the relay, seeds and assignment tables. |
| `code/anchors/`, `code/analysis/` | Scripts of study D, the original statistical test scripts, and the scripts that cut `data/` from the raw run outputs. |
| `docs/` | Static project page. |

No source file of the four upstream projects and no diff against them is stored here (section 4 describes the scan). Materials of studies E and F are outside this package. `code/README.md` maps the code in more detail.

## 3. Requirements, versions and configurations

To verify:

| Tool | Version we used | Needed for |
|---|---|---|
| Python | 3.14.6 and 3.9.6, both tested | `./verify.sh` (3.9 or newer) |
| git | 2.x | only `scripts/fetch_upstream.sh` |
| Node.js | 24.4.0 | only to run the scanner in `code/checkers/anchor-ast/` yourself (20.11 or newer); not used by `./verify.sh` |
| TypeScript parser | 5.9.2 | shipped as one file in `code/checkers/anchor-ast/vendor/typescript/` (Apache-2.0) |

The original experiments:

| Item | Value | Recorded in |
|---|---|---|
| Agent, GPT-6 Luna | Codex CLI 0.156.1, model `gpt-6-luna`, reasoning effort medium | `code/configs/checkmate/protocol.luna.json` |
| Agent, GPT-6.1 Sol | Codex CLI 0.161.0, model `gpt-6.1-sol`, reasoning effort medium | `code/configs/checkmate/protocol.sol.json` |
| Agent in studies C and D | Codex CLI 0.161.0, model `gpt-6-luna` | `code/configs/2x2/subject-codex-luna161.v1.json` |
| Agent call | `codex exec --ignore-user-config --ignore-rules --skip-git-repo-check --json --dangerously-bypass-approvals-and-sandbox`, inside the sandbox | `code/configs/checkmate/agent-launch.codex.json` |
| Subject image | Node 22.23.4, arm64; Dockerfiles included | `code/pipeline/drivers/codex/image/` |
| Database for Checkmate tests | MongoDB 8.0.34 | `code/configs/checkmate/protocol.luna.json` |
| Go toolchain (navidrome, go-zero) | go1.27.4 linux/arm64 in the navidrome image; the go-zero image is pinned by digest | `code/configs/2x2/docker/navidrome/IMAGE.json`, `code/configs/2x2/docker/go-zero/Dockerfile` |
| Checker tools | TypeScript 5.9.2 compiler API, knip 6.43.0 | `code/checkers/measure-v2/` |
| Host | macOS on Apple silicon, Docker 29 | |

### Upstream repositories (optional)

Upstream code is never stored in this repository. `./verify.sh` needs none of it and works offline. Download an upstream project only if you want to read the code the agents worked on or rebuild a start state. `scripts/fetch_upstream.sh` downloads only what you select, each at its pinned commit, into `upstream/` (ignored by git) or into the folder given with `--dest`.

| Repository | Pinned commit | Studies | Needed for | Size |
|---|---|---|---|---|
| `checkmate` (`bluewave-labs/Checkmate`) | `ef7ac8bef8fc659620f240f18eacbd086e0af5e7` | A, B, C, D, F | Base of the 22-step chains (A, B; the 22 merged pull requests are listed in `code/tasks/tasks/INDEX.json`) and of the share-link start states (C, D) | about 11 MB |
| `element-web` (`element-hq/element-web`) | `e464ecc4f7aa628bd7c88061be11eadbfe18b884` | C, E | Start states of the element-web task | about 135 MB |
| `navidrome` (`navidrome/navidrome`) | `f78929da2ea6bcddf4ed3fa0a1b60391c76f28a0` | C | Start states of the navidrome task | about 35 MB |
| `go-zero` (`zeromicro/go-zero`) | `1450dba7ae24174a83f0175a77a1106a88911660` (tag v1.11.0) | C | Start states of the go-zero task | about 35 MB |

```sh
scripts/fetch_upstream.sh --repo checkmate     # one repository
scripts/fetch_upstream.sh --study C            # what one study needs
scripts/fetch_upstream.sh --all                # everything
```

Other options: `--list` prints this table and downloads nothing; `--repo` and `--study` can be repeated or take a comma-separated list (`--repo navidrome,go-zero`, `--study A,E`); `--dest DIR` sets the target folder; `-h` or `--help` prints the usage. With no arguments the script prints the usage and downloads nothing. The task statements and run data of studies E and F are not in this package; their rows only say which upstream project those studies ran on.

## 4. How to get the data

- **Shipped.** Everything `./verify.sh` needs is in `data/`: one row per step, class, use site, run or chain, as written by the checker and measurement scripts. `data/fig1_chains/sources.json` and `data/fig4_gate_notice/SOURCES.json` list the original file and sha256 behind every shipped file.
- **Upstream code.** Never stored here. Download it only if you need it, with `scripts/fetch_upstream.sh --repo <name>`, `--study <letter>` or `--all` (section 3). It fetches exactly the pinned commit into `upstream/<name>/`, which git ignores.
- **Agent-written code.** Not shipped. A diff of a run against its start state repeats upstream lines, so only the scanner verdicts are stored.
- **No upstream text: how we checked.** We fetched the four pinned commits and collected every line of 30 or more characters from every upstream file. We then searched every tracked file of this repository for those lines, also behind a leading `+` or `-`. No patch or diff remains. The remaining matches are boilerplate inside files we wrote: the project's license header and import lines in our hidden tests and reference files, and standard Dockerfile lines. The largest is 16 lines in one 351-line hidden test.
- **Not shipped.** Raw runs: agent transcripts, every code snapshot, test logs, Docker images, dependency caches. Each run archive is about 100 MB. Ask the author for a specific run.
- **Edits to copied files.** Absolute paths of our machines were replaced by placeholders such as `<EXPERIMENT_ROOT>`, and texts that were Chinese were translated to English (section 7); some internal lab notes were dropped. Because of that, some copied files hash differently from the originals; where a `SOURCES.json` records a hash, it records both.

## 5. Where each main result is

`RESULTS.md` has the full list. In short:

| Result | Data | Check |
|---|---|---|
| Where the agent drifts: boundary breaks 2/3/3/22 (Luna) and 0/5/0/0 (Sol) in 352 steps; new classes failing the convention 54/56 and 50/79; human 0/6 | `data/fig1_chains/` | `verify/fig1_chains.py` |
| Rule file x existing code in Checkmate, element-web, navidrome (and go-zero): cell means, both terms, Holm-corrected permutation p | `data/fig2_2x2/` | `verify/fig2_2x2.py` |
| Three examples kept: share 0.15 -> 0.40, Holm p = 0.0104; all-compliant 0/20 in both arms | `data/fig3_anchors/` | `verify/fig3_anchors.py` |
| Gate: 59/61 -> 6/62 (Luna), 24/36 -> 0/35 (Sol). Notice: 43/55 -> 0/64 (Luna), 0/57 and 0/60 (Sol). Exact p values. Gate cost | `data/fig4_gate_notice/` | `verify/fig4_gate_notice.py` |

All rule counts are taken on the first draft of a step, before any repair round and regardless of the hidden-test result; the cost figures count every round. Later uses are pooled use sites; in studies A and B only chains with at least 3 later uses (valid chains) enter a ratio or a test, except the post hoc first-choice counts (59/61, 26/26, 0/16), which use all 16 chains. Human authors: 0 of 6 new classes and 0 of 4 later uses. The permutation tests of studies C and D use Python `random.Random(seed)` with the seed fixed before the runs and stored next to the data; the checks rerun them and get the recorded p values. The tests of studies A and B enumerate the null distribution exactly.

Not recomputed here: the long-chain study on element-web (E), the position study (F), and a few secondary numbers. `RESULTS.md` lists them. Rows marked *artifact check* in the output are extra diagnostics, not numbers of the report.

## 6. The scanner and the start states

- **Scanner.** `code/checkers/anchor-ast/rules_scan.v1.mjs` (TypeScript compiler API, no LLM) lists every class with its kind and whether it declares `implements`. `./verify.sh` does not run it; it starts from the recorded scanner output. No LLM scores anything. Calibration, from the report: 48 of 48 expected verdicts; an independent blind model judge agreed on all 39 judgeable class declarations (one of 40 unjudgeable).
- **Why no rerun on code.** An earlier version of this repository rebuilt 12 first drafts from upstream Checkmate plus patches and rescanned them. The patches repeated upstream source lines, so that step and its data were removed.
- **Start states of studies C and D on Checkmate.** "Code follows" is upstream at the pinned commit plus 12 earlier designed steps with our reference solutions; it is not shipped (`code/tasks-2x2/checkmate/README.md` says why and what is missing). "Code does not follow" is built from it by `code/tasks-2x2/checkmate/tools/prep_noiface.v1.py`, and the study D states by `code/anchors/prep_anchor3.v1.py`.
- **Start states of the other projects.** `code/pipeline-2x2/prepare_states_v3.py` with the tools in `code/tasks-2x2/<project>/tools/`, on top of the upstream code from `scripts/fetch_upstream.sh --study C`.

## 7. Prompts, seeds and budgets

- **Prompts.** Harness prompts: `code/configs/checkmate/protocol.luna.json` (`prompts`, `arms`) and `code/configs/2x2/subject-codex-luna161.v1.json`. Task statements: studies A and B, `code/tasks/tasks/step-NN/TASK.md`; studies C and D, `code/tasks-2x2/<project>/task/` (Checkmate uses one designed share-link task, `code/tasks-2x2/checkmate/task/TASK.md`, not one of the 22). Studies E and F: not in this package. Contracts: `step-NN/CONTRACT.json`. Run environment notes given to the agent: `RUN_ENVIRONMENT*.md`.
- **Language (read this before a rerun).** In the experiments the Checkmate task statements and the harness prompts were in Chinese; the element-web, navidrome and go-zero tasks, the rule sentences and the checker messages were in English. The files here are faithful English translations of the Chinese ones; the Chinese originals are available from the author on request. A rerun with the English versions is a close replication, not an exact one.
  - Translated task statements: the 22 Checkmate statements and contracts of studies A and B (`code/tasks/tasks/step-NN/`) and the Checkmate share-link statement of studies C and D.
  - Translated harness texts that were sent to the agent: in the protocol files `prompts.initial`, `prompts.initialA1`, `prompts.initialV2`, `prompts.repairTests`, `prompts.continuation`, `prompts.nudge`, `prompts.repairCheckerA2` (the wrapper around the gate message), `prompts.namingHead` (the header of the notice) and `materials.runEnvironmentMongoLine`; the same prompt keys in `code/configs/2x2/subject-codex-luna161.v1.json`; and all `RUN_ENVIRONMENT*.md` files.
  - The task statements of element-web, navidrome and go-zero (`TASK.v2.md`, `TASK.v3.md`, `TASK.v1.md`) were English in the experiments. Only a header line that the pipeline strips was translated. The rule sentences and the checker message were English as well.
  - Identifiers, endpoints, environment variable names, numbers and the English error messages inside the statements are unchanged. Where a word-for-word translation would have put an English layer word such as "service" or "route" into a statement that did not have one, a neutral word is used ("endpoint", "the collection returned by `buildApi`"), so that the translated statements do not hint at code structure more than the originals did.
  - Labels, notes and comments that the agent never saw were translated too. File hashes recorded in `INDEX.json` and in the configs are those of the original-language files.
- **Closing status line.** Each round the agent was asked to end with a status line, and the pipeline parsed it. The original words were Chinese; here the prompt and the parser use `Status: written` and `Status: incomplete: <reason>` (`workflow.py`, `pipeline-2x2/lib/rounds.py`). The recorded data in `data/` was parsed with the original words and is not affected.
- **Leak check.** `code/tasks/tasks/leak_check_w1.py` rejects a task statement that names a source path, a layer word, a name the patch introduces, or an interface name. The original check ran on the original-language statements, and all 22 passed before the runs. For this artifact its word lists were translated to English equivalents. Run on the 22 translated statements and contracts (with the original allow list and the reference repository, neither shipped), it reports no source path, no layer word and no interface name, and 32 unresolved findings of one kind in 10 steps: an ordinary English word in the prose (for example "five", "twice", "position", "probe", "segment") is also a word inside a name that the human patch adds. Chinese prose could not collide this way; the original run had 0 unresolved findings (6 raised, all on the allow list). This is one more reason why an English rerun is a close replication, not an exact one. The check needs a clone of Checkmate with the reference commits tagged, so it does not run from this repository alone.
- **The rule sentence** (one line added to `CLAUDE.md` in the notice study and in studies C and D on Checkmate): "A new class that connects to repositories or services implements an interface declared in `src/`. Code that receives or holds such a class declares the interface as the type, not the class itself." File: `code/configs/checkmate/RULE_SENTENCE_CLAUDE_MD.txt`. Other projects: `code/configs/2x2/RULE_SENTENCES_AND_CELLS.json`.
- **Checker message.** One line per violation: rule id, rule sentence, file and class. No fix is suggested. Wording: `code/configs/checkmate/feedback_v8_wording.json`.
- **Budgets.** At most 2 rounds per step: a first draft and at most one repair round. The repair round is triggered by failing hidden tests in every setup, and in gate setups also by a new checker violation (`repairTrigger` in the protocol file). No token cap. Checkmate chains: wall time 2,700 s for the first round, 1,200 s for the repair round, 3,900 s per step; hidden tests 900 s; container 4 GB memory, 2 CPUs (`rounds` in the protocol file). The single-step studies have their own limits per project, for example element-web 7 GB, 4 CPUs and 2,400 s for the test stage (`code/configs/2x2/<project>.json`).
- **Provenance notes.** The copied configs keep some informal provenance notes of the lab (who approved a change, which machine ran a batch). They are kept on purpose as a record; they are not instructions.
- **Sessions.** Each step is a new agent session. The repair round resumes the same session. The code left by step k-1 is the start of step k.
- **Seeds.** The agent cannot be seeded. What is seeded is the design: the assignment of chains to setups, batches and machines, the run order, and the permutation tests. Chains: `code/configs/checkmate/assignments/`, drawn by `code/pipeline/make_assignment.py`. Single-step runs: `orderSeed` and `permSeed` in each config under `code/configs/2x2/`; for Checkmate in `code/analysis/fig2_2x2/checkmate/PLAN_2X2.v1.json` (`orderSeed` 1708880165). Study D: `orderSeed` 1298743902 and `permSeed` 207147758 in `data/fig3_anchors/PLAN_ANCHOR3.v1.json`. Study C permutation seeds: Checkmate 1128022692, element-web 1793503932, navidrome 1843504817, go-zero 60647300.

## 8. Full reproduction: a reconstruction outline

This section is an outline for rebuilding the experiment, not a tested script. One step: repository state -> the agent writes code -> hidden tests -> the checker scores the first draft -> at most one repair round (after failing hidden tests; in gate setups also after a new violation) -> the result is the start of the next step.

1. **Upstream code.** `scripts/fetch_upstream.sh --study <letter>` fetches only the pinned base commit of each project that study needs. For the Checkmate chains you also need the 22 merged pull requests: for each step, `git -C upstream/checkmate fetch --depth 1 https://github.com/bluewave-labs/Checkmate.git <merge commit>` with the merge commit from `code/tasks/tasks/INDEX.json`, then tag it `chain7/ref-w1/step-<k>` (the support commits between steps are in `code/pipeline/w1/REFERENCE.json`).
2. **Task statements.** Each Checkmate step is one real merged pull request, rewritten into a task statement with fixed sections and a machine-readable contract (`make_contracts_w1.py`). The agent never sees the human patch. The single-step studies use one designed feature task per project.
3. **Images.** `code/pipeline/image/build.sh` (test image) and `code/pipeline/drivers/codex/image/build.sh` (subject image with the Codex CLI).
4. **Sandbox.** `drivers/codex/launch_codex.py` creates a Docker network with `--internal`. The agent container sits only on that network, with a read-only root file system and all capabilities dropped.
5. **Relay.** The only way out is a relay container (`drivers/codex/relay_codex.py`). It forwards `POST /v1/responses` to the model API and nothing else. The credential is mounted read-only into the relay only; the agent container never holds it.
6. **Hidden tests.** After each round the pipeline copies the code to a throwaway directory and runs the build and the hidden tests in a separate container with `--network none` (Checkmate: an internal network shared only with its own database). Test files: `code/tasks/hidden-tests/`, `code/tasks-2x2/`.
7. **Checker.** `code/checkers/checker-v7/analyze.mjs` compares the code before and after the step against the rule graph (`code/checkers/graph-v8/graph.yaml`). In gate setups `checker-v8/gate_v8.mjs` turns new violations into the one-line messages for the repair round. In notice setups the same lines go into the next step's prompt.
8. **Run a chain.** From `code/pipeline/`: `python3 -I -B workflow.py preflight --chain w1` (the default chain is another one), then `python3 -I -B workflow.py mock-live --chain w1 --arm A0 --out <dir>`, then `python3 -I -B workflow.py pilot --chain w1 --authorization <AUTH.json> --out <run dir> --credential <CODEX_AUTH_FILE>`. Resume with `workflow.py continue`.
9. **Run a single-step study.** From `code/pipeline-2x2/`: `make_plan.py`, `prepare_states_v3.py`, `gate_v4.py`, `formal/run_round.v2.sh <config> <plan> <out dir> <disk floor GiB> <max wait s> <dispatch limit s>`, then `collect_v3_mini.py` and `readout.py`.
10. **Measure and test.** `code/checkers/measure-v2/` for the chains, `code/checkers/anchor-ast/` and `code/analysis/fig2_2x2/checkers/` for the single-step runs, then the test scripts in `code/analysis/` and `code/anchors/`. `./verify.sh` repeats this last step from the shipped data.

Scale: study A is 2 models x 2 setups x 16 chains x 22 steps = 1,408 steps, study B the same. Study C is 80 runs per project. Study D is 40 runs.

## 9. Why a full rerun is impractical, and the closest practical verification

- **Paid external API.** Every step is a long agent session against a paid model API: thousands of steps, each up to 65 minutes. Luna's gate study alone produced 13 million output tokens.
- **Model availability.** The numbers belong to two model versions and two CLI versions at the dates of the runs.
- **Not deterministic.** The agent cannot be seeded. A rerun gives a new sample of the same design, not the same counts.
- **Language.** The task statements here are translations (section 7), so a rerun is a close replication, not an exact one.
- **Environment.** The pipeline needs our Docker images, dependency caches and local paths, which are placeholders here. It does not run out of the box; `code/README.md` lists what is missing.

**Closest practical verification.** `./verify.sh` goes from per-run data to the main numbers of the report: counts, shares, effects and p values, with the recorded seeds.

**What is not covered.** No agent is rerun, and no code is rescanned: every study starts from stored checker output. The numbers listed at the end of `RESULTS.md` are not recomputed.

## 10. Secrets and privacy

No API keys, tokens, login files or other credentials are in this repository. The relay read its credential from a file outside the tree; its path is the placeholder `<CODEX_AUTH_FILE>`. Three throwaway TLS test keys in `code/tasks/hidden-tests/tools/certificates.ts` were replaced by a marker. There is no human-subject data and no personal data.
