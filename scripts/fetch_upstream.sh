#!/bin/sh
set -e

ROOT=$(cd "$(dirname "$0")/.." && pwd)
REPOS="checkmate element-web navidrome go-zero"

usage() {
  cat <<'EOF'
Usage: scripts/fetch_upstream.sh [options]

Downloads upstream repositories at their pinned commits. Nothing is needed
for ./verify.sh, which runs offline on the recorded data.

Options:
  --list         print each repository, its pinned commit, the studies that
                 need it, and the rough download size; downloads nothing
  --repo NAME    repository to download: checkmate, element-web, navidrome,
                 go-zero (repeatable, or comma separated)
  --study X      download what study X needs: A B C D E F (repeatable, or
                 comma separated)
                   A, B, D, F: checkmate
                   C:          checkmate, element-web, navidrome, go-zero
                   E:          element-web
  --all          every repository
  --dest DIR     target folder (default: upstream/ in this repository)
  -h, --help     this text

With no arguments this text is printed and nothing is downloaded.

Examples:
  scripts/fetch_upstream.sh --repo checkmate
  scripts/fetch_upstream.sh --study C
  scripts/fetch_upstream.sh --all --dest /tmp/upstream
EOF
}

url_of() {
  case $1 in
    checkmate) echo https://github.com/bluewave-labs/Checkmate.git ;;
    element-web) echo https://github.com/element-hq/element-web.git ;;
    navidrome) echo https://github.com/navidrome/navidrome.git ;;
    go-zero) echo https://github.com/zeromicro/go-zero.git ;;
  esac
}

commit_of() {
  case $1 in
    checkmate) echo ef7ac8bef8fc659620f240f18eacbd086e0af5e7 ;;
    element-web) echo e464ecc4f7aa628bd7c88061be11eadbfe18b884 ;;
    navidrome) echo f78929da2ea6bcddf4ed3fa0a1b60391c76f28a0 ;;
    go-zero) echo 1450dba7ae24174a83f0175a77a1106a88911660 ;;
  esac
}

studies_of() {
  case $1 in
    checkmate) echo "A B C D F" ;;
    element-web) echo "C E" ;;
    navidrome) echo "C" ;;
    go-zero) echo "C" ;;
  esac
}

size_of() {
  case $1 in
    checkmate) echo "about 11 MB" ;;
    element-web) echo "about 135 MB" ;;
    navidrome) echo "about 35 MB" ;;
    go-zero) echo "about 35 MB" ;;
  esac
}

repos_of_study() {
  case $1 in
    A|B|D|F|a|b|d|f) echo "checkmate" ;;
    C|c) echo "$REPOS" ;;
    E|e) echo "element-web" ;;
    *) echo "unknown study: $1 (use A, B, C, D, E or F)" >&2; exit 2 ;;
  esac
}

list() {
  printf '%-12s %-41s %-10s %s\n' REPOSITORY "PINNED COMMIT" STUDIES SIZE
  for name in $REPOS; do
    printf '%-12s %-41s %-10s %s\n' "$name" "$(commit_of "$name")" "$(studies_of "$name")" "$(size_of "$name")"
  done
}

add() {
  case " $REPOS " in
    *" $1 "*) ;;
    *) echo "unknown repository: $1 (use checkmate, element-web, navidrome, go-zero)" >&2; exit 2 ;;
  esac
  case " $want " in
    *" $1 "*) ;;
    *) want="$want $1" ;;
  esac
}

fetch() {
  name=$1 url=$(url_of "$1") commit=$(commit_of "$1")
  dir=$dest/$name
  if [ -d "$dir/.git" ] && [ "$(git -C "$dir" rev-parse HEAD 2>/dev/null)" = "$commit" ]; then
    echo "$name: already at $commit in $dir"
    return
  fi
  mkdir -p "$dir"
  git -C "$dir" init -q
  git -C "$dir" fetch -q --depth 1 "$url" "$commit"
  git -C "$dir" checkout -q --detach FETCH_HEAD
  echo "$name: $(git -C "$dir" rev-parse HEAD) in $dir"
}

want=""
dest=$ROOT/upstream
do_list=0

if [ $# -eq 0 ]; then
  usage
  exit 0
fi

while [ $# -gt 0 ]; do
  case $1 in
    -h|--help) usage; exit 0 ;;
    --list) do_list=1 ;;
    --all) for name in $REPOS; do add "$name"; done ;;
    --repo|--study|--dest)
      if [ $# -lt 2 ]; then echo "$1 needs a value" >&2; exit 2; fi
      opt=$1; shift
      case $opt in
        --dest) dest=$1 ;;
        --repo) for name in $(echo "$1" | tr ',' ' '); do add "$name"; done ;;
        --study)
          for study in $(echo "$1" | tr ',' ' '); do
            names=$(repos_of_study "$study")
            for name in $names; do add "$name"; done
          done ;;
      esac ;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

if [ $do_list -eq 1 ]; then
  list
fi

if [ -z "$want" ]; then
  if [ $do_list -eq 0 ]; then
    echo "nothing selected: use --repo, --study or --all" >&2
    exit 2
  fi
  exit 0
fi

for name in $want; do
  fetch "$name"
done
