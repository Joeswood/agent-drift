#!/bin/bash
for v in refsol-iface refsol-concrete; do
  rm -rf /tmp/w && cp -r /work/go-zero /tmp/w && cp -r /task/$v/core/limit/. /tmp/w/core/limit/ && cp /task/hidden-tests/concurrencylimit_hidden_test.go /tmp/w/core/limit/ && cd /tmp/w
  go test -count=200 -run 'TestHidden' -v ./core/limit/ > /out/quick-$v.log 2>&1
  echo "$v all hidden x200: pass=$(grep -c '^--- PASS' /out/quick-$v.log) fail=$(grep -c '^--- FAIL' /out/quick-$v.log) breaker-retries-seen=$(grep -c 'circuit breaker' /out/quick-$v.log)"
done
