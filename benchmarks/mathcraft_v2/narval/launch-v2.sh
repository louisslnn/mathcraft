#!/bin/bash -l
# Run manually after extracting the package in $SCRATCH/mathcraft/benchmark-v2.
set -euo pipefail
module load StdEnv/2023 python/3.11
work="${SCRATCH:?}/mathcraft/benchmark-v2"
legacy="$SCRATCH/mathcraft/benchmark-v1"
cd "$work/repo"
source "$legacy/bootstrap/bin/activate"
export HF_HOME="$legacy/hf-home" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export PYTHONDONTWRITEBYTECODE=1
python -m benchmarks.mathcraft_v2 validate
python -m benchmarks.mathcraft_v2 inspect --work "$work"
python -m benchmarks.mathcraft_v2 preview --output "$work/preview-prompts.json"
python -m benchmarks.mathcraft_v2 submit --work "$work"
