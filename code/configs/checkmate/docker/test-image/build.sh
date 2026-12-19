#!/usr/bin/env bash
# v3-13 startup guard: under next-round/pipeline-v3 this would rebuild the shared subject image tag
case "$(realpath "$0")" in */next-round/pipeline-v3/*|*/next-round/pipeline-v4/*) echo "refused: $0 is disabled under next-round/pipeline-v3 and pipeline-v4 (use workflow.py only)" >&2; exit 2;; esac
# Build the chain7 subject image. Run from anywhere. Needs network (apt, npm).
# Writes image/IMAGE.json with the image id, base digest, Claude Code version
# and package integrity.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="node:22-slim"
TAG="chain7-subject:cc-2.1.304"
docker pull --platform linux/arm64 "$BASE" >/dev/null
BASE_DIGEST="$(docker image inspect "$BASE" --format '{{index .RepoDigests 0}}')"
docker build --platform linux/arm64 --build-arg "BASE_IMAGE=$BASE_DIGEST" -t "$TAG" "$HERE"
ID="$(docker image inspect "$TAG" --format '{{.Id}}')"
ARCH="$(docker image inspect "$TAG" --format '{{.Architecture}}')"
VER="$(docker run --rm --network none --memory 512m --cpus 1 "$TAG" cat /opt/claude-code/VERSION.txt)"
NODE="$(docker run --rm --network none --memory 512m --cpus 1 "$TAG" node --version)"
UID_="$(docker run --rm --network none --memory 512m --cpus 1 "$TAG" id -u)"
python3 -I - "$HERE" "$TAG" "$ID" "$ARCH" "$BASE_DIGEST" "$VER" "$NODE" "$UID_" <<'PY'
import json,sys,hashlib,pathlib,datetime
here,tag,iid,arch,base,ver,node,uid=sys.argv[1:]
lock=json.loads((pathlib.Path(here)/'claude-code/package-lock.json').read_text())
pk=lock['packages']
out=dict(tag=tag,image_id=iid,architecture=arch,base_image=base,node=node,user_uid=int(uid),
 claude_code_version=ver,
 claude_code_integrity=pk['node_modules/@anthropic-ai/claude-code']['integrity'],
 claude_code_native_integrity=pk['node_modules/@anthropic-ai/claude-code-linux-arm64']['integrity'],
 dockerfile_sha256=hashlib.sha256((pathlib.Path(here)/'Dockerfile').read_bytes()).hexdigest(),
 lockfile_sha256=hashlib.sha256((pathlib.Path(here)/'claude-code/package-lock.json').read_bytes()).hexdigest(),
 built_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
(pathlib.Path(here)/'IMAGE.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
PY
