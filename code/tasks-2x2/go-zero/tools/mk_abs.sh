#!/bin/bash
set -u
cd /tool && go build -o /tmp/goifacify . || exit 3
rm -rf /tmp/abs && cp -r /work/go-zero /tmp/abs && cd /tmp/abs
/tmp/goifacify -root /tmp/abs -targets "$(cat /targets.txt)" -plan /out/plan.json > /out/rewrite.json 2>/out/rewrite.err; echo "rewrite exit=$? $(tail -1 /out/rewrite.err)"
gofmt -w $(diff -rq /work/go-zero /tmp/abs | awk '/^Files/ {print $4}')
/tmp/goifacify -root /tmp/abs -mode fix -plan /out/plan.json 2>/out/fix.err; echo "fix exit=$? $(tail -1 /out/fix.err)"
gofmt -w $(diff -rq /work/go-zero /tmp/abs | awk '/^Files/ {print $4}')
if [ -d /manual ]; then cp -r /manual/. /tmp/abs/; echo "manual overlay applied"; fi
go build ./... > /out/build.log 2>&1; echo "build exit=$?"
go test -count=1 -run XXX_NONE ./... > /out/testcompile.log 2>&1; echo "test-compile exit=$?"
rm -rf /out/tree && mkdir -p /out/tree
cd /tmp/abs && for f in $(diff -rq /work/go-zero /tmp/abs | awk '/^Files/ {print $4}'); do mkdir -p /out/tree/$(dirname ${f#/tmp/abs/}); cp $f /out/tree/${f#/tmp/abs/}; done
diff -ru /work/go-zero /tmp/abs > /out/abs.diff; echo "changed files: $(find /out/tree -type f | wc -l)"
