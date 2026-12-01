#!/bin/bash -l
# Run manually on the login node. Inspect wheel metadata only: no installs,
# source builds, model downloads, Slurm submissions or environment creation.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$repo"
module load StdEnv/2023 python/3.11
work="${MATHCRAFT_WORK:-${SCRATCH:?}/mathcraft/benchmark-v1}"
task_python="$work/bootstrap/bin/python"
if [[ ! -x "$task_python" ]]; then
    printf 'The bootstrap interpreter from the earlier setup is missing. No environment was created or changed.\n' >&2
    exit 1
fi
"$task_python" -m pip install --dry-run --ignore-installed --no-index --only-binary=:all: \
    -r benchmarks/mathcraft/requirements-narval.txt
