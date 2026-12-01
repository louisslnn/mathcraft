#!/bin/bash -l
# Resource directives are supplied by `python -m benchmarks.mathcraft submit`.
set -euo pipefail
: "${MATHCRAFT_WORK:?}" "${MATHCRAFT_MODEL:?}" "${MATHCRAFT_SELECTION:?}" "${MATHCRAFT_SMOKE:?}" "${SLURM_TMPDIR:?}"
module load StdEnv/2023 python/3.11
export HF_HOME="$MATHCRAFT_WORK/hf-home" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export PIP_ONLY_BINARY=:all: PIP_CACHE_DIR="$SLURM_TMPDIR/pip-cache"
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-6}" TOKENIZERS_PARALLELISM=false
virtualenv --no-download "$SLURM_TMPDIR/mathcraft-env"
source "$SLURM_TMPDIR/mathcraft-env/bin/activate"
python -m pip install --no-index --only-binary=:all: --find-links="$MATHCRAFT_WORK/wheelhouse" -r "$MATHCRAFT_WORK/requirements-narval.lock.txt"
campaign="$MATHCRAFT_SELECTION"
if [[ "$MATHCRAFT_SMOKE" == 1 ]]; then campaign=smoke; fi
out="$MATHCRAFT_WORK/results/$campaign/$MATHCRAFT_MODEL"
mkdir -p "$out"
trap 'sacct -n -P -j "$SLURM_JOB_ID" --format=JobIDRaw,State,ElapsedRaw,AllocTRES,Submit,Start,End > "$out/slurm-in-job.txt" || true' EXIT
args=(--model "$MATHCRAFT_MODEL" --cache "$MATHCRAFT_WORK/models" --output "$out")
if [[ "$MATHCRAFT_SMOKE" == 1 ]]; then
    python -m benchmarks.mathcraft run "${args[@]}" --smoke
    python -m benchmarks.mathcraft freeze-env --output "$MATHCRAFT_WORK/environment.narval.json"
else
    python -m benchmarks.mathcraft run "${args[@]}" --suite "$MATHCRAFT_SELECTION" \
        --preflight "$MATHCRAFT_WORK/tokenization.json" --environment-lock "$MATHCRAFT_WORK/environment.narval.json"
fi
