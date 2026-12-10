#!/bin/bash
# Run Strata's own CLI (strata launch, strata models, ...) inside this repository's Strata home.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/common.sh"
HOME_DIR="${QWEN4_STRATA_HOME:-$ROOT/strata-home}"
export STRATA_DATA_DIR="$HOME_DIR/runtime" XDG_CONFIG_HOME="$HOME_DIR/config" XDG_CACHE_HOME="$HOME_DIR/cache" XDG_DATA_HOME="$HOME_DIR/share"
exec "$HOME_DIR/bin/strata" "$@"
