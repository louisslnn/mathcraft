#!/bin/bash -l
# Submit manually FROM THE REPOSITORY ROOT; validation belongs in an allocated job.
#SBATCH --account=def-nikkilob
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:30:00
#SBATCH --job-name=mc-cpu-check
#SBATCH --output=mc-cpu-check-%j.out
set -euo pipefail
: "${SLURM_JOB_ID:?Submit this script with sbatch, not bash on a login node}"
work="${MATHCRAFT_WORK:-${SCRATCH:?}/mathcraft/benchmark-v1}"
cd "${SLURM_SUBMIT_DIR:?}"
module load StdEnv/2023 python/3.11
source "$work/bootstrap/bin/activate"
export HF_HOME="$work/hf-home" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-2}" TOKENIZERS_PARALLELISM=false
python -m benchmarks.mathcraft validate
python -m benchmarks.mathcraft preflight --cache "$work/models" --output "$work/tokenization.json"
printf 'CPU validation and all-model tokenization checks passed.\n'
