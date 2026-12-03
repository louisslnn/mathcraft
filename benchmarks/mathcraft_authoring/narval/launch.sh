#!/bin/bash -l
set -euo pipefail
: "${SCRATCH:?}"
work="$SCRATCH/mathcraft/authoring-revision-v1"
cd "$work/repo"
# Atomic one-shot launch guard: never duplicate an earlier scored campaign.
mkdir "$work/launch-once" || { echo 'Campaign already launched; inspect jobs and evidence. Do not retry automatically.' >&2; exit 1; }
mkdir -p "$work/logs" "$work/results"
for model in qwen-9b qwen-27b mistral-24b; do
  gpus=2; cpus=12; ram=128G
  if [[ "$model" == qwen-9b ]]; then gpus=1; cpus=6; ram=64G; fi
  job=$(sbatch --parsable --account=def-nikkilob --job-name="mc-author-$model" --gres="gpu:a100:$gpus" --cpus-per-task="$cpus" --mem="$ram" --time=01:35:00 --signal=B:TERM@30 --output="$work/logs/$model-%j.out" --export="ALL,MATHCRAFT_AUTHORING_WORK=$work,MATHCRAFT_MODEL=$model" benchmarks/mathcraft_authoring/narval/job.sh)
  printf '%s %s\n' "$model" "$job" | tee -a "$work/submitted-jobs.txt"
done
