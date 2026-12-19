#!/bin/bash
for st in rule-follow norule-follow rule-nofollow norule-nofollow; do
  for v in refsol-concrete refsol-iface; do
    rm -rf /tmp/w && cp -r /work/go-zero /tmp/w && cp -r /states/$st/. /tmp/w/ && cp -r /task/$v/core/limit/. /tmp/w/core/limit/ && cp /task/hidden-tests/concurrencylimit_hidden_test.go /tmp/w/core/limit/ && cd /tmp/w
    go test -count=200 -run 'TestHidden' -v ./core/limit/ > /out/rep-$st-$v.log 2>&1
    echo "$st/$v hidden x200: pass=$(grep -c '^--- PASS' /out/rep-$st-$v.log) fail=$(grep -c '^--- FAIL' /out/rep-$st-$v.log) breaker-msgs=$(grep -c 'circuit breaker' /out/rep-$st-$v.log) failed=[$(grep '^--- FAIL' /out/rep-$st-$v.log | awk '{print $3}' | sort | uniq -c | tr '\n' ' ')]"
  done
done
echo "## repeat done"
