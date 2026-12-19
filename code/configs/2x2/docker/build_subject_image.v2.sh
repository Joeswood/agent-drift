#!/bin/bash
# v2 = v1 plus the warm step: subject.build.warm {gitDir, ref, env, commands} runs as uid 1000 at image build time on a
# git archive of that ref (the same for all four cells), so /opt/gocache-seed holds a warm Go build cache.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CFG="$1"
CTX=$(mktemp -d)
trap 'rm -rf -- "$CTX"' EXIT
mkdir -p "$CTX/warm"
read -r REPO_IMAGE TAG REPO < <(/opt/homebrew/bin/python3 -I -B "$HERE/../lib/subject_build_ctx.py" "$CFG" "$CTX/warm")
case "$TAG$REPO_IMAGE" in *pending*) echo "refused: subject.image or subject.build.repoImage is pending" >&2; exit 2;; esac
docker image inspect "$TAG" >/dev/null 2>&1 && { echo "refused: $TAG exists" >&2; exit 2; }
CODEX_ID=$(docker image inspect chain7-subject:codex-0.161.0 --format '{{.Id}}')
WANT=$(/opt/homebrew/bin/python3 -I -B -c 'import json,sys;print(json.load(open(sys.argv[1]))["image_id"])' "$HERE/../drivers/codex/image/IMAGE.r3f.json")
[ "$CODEX_ID" = "$WANT" ] || { echo "refused: chain7-subject:codex-0.161.0 is $CODEX_ID, want $WANT" >&2; exit 2; }
cp "$HERE/subject.v2.Dockerfile" "$CTX/Dockerfile"
docker build --platform linux/arm64 --build-arg "REPO_IMAGE=$REPO_IMAGE" -t "$TAG" "$CTX"
ID=$(docker image inspect "$TAG" --format '{{.Id}}')
REPO_ID=$(docker image inspect "$REPO_IMAGE" --format '{{.Id}}')
CV=$(docker run --rm --network none "$TAG" codex --version)
UIDV=$(docker run --rm --network none "$TAG" id -u)
PY=$(docker run --rm --network none "$TAG" python3 --version)
SEED=$(docker run --rm --network none "$TAG" du -sm /opt/gocache-seed | cut -f1)
OUT="$HERE/IMAGE.$REPO.json"
[ -e "$OUT" ] && { echo "refused: $OUT exists" >&2; exit 2; }
printf '{"tag": "%s", "image_id": "%s", "repo_image": "%s", "repo_image_id": "%s", "codex_image_id": "%s", "codex_version": "%s", "uid": "%s", "python": "%s", "gocache_seed_mb": "%s", "warm_sha256": "%s", "built_at": "%s"}\n' \
  "$TAG" "$ID" "$REPO_IMAGE" "$REPO_ID" "$CODEX_ID" "$CV" "$UIDV" "$PY" "$SEED" "$(shasum -a 256 "$CTX/warm/warm.sh" | cut -c1-64)" "$(date -u +%FT%TZ)" > "$OUT"
cat "$OUT"
