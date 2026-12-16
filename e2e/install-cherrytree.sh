#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${OSTYPE}" != msys* && "${OSTYPE}" != cygwin* ]]; then
  echo "Run this installer on Windows using Git Bash or MSYS2." >&2
  exit 2
fi

exec "${CHERRYTREE_PYTHON:-python}" "${script_dir}/windows_lifecycle.py" "$@"
