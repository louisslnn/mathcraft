#!/bin/bash -l
set -euo pipefail
: "${SLURM_JOB_ID:?Submit with sbatch}" "${MATHCRAFT_V3_WORK:?}" "${MATHCRAFT_MODEL:?}" "${MATHCRAFT_STAGE:?}"
module load StdEnv/2023 python/3.11
legacy="${SCRATCH:?}/mathcraft/benchmark-v1"
source "$legacy/bootstrap/bin/activate"
cd "$MATHCRAFT_V3_WORK/repo"
export HF_HOME="$legacy/hf-home" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:?}" PYTHONDONTWRITEBYTECODE=1
node="${MATHCRAFT_NODE:-node}"
command -v "$node" >/dev/null || { echo 'Node.js is required for actual app rendering. Load an available Node module before submission; no packages are installed automatically.' >&2; exit 1; }
suffix=pilot
extra=()
if [[ "${MATHCRAFT_CONFIRMATION:-0}" == 1 ]]; then suffix=confirmation; extra+=(--confirmation); fi
python -u -m benchmarks.mathcraft_v3 run --stage "$MATHCRAFT_STAGE" --model "$MATHCRAFT_MODEL" \
  --cache "$legacy/models" --output "$MATHCRAFT_V3_WORK/results/$MATHCRAFT_STAGE/$MATHCRAFT_MODEL/$suffix" \
  --environment-lock "$legacy/environment.narval.json" --node "$node" "${extra[@]}"
