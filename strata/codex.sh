#!/bin/bash
# Codex CLI on the local Strata model. Run it from the directory you want to work in.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$PWD"
source "$ROOT/scripts/common.sh"
cd "$WORK"
exec "$PYTHON_BIN" "$ROOT/strata/codex/launch.py" "$@"
