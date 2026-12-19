#!/bin/bash
cd /tool && go build -o /tmp/goifacify . || exit 3
rm -rf /tmp/abs && cp -r /work/go-zero /tmp/abs && cp -r /tree/. /tmp/abs/ && /tmp/goifacify -root /tmp/abs -mode errors 2>/dev/null | sed 's#/tmp/abs/##' | sort -u
