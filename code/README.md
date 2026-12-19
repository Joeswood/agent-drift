# code/

This folder holds the code that produced the data. It is a trimmed copy of the experiment tree.

Nothing here runs out of the box. The pipeline has hard-coded paths, needs local Docker images, a clone of each target repo, and model API access. See "What is missing" below. To check the numbers, use `./verify.sh` in the repository root.

## Edits made to the copies

- Private paths were replaced by placeholders (table below).
- Task statements, contracts, prompts and other texts that were Chinese in the experiments are English translations here. Labels, notes and comments were translated as well; some internal lab notes were dropped. See section 7 of the top-level README.
- Three throwaway TLS test keys and two fake key strings were replaced by markers.

| Placeholder | Meaning |
|---|---|
| `<EXPERIMENT_ROOT>` | root of the experiment tree |
| `<PROJECTS_ROOT>`, `<HOME>`, `<USER>` | other home paths and the user name |
| `<NAS_ROOT>` | network storage where finished runs were archived |
| `<SCRATCH>`, `<SESSION_DIR>` | temporary session folders |
| `<CODEX_AUTH_FILE>` | Codex CLI login file; mounted read-only into the relay container only |
| `<MINI_HOST>`, `<SSH_KEY_FILE>` | second run machine and its ssh key |

## Map

| Folder | What it is |
|---|---|
| `pipeline/` | Pipeline of the 22-step Checkmate chains (studies A and B). Files that differ for GPT-6.1 Sol sit next to the Luna ones as `*.sol.*`. |
| `pipeline-2x2/` | Single-step pipeline of studies C and D (rule file yes/no x existing code follows the rule yes/no). |
| `checkers/checker-v7/` | Architecture checker: dependency graph rules, decision points, feedback text. |
| `checkers/checker-v8/` | Gate on top of checker-v7: names the violations for the repair round. |
| `checkers/graph-v8/` | The architecture rule graph (`graph.yaml`) that the checker reads. |
| `checkers/measure-v2/` | Offline measures computed on run snapshots; the main measure of studies A and B. |
| `checkers/anchor-ast/` | Syntax-tree scanner of the single-step studies (`rules_scan.v1.mjs`, role table), with the TypeScript 5.9.2 parser vendored as one file. `./verify.sh` reads its recorded output; it does not run it. |
| `tasks/` | The 22 task statements and contracts of the Checkmate chain, the leak check, name tables, and the hidden tests with their harness (`tasks/hidden-tests/`). |
| `tasks-2x2/` | Per project (Checkmate, element-web, navidrome, go-zero): task statement, tools, checker, hidden tests. `tasks-2x2/checkmate/README.md` lists what is missing for Checkmate. |
| `configs/checkmate/` | Protocol (prompts, rounds, limits) for both models, agent launch config, rule sentence, gate wording, run environment text, seeds and assignments, launch scripts, Dockerfiles, relay source. |
| `configs/2x2/` | Final configs of the three projects, subject config, rule sentences and cells, Dockerfiles, run environment texts. |
| `anchors/` | Study D (three examples): build the start states, make the plan, dispatch, analyse. |
| `analysis/` | Original test scripts (`h2_strat_*.py`, `cost_cells.py`, `fig2_2x2/`) and the scripts that cut `data/` from the raw outputs (`extract_fig1.py`, `extract_fig2.py`). |

## Entry points

Checkmate chains (`pipeline/`):

- `workflow.py` is the only entry point. Modes: `plan`, `preflight`, `dry-run`, `mock-live`, `pilot`, `continue`.
- `protocol.json` holds every setting: prompts, rounds, time limits, arms, start codes, images.
- `drivers/codex/launch_codex.py` builds the sandbox: internal Docker network, relay, subject container.
- `drivers/codex/relay_codex.py` is the relay. It forwards model API calls only.
- `drivers/codex/agent_entry_codex.py` runs inside the subject container and calls `codex exec`.
- `floor_entry.py` runs build and hidden tests in a container without network.
- `make_assignment.py` draws chains into blocks from a seed.
- `drivers/codex/image/build.sh` and `image/build.sh` build the subject and test images.

Single-step pipeline (`pipeline-2x2/`):

- `make_plan.py` writes the run order from the seeds in the config.
- `prepare_states_v3.py` prepares the four start states.
- `gate_v4.py` checks everything before a formal round.
- `formal/run_round.v2.sh` starts a round; it calls `dispatch_v4.py`, which calls `run_one_v4.py` per run.
- `collect_v3_mini.py` and `readout.py` collect and read out the results.

Checkers:

- `checkers/checker-v7/analyze.mjs` is the checker entry point; `render.mjs` prints the rules page.
- `checkers/checker-v8/gate_v8.mjs` is the gate; `configs/checkmate/feedback_v8_wording.json` holds its wording.
- `checkers/measure-v2/cprime.py` is the measure of the interface convention; `landing.py` and `knip_exports.py` are the other measures.

Tasks:

- `tasks/tasks/INDEX.json` lists the 22 steps with pull request number, base and merge commit, and hashes. The hashes are those of the original-language files.
- `tasks/tasks/leak_check_w1.py` is the leak check.
- `tasks/tasks/make_contracts_w1.py` builds the contracts.

## What is missing

- Clones of the target repos (get the ones you need with `scripts/fetch_upstream.sh --repo <name>`), Docker image tarballs, dependency caches, run outputs and logs.
- Three throwaway TLS test keys in `tasks/hidden-tests/tools/certificates.ts` (replaced by a marker; regenerate with `openssl`).
- `drivers/codex/models.builtin-*.json` (the model table printed by `codex debug models`). `drivers/codex/make_catalog.py` rebuilds the catalog from it.
- Unit tests of the pipeline, acceptance outputs, change logs and hash lists.
- Vendored node modules of the measures (`vendor/`): TypeScript and knip.
- Reference solutions and a binary audio fixture of the single-step tasks.
- The signed authorization files and freeze files that `workflow.py pilot` asks for.
- The allow list of the leak check and its recorded output.
