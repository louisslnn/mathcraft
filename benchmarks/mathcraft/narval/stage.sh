#!/bin/bash -l
# Online login-node preparation: installation/downloads only, no model inference.
set -euo pipefail
work="${1:?Usage: bash benchmarks/mathcraft/narval/stage.sh /path/to/scratch/mathcraft/benchmark-v1}"
repo="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$repo"
module load StdEnv/2023 python/3.11
mkdir -p "$work/wheelhouse" "$work/logs" "$work/pip-cache"
work="$(cd "$work" && pwd)"
export HF_HOME="$work/hf-home" HF_HUB_DISABLE_TELEMETRY=1
# Fail instead of compiling a source distribution on the shared login node.
export PIP_ONLY_BINARY=:all: PIP_CACHE_DIR="$work/pip-cache"
virtualenv --no-download "$work/bootstrap"
source "$work/bootstrap/bin/activate"
python -m pip install --no-index --only-binary=:all: --upgrade pip
# Check the complete closure before changing the environment. Ignore the partial
# earlier install so it cannot hide wheels that would be missing in offline jobs.
python -m pip install --dry-run --ignore-installed --no-index --only-binary=:all: -r benchmarks/mathcraft/requirements-narval.txt
# PyArrow is only needed to recreate the already-frozen public dataset locally.
python -m pip install --no-index --only-binary=:all: -r benchmarks/mathcraft/requirements-narval.txt
python -m pip freeze > "$work/requirements-narval.lock.txt"
# Try Alliance's local wheelhouse first for every exact build, then PyPI binary wheels.
while IFS= read -r requirement; do
    python -m pip download --no-deps --no-index --only-binary=:all: --dest "$work/wheelhouse" "$requirement"
done < "$work/requirements-narval.lock.txt"
python -m benchmarks.mathcraft stage --cache "$work/models"
printf 'Downloads staged in %s. Submit narval/check.sh with sbatch for CPU validation before GPU smoke tests.\n' "$work"
