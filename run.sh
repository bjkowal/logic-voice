#!/usr/bin/env bash
# Start Logic Voice from the repo root, using the virtualenv from setup.sh.
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  echo "Run ./setup.sh first." >&2
  exit 1
fi
exec .venv/bin/python -m logic_voice "$@"
