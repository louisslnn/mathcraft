#!/bin/bash
# Run MANUALLY on the Mac. One ordinary SSH connection; no shared control socket.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$repo"
COPYFILE_DISABLE=1 tar -cf - \
  --exclude='__pycache__' --exclude='cache' --exclude='results' \
  --exclude='reports' --exclude='models' --exclude='wheelhouse' \
  --exclude='*.pyc' --exclude='*.lock' \
  benchmarks/__init__.py benchmarks/mathcraft backend/api/services/sympy_validator.py | \
  ssh narval 'set -e; destination="$HOME/scratch/mathcraft/benchmark-v1/repo"; mkdir -p "$destination"; tar -xf - -C "$destination"; printf "Uploaded benchmark to %s\n" "$destination"'
