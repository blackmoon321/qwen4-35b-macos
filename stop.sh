#!/bin/bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$ROOT/scripts/common.sh"
exec "$PYTHON_BIN" "$ROOT/compat/run_stack.py" --stop
