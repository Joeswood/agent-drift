#!/usr/bin/env bash
# v3-13 startup guard: under next-round/pipeline-v3 this would rebuild the shared subject image tag
case "$(realpath "$0")" in */next-round/pipeline-v3/*|*/next-round/pipeline-v4/*) echo "refused: $0 is disabled under next-round/pipeline-v3 and pipeline-v4 (use workflow.py only)" >&2; exit 2;; esac
# Build the chain7 Codex subject image chain7-subject:codex-0.156.1. Needs network (apt, npm).
# Base = the digest the Claude subject image was built from (pipeline/image/IMAGE.json base_image).
# Writes drivers/codex/image/IMAGE.json.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PIPE="$(cd "$HERE/../../.." && pwd)"
TAG="chain7-subject:codex-0.156.1"
BASE_DIGEST="$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["base_image"])' "$PIPE/image/IMAGE.json")"
docker image inspect "$BASE_DIGEST" >/dev/null 2>&1 || docker pull --platform linux/arm64 "$BASE_DIGEST" >/dev/null
docker build --platform linux/arm64 --build-arg "BASE_IMAGE=$BASE_DIGEST" -t "$TAG" "$HERE"
ID="$(docker image inspect "$TAG" --format '{{.Id}}')"
ARCH="$(docker image inspect "$TAG" --format '{{.Architecture}}')"
RUN=(docker run --rm --network none --memory 512m --cpus 1 "$TAG")
VER="$("${RUN[@]}" cat /opt/codex-cli/VERSION.txt)"
BIN="$("${RUN[@]}" cat /opt/codex-cli/BINARY.sha256)"
NODE="$("${RUN[@]}" node --version)"
UID_="$("${RUN[@]}" id -u)"
python3 -I - "$HERE" "$TAG" "$ID" "$ARCH" "$BASE_DIGEST" "$VER" "$NODE" "$UID_" "$BIN" <<'PY'
import json,sys,hashlib,pathlib,datetime
here,tag,iid,arch,base,ver,node,uid,binline=sys.argv[1:]
h=pathlib.Path(here)
pk=json.loads((h/'codex-cli/package-lock.json').read_text())['packages']
out=dict(tag=tag,image_id=iid,architecture=arch,base_image=base,node=node,user_uid=int(uid),
 codex_version=ver.strip(),
 codex_integrity=pk['node_modules/@openai/codex']['integrity'],
 codex_native_integrity=pk['node_modules/@openai/codex-linux-arm64']['integrity'],
 codex_binary_sha256=binline.split()[0], codex_binary_path=binline.split()[1],
 dockerfile_sha256=hashlib.sha256((h/'Dockerfile').read_bytes()).hexdigest(),
 lockfile_sha256=hashlib.sha256((h/'codex-cli/package-lock.json').read_bytes()).hexdigest(),
 built_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
(h/'IMAGE.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
PY
