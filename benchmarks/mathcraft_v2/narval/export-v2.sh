#!/bin/bash -l
# Run manually after the three Slurm jobs have terminated.
set -euo pipefail
module load StdEnv/2023 python/3.11
work="${SCRATCH:?}/mathcraft/benchmark-v2"
source "$SCRATCH/mathcraft/benchmark-v1/bootstrap/bin/activate"
cd "$work/repo"
export PYTHONDONTWRITEBYTECODE=1
for model in qwen-9b qwen-27b mistral-24b; do
  python -m benchmarks.mathcraft_v2 export --work "$work" --model "$model"
done
