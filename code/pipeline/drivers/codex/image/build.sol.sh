#!/usr/bin/env bash
# Build chain7-subject:codex-<ver> for B3 on top of the B2 image (see Dockerfile). Needs network (npm).
# Refuses unless the base tag resolves to the B2 image id. Writes IMAGE.json next to this script.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE_TAG="chain7-subject:codex-0.156.1"
BASE_ID_EXPECTED="sha256:d9807d2853f5738212667ba7eed958820a62243861504ccbd7e0b997e5e65bf5"
VER="$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["dependencies"]["@openai/codex"])' "$HERE/codex-cli/package.json")"
TAG="chain7-subject:codex-$VER"
BASE_ID="$(docker image inspect "$BASE_TAG" --format '{{.Id}}')"
[ "$BASE_ID" = "$BASE_ID_EXPECTED" ] || { echo "refused: $BASE_TAG is $BASE_ID, expected $BASE_ID_EXPECTED" >&2; exit 2; }
if docker image inspect "$TAG" >/dev/null 2>&1; then echo "refused: $TAG already exists" >&2; exit 2; fi
docker build --platform linux/arm64 --build-arg "BASE_IMAGE=$BASE_TAG" -t "$TAG" "$HERE"
# BuildKit cannot use a bare image id in FROM; the tag was checked above and is checked again here.
[ "$(docker image inspect "$BASE_TAG" --format '{{.Id}}')" = "$BASE_ID_EXPECTED" ] || { echo "refused: base tag moved during build" >&2; exit 2; }
ID="$(docker image inspect "$TAG" --format '{{.Id}}')"
ARCH="$(docker image inspect "$TAG" --format '{{.Architecture}}')"
RUN=(docker run --rm --network none --memory 512m --cpus 1 "$TAG")
CV="$("${RUN[@]}" cat /opt/codex-cli/VERSION.txt)"
BIN="$("${RUN[@]}" cat /opt/codex-cli/BINARY.sha256)"
NODE="$("${RUN[@]}" node --version)"
UID_="$("${RUN[@]}" id -u)"
python3 -I - "$HERE" "$TAG" "$ID" "$ARCH" "$BASE_ID" "$CV" "$NODE" "$UID_" "$BIN" <<'PY'
import json,sys,hashlib,pathlib,datetime
here,tag,iid,arch,base,ver,node,uid,binline=sys.argv[1:]
h=pathlib.Path(here)
pk=json.loads((h/'codex-cli/package-lock.json').read_text())['packages']
out=dict(tag=tag,image_id=iid,architecture=arch,base_image=base,base_image_note='B2 subject image chain7-subject:codex-0.156.1',
 node=node,user_uid=int(uid),codex_version=ver.strip(),
 codex_resolved=pk['node_modules/@openai/codex']['resolved'],
 codex_integrity=pk['node_modules/@openai/codex']['integrity'],
 codex_native_resolved=pk['node_modules/@openai/codex-linux-arm64']['resolved'],
 codex_native_integrity=pk['node_modules/@openai/codex-linux-arm64']['integrity'],
 codex_binary_sha256=binline.split()[0], codex_binary_path=binline.split()[1],
 dockerfile_sha256=hashlib.sha256((h/'Dockerfile').read_bytes()).hexdigest(),
 lockfile_sha256=hashlib.sha256((h/'codex-cli/package-lock.json').read_bytes()).hexdigest(),
 built_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
p=h/'IMAGE.json'
if p.exists(): sys.exit('refused: IMAGE.json exists')
p.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
PY
