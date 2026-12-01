#!/bin/bash -l
set -euo pipefail
: "${SLURM_JOB_ID:?Submit with sbatch, never bash on a login node}" "${MATHCRAFT_V2_WORK:?}" "${MATHCRAFT_MODEL:?}"
module load StdEnv/2023 python/3.11
legacy="${SCRATCH:?}/mathcraft/benchmark-v1"
cd "$MATHCRAFT_V2_WORK/repo"
source "$legacy/bootstrap/bin/activate"
export HF_HOME="$legacy/hf-home" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:?}"
export PYTHONDONTWRITEBYTECODE=1
out="$MATHCRAFT_V2_WORK/results/generation/$MATHCRAFT_MODEL"
mkdir -p "$out"
printf 'Starting v2 generation for %s on %s with %s CPUs\n' "$MATHCRAFT_MODEL" "$(hostname)" "$SLURM_CPUS_PER_TASK"
python -u -m benchmarks.mathcraft_v2 run --model "$MATHCRAFT_MODEL" \
  --cache "$legacy/models" --output "$out" \
  --environment-lock "$legacy/environment.narval.json"
