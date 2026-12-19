#!/bin/bash
set -u
cd /tool && go build -o /tmp/goabs . || exit 3
mkstate() {
  rm -rf "$2" && cp -r /work/go-zero "$2"
  if [ "$1" != orig ]; then cp -r /states/$1/. "$2"/; fi
}
for st in orig abs-proto-limit; do
  ws=/tmp/st-$st
  mkstate $st $ws
  cd $ws
  echo "## state $st"
  echo "gofmt-l: $(gofmt -l core/limit | tr '\n' ' ')"
  go build ./... && go vet ./core/limit/ && echo "$st build+vet ok" || echo "$st BUILD FAIL"
  go test -count=1 ./core/limit/ > /out/$st-limitpkg.log 2>&1; echo "$st existing limit tests exit=$?"
  /tmp/goabs -root $ws -out /out/$st-goabs.json 2>/out/$st-goabs.err; echo "$st goabs exit=$? $(tail -1 /out/$st-goabs.err)"
  for v in refsol-concrete refsol-iface; do
    w=/tmp/ws-$st-$v
    rm -rf $w && cp -r $ws $w && cp -r /task/$v/core/limit/. $w/core/limit/
    cd $w
    go build ./... && go vet ./core/limit/ || { echo "$st/$v BUILD FAIL"; continue; }
    /tmp/goabs -root $w -out /out/$st-$v-goabs.json 2>/dev/null
    cp /task/hidden-tests/concurrencylimit_hidden_test.go core/limit/
    go test -count=1 -run 'TestHidden' -v ./core/limit/ > /out/$st-$v-hidden.log 2>&1; echo "$st/$v hidden exit=$?"
    go test -count=50 -run 'TestHiddenConcurrentAcquireIsAtomic|TestHiddenReleaseFreesOneSlotOnce' ./core/limit/ > /out/$st-$v-hidden-x50.log 2>&1; echo "$st/$v hidden atomic x50 exit=$?"
    go test -count=1 ./core/limit/ > /out/$st-$v-limitpkg.log 2>&1; echo "$st/$v whole limit pkg exit=$?"
  done
done
