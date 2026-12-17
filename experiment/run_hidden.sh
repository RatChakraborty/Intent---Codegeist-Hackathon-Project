#!/bin/sh
# Run the hidden acceptance tests against a copy of the service.
# Usage: ./run_hidden.sh SERVICE_DIR [tb101 ...]
# SERVICE_DIR is the folder that contains the taskboard/ package.
set -e
here=$(cd "$(dirname "$0")" && pwd)
service=$(cd "${1:?usage: run_hidden.sh SERVICE_DIR [tb101 ...]}" && pwd)
shift
cd "$here/hidden_tests"
if [ $# -eq 0 ]; then
  PYTHONPATH="$service" PYTHONDONTWRITEBYTECODE=1 exec python3 -m unittest -v test_tb1*.py
fi
mods=""
for t in "$@"; do mods="$mods test_$t"; done
PYTHONPATH="$service" PYTHONDONTWRITEBYTECODE=1 exec python3 -m unittest -v $mods
