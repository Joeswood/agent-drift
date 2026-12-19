#!/bin/bash
set -u
cd /tool && go build -o /tmp/goabs . || exit 3
cd /work/go-zero
/tmp/goabs -root /work/go-zero -out /tmp/before.json 2>/dev/null
for v in refsol-concrete refsol-iface; do
  rm -rf /tmp/ws && cp -r /work/go-zero /tmp/ws && cp -r /task/$v/core/limit/. /tmp/ws/core/limit/
  cd /tmp/ws
  go build ./... && go vet ./core/limit/ || { echo "$v BUILD FAIL"; continue; }
  /tmp/goabs -root /tmp/ws -out /out/after-$v.json 2>/dev/null
  cp /tmp/before.json /out/before.json
  cp /task/hidden-tests/concurrencylimit_hidden_test.go core/limit/
  go test -count=1 -run 'TestHidden' -v ./core/limit/ > /out/hidden-$v.log 2>&1; echo "$v hidden exit=$?"
  go test -count=1 ./core/limit/ > /out/limitpkg-$v.log 2>&1; echo "$v whole limit pkg exit=$?"
  cd /work/go-zero
done
