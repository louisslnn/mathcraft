#!/bin/bash -l
set -euo pipefail
: "${SLURM_JOB_ID:?Submit with sbatch}" "${MATHCRAFT_AUTHORING_WORK:?}" "${MATHCRAFT_MODEL:?}"
module load StdEnv/2023 python/3.11
legacy="${SCRATCH:?}/mathcraft/benchmark-v1"
source "$legacy/bootstrap/bin/activate"
cd "$MATHCRAFT_AUTHORING_WORK/repo"
export HF_HOME="$legacy/hf-home" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:?}" PYTHONDONTWRITEBYTECODE=1
python -m benchmarks.mathcraft_authoring verify-package --work "$MATHCRAFT_AUTHORING_WORK"
python -u -m benchmarks.mathcraft_authoring run --model "$MATHCRAFT_MODEL" --cache "$legacy/models" --environment-lock "$legacy/environment.narval.json" --output "$MATHCRAFT_AUTHORING_WORK/results/$MATHCRAFT_MODEL"
