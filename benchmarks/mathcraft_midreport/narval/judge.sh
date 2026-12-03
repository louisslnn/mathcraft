#!/bin/bash -l
set -euo pipefail
: "${SLURM_JOB_ID:?Submit with sbatch}" "${MATHCRAFT_MIDREPORT_WORK:?}"
module load StdEnv/2023 python/3.11
legacy="${SCRATCH:?}/mathcraft/benchmark-v1"
source "$legacy/bootstrap/bin/activate"
cd "$MATHCRAFT_MIDREPORT_WORK/repo"
export HF_HOME="$legacy/hf-home" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:?}" PYTHONDONTWRITEBYTECODE=1
python -u -m benchmarks.mathcraft_midreport judge --audit "$MATHCRAFT_MIDREPORT_WORK/audit" \
  --cache "$legacy/models" --output "$MATHCRAFT_MIDREPORT_WORK/judge" --environment-lock "$legacy/environment.narval.json"
