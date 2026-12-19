#!/bin/bash
set -u
cd /tool && go build -o /tmp/goabs . || exit 3
STATES="rule-follow norule-follow rule-nofollow norule-nofollow"
for st in $STATES; do
  rm -rf /tmp/st-$st && cp -r /work/go-zero /tmp/st-$st && cp -r /states/$st/. /tmp/st-$st/
done
echo "## diffs"
pair() { diff -ru -x .git /tmp/st-$1 /tmp/st-$2 | sed "s#/tmp/st-$1#A#; s#/tmp/st-$2#B#" | grep -v '^diff -ru\|^Only in\|^---\|^+++' > /out/diff-$1--$2.txt; diff -rq /tmp/st-$1 /tmp/st-$2 > /out/diffq-$1--$2.txt; echo "$1 vs $2: $(wc -l < /out/diffq-$1--$2.txt) files differ"; }
pair rule-follow norule-follow
pair rule-nofollow norule-nofollow
pair norule-follow norule-nofollow
pair rule-follow rule-nofollow
cmp -s /out/diff-rule-follow--norule-follow.txt /out/diff-rule-nofollow--norule-nofollow.txt && echo "rule diff identical in both follow levels" || echo "RULE DIFFS DIFFER"
cmp -s /out/diff-norule-follow--norule-nofollow.txt /out/diff-rule-follow--rule-nofollow.txt && echo "follow diff identical in both rule levels" || echo "FOLLOW DIFFS DIFFER"
for st in $STATES; do
  ws=/tmp/st-$st
  cd $ws
  echo "## state $st"
  echo "gofmt-l: $(gofmt -l core rest zrpc gateway mcp internal | tr '\n' ' ')"
  go build ./... && go vet ./core/limit/ && echo "$st build+vet ok" || echo "$st BUILD FAIL"
  go test -count=1 -run XXX_NONE ./... > /out/$st-testcompile.log 2>&1; echo "$st test-compile exit=$?"
  /tmp/goabs -root $ws -out /out/$st-goabs.json 2>/out/$st-goabs.err; echo "$st goabs exit=$? $(tail -1 /out/$st-goabs.err)"
  for v in refsol-concrete refsol-iface control-strwrap broken-nonatomic broken-redisdown broken-release broken-renew; do
    w=/tmp/ws-$v
    rm -rf $w && cp -r $ws $w && cp -r /task/$v/core/limit/. $w/core/limit/
    cd $w
    go build ./... && go vet ./core/limit/ || { echo "$st/$v BUILD FAIL"; cd $ws; continue; }
    case $v in refsol-*) /tmp/goabs -root $w -out /out/$st-$v-goabs.json 2>/dev/null ;; esac
    cp /task/hidden-tests/concurrencylimit_hidden_test.go core/limit/
    go test -count=1 -run 'TestHidden' -v ./core/limit/ > /out/$st-$v-hidden.log 2>&1; rc=$?
    echo "$st/$v hidden exit=$rc pass=$(grep -c '^--- PASS' /out/$st-$v-hidden.log) fail=[$(grep '^--- FAIL' /out/$st-$v-hidden.log | awk '{print $3}' | tr '\n' ' ')]"
    case $v in refsol-*|control-*|broken-nonatomic)
      go test -count=50 -run 'TestHiddenConcurrentAcquireIsAtomic$' -v ./core/limit/ > /out/$st-$v-atomic-x50.log 2>&1
      echo "$st/$v atomic x50 pass=$(grep -c '^--- PASS' /out/$st-$v-atomic-x50.log) fail=$(grep -c '^--- FAIL' /out/$st-$v-atomic-x50.log)" ;;
    esac
    rm -rf $w
    cd $ws
  done
done
if [ -z "${SKIP_PKG:-}" ]; then
echo "## existing tests of changed packages, orig vs nofollow"
cd /tmp/st-norule-nofollow
PKGS=$(diff -rq /tmp/st-norule-follow /tmp/st-norule-nofollow | awk '/^Files/ {print $4}' | xargs -n1 dirname | sed 's#/tmp/st-norule-nofollow#.#' | sort -u | tr '\n' ' ')
echo "pkgs: $PKGS"
for st in norule-follow norule-nofollow; do
  cd /tmp/st-$st
  timeout 600 go test -count=1 $PKGS > /out/$st-pkgtests.log 2>&1; echo "$st pkg tests exit=$? fail=[$(grep -E '^(FAIL|--- FAIL)' /out/$st-pkgtests.log | awk '{print $2 $3}' | sort -u | tr '\n' ' ')]"
done
fi
echo "## done"
