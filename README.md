# Agent drift

Where coding agents drift, what steers them, and what stops them. Reproducibility artifact for a COMPSCI 621 (Fall 2026) course project.

[Report (PDF)](docs/report.pdf) · [Project page](https://joeswood.github.io/agent-drift/) · [Results map](RESULTS.md)

## What we did

Two coding agents (GPT-6 Luna and GPT-6.1 Sol, run through the Codex CLI) changed four open-source projects step by step inside a Docker sandbox. A deterministic syntax-tree checker scored the first draft of every step against the project's own design rules, whether or not its tests passed. Six studies asked where the agent drifts, what steers it, and what stops it.

## Results

- Module boundaries mostly held (Luna 30 breaks, Sol 5, in 352 steps each), but both models failed an untested interface rule on most new classes (Luna 54/56, Sol 50/79; human developers 0/6).
- The written rule and the existing code both steered GPT-6 Luna: with neither, no new class complied; with both, 85–100% did (Checkmate, element-web, navidrome).
- Keeping three good examples raised compliance from 15% to 40%, but no run had every new class compliant (0/20).
- On Checkmate, a checker sharply cut later uses that bypass the interface: with a gate, Luna 59/61 → 6/62 and Sol 24/36 → 0/35; with a notice (a separate study), Luna 43/55 → 0/64.

## Reproduce

```sh
git clone https://github.com/Joeswood/agent-drift.git
cd agent-drift
./verify.sh
```

Needs only Python 3.9 or newer (standard library, offline, about 2 seconds). Other tools are listed in [REQUIREMENTS.md](REQUIREMENTS.md).

## Output

`./verify.sh` recomputes the main results from the per-run data in `data/` and prints one table per study with the reported value, the recomputed value, and PASS or FAIL. It ends with:

```
ALL FIGURES: 101 PASS, 0 FAIL, 101 checks
```

Full output: [`output.txt`](output.txt). Where each number comes from: [`RESULTS.md`](RESULTS.md).

## What is inside

| Path | Contents |
|---|---|
| `verify.sh`, `verify/` | The check script, one module per study |
| `data/` | Per-run data behind the main results |
| `code/` | Pipelines, checkers, task prompts, configurations, analysis scripts |
| `scripts/fetch_upstream.sh` | Optional download of the four upstream projects at pinned commits (`--list` shows them) |
| `docs/` | Project page and report PDF |

## Full rerun

A full rerun needs a paid model API and thousands of agent steps, so it is not practical; `./verify.sh` is the closest practical check. Prompts, seeds, budgets, the language of the original prompts, and an outline of the pipeline are in [`RERUN.md`](RERUN.md).
