# Requirements

## To verify

| Tool | Version we used | Needed for |
|---|---|---|
| Python | 3.14.6 and 3.9.6, both tested | `./verify.sh` (3.9 or newer) |
| git | 2.x | only `scripts/fetch_upstream.sh` |
| Node.js | 24.4.0 | only to run the scanner in `code/checkers/anchor-ast/` yourself (20.11 or newer); not used by `./verify.sh` |
| TypeScript parser | 5.9.2 | shipped as one file in `code/checkers/anchor-ast/vendor/typescript/` (Apache-2.0) |

## The original experiments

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

## Upstream repositories (optional)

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
