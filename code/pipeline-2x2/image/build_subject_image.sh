#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CFG="$1"
read -r REPO_IMAGE TAG REPO < <(/opt/homebrew/bin/python3 -I -B -c '
import json, sys
c = json.load(open(sys.argv[1]))
b = c["subject"]["build"]
print(b["repoImage"], c["subject"]["image"], c["repo"])' "$CFG")
case "$TAG$REPO_IMAGE" in *pending*) echo "refused: subject.image or subject.build.repoImage is pending" >&2; exit 2;; esac
docker image inspect "$TAG" >/dev/null 2>&1 && { echo "refused: $TAG exists" >&2; exit 2; }
CODEX_ID=$(docker image inspect chain7-subject:codex-0.161.0 --format '{{.Id}}')
WANT=$(/opt/homebrew/bin/python3 -I -B -c 'import json,sys;print(json.load(open(sys.argv[1]))["image_id"])' "$HERE/../drivers/codex/image/IMAGE.r3f.json")
[ "$CODEX_ID" = "$WANT" ] || { echo "refused: chain7-subject:codex-0.161.0 is $CODEX_ID, want $WANT" >&2; exit 2; }
CTX=$(mktemp -d)
cp "$HERE/subject.Dockerfile" "$CTX/Dockerfile"
docker build --platform linux/arm64 --build-arg "REPO_IMAGE=$REPO_IMAGE" -t "$TAG" "$CTX"
rm -rf -- "$CTX"
ID=$(docker image inspect "$TAG" --format '{{.Id}}')
REPO_ID=$(docker image inspect "$REPO_IMAGE" --format '{{.Id}}')
CV=$(docker run --rm --network none "$TAG" codex --version)
UIDV=$(docker run --rm --network none "$TAG" id -u)
PY=$(docker run --rm --network none "$TAG" python3 --version)
OUT="$HERE/IMAGE.$REPO.json"
[ -e "$OUT" ] && { echo "refused: $OUT exists" >&2; exit 2; }
printf '{"tag": "%s", "image_id": "%s", "repo_image": "%s", "repo_image_id": "%s", "codex_image_id": "%s", "codex_version": "%s", "uid": "%s", "python": "%s", "built_at": "%s"}\n' \
  "$TAG" "$ID" "$REPO_IMAGE" "$REPO_ID" "$CODEX_ID" "$CV" "$UIDV" "$PY" "$(date -u +%FT%TZ)" > "$OUT"
cat "$OUT"
