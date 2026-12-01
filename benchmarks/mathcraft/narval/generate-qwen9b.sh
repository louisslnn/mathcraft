#!/bin/bash -l
# Submit manually with sbatch from the uploaded repository root.
# Direct first generation campaign; no dependency on other models' smoke tests.
#SBATCH --account=def-nikkilob
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gpus-per-node=a100:1
#SBATCH --cpus-per-task=6
#SBATCH --mem=64G
#SBATCH --time=02:00:00
#SBATCH --job-name=mc-qwen-9b-generation
#SBATCH --output=mc-qwen-9b-generation-%j.out
set -euo pipefail
: "${SLURM_JOB_ID:?Submit with sbatch, not bash on a login node}"
module load StdEnv/2023 python/3.11
work="${SCRATCH:?}/mathcraft/benchmark-v1"
cd "$work/repo"
# This environment already passed Narval's CPU validation and dependency checks.
source "$work/bootstrap/bin/activate"
export HF_HOME="$work/hf-home" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-6}" TOKENIZERS_PARALLELISM=false
python -m benchmarks.mathcraft validate
python -m benchmarks.mathcraft preflight --cache "$work/models" --output "$work/tokenization.json"
python -m benchmarks.mathcraft freeze-env --output "$work/environment.narval.json"
printf 'Starting the 25 scored Qwen9B problem-generation requests.\n'
python -u -m benchmarks.mathcraft run --model qwen-9b --cache "$work/models" \
    --output "$work/results/generation/qwen-9b" --suite generation \
    --preflight "$work/tokenization.json" --environment-lock "$work/environment.narval.json"
