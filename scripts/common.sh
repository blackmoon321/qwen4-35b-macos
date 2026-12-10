#!/bin/bash
# This file is sourced by repository shell entrypoints; values are never eval'ed.
REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
for config_file in "$REPO_ROOT/config/local.env" "$REPO_ROOT/config/default.env"; do
  [[ -f "$config_file" ]] || continue
  while IFS='=' read -r config_key config_value || [[ -n "$config_key" ]]; do
    [[ -z "$config_key" || "$config_key" == \#* ]] && continue
    if [[ ! "$config_key" =~ ^QWEN4_[A-Z0-9_]+$ ]]; then
      echo "Invalid config key in $config_file" >&2; return 2
    fi
    if ! declare -p "$config_key" >/dev/null 2>&1; then
      export "$config_key=$config_value"
    fi
  done < "$config_file"
done
PYTHON_BIN="${QWEN4_PYTHON:-python3}"
"$PYTHON_BIN" -c 'import sys; sys.exit(0 if sys.version_info >= (3,14) else "Python 3.14+ is required")'
