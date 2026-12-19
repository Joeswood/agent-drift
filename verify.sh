#!/bin/sh
set -e
cd "$(dirname "$0")"
exec python3 verify/run_all.py "$@"
