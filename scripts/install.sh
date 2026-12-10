#!/bin/bash
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/common.sh"
exec "$PYTHON_BIN" "$REPO_ROOT/scripts/install.py" "$@"
