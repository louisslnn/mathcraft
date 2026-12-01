#!/bin/bash -l
# Run MANUALLY on Narval. Downloads on the login node; inference only through Slurm.
# This operational helper does not modify the frozen benchmark source or prompts.
set -euo pipefail
module load StdEnv/2023 python/3.11
work="${SCRATCH:?}/mathcraft/benchmark-v1"
cd "$work/repo"
source "$work/bootstrap/bin/activate"
export HF_HOME="$work/hf-home" HF_HUB_DISABLE_XET=1 HF_HUB_DISABLE_TELEMETRY=1
unset HF_HUB_OFFLINE TRANSFORMERS_OFFLINE
mkdir -p "$work/logs"

# Only standard-library imports here. No model/tokenizer computation on the login node.
python - "$work" > "$work/remaining-generations-plan.tsv" <<'PY'
import json, sys
from pathlib import Path
from benchmarks.mathcraft.common import digest, models, protocol, source_fingerprint
from benchmarks.mathcraft.suite import load_items

w = Path(sys.argv[1])
reference = json.loads((w / 'results/generation/qwen-9b/run.json').read_text())
expected_source = '769522c0916b0fa77aa91069e5a4b7eb9eed70f97b83476178e12b0db2743b8c'
if reference['source_sha256'] != expected_source or source_fingerprint() != expected_source:
    raise SystemExit('Source differs from the completed Qwen9B run; do not mix experiments.')
if reference['protocol'] != protocol() or reference['items_sha256'] != digest(load_items('generation')):
    raise SystemExit('Prompts or protocol differ from Qwen9B.')
if json.loads((w / 'environment.narval.json').read_text()) != reference['software']:
    raise SystemExit('Environment lock differs from Qwen9B.')
proof = json.loads((w / 'tokenization.json').read_text())
if proof['source_sha256'] != expected_source or proof['suite_sha256'] != digest(load_items('all')) or proof['failures']:
    raise SystemExit('The saved tokenization check is missing, stale, or failed.')
for key in ('qwen-math-7b', 'qwen-27b', 'mistral-24b'):
    m = models()[key]
    folder = w / 'models' / key
    stamp = json.loads((folder / 'mathcraft-stage.json').read_text())
    if stamp['repo'] != m['repo'] or stamp['revision'] != m['revision'] or proof['models'][key]['revision'] != m['revision']:
        raise SystemExit('Staged metadata revision mismatch: ' + key)
    index = json.loads((folder / 'model.safetensors.index.json').read_text())
    if not index['weight_map']:
        raise SystemExit('Empty shard index: ' + key)
    out = w / 'results/generation' / key
    if (out / 'run.json').exists():
        old = json.loads((out / 'run.json').read_text())
        for field in ('source_sha256', 'protocol', 'items_sha256', 'software', 'selection', 'scored'):
            if old[field] != reference[field]:
                raise SystemExit('Existing results have a different identity: ' + key)
        if old['model'] != m:
            raise SystemExit('Existing model manifest differs: ' + key)
    print(key, m['repo'], m['revision'], m['gpus'], m['cpus'], m['ram_gb'], sep='\t')
PY

cat > "$work/remaining-generation.sbatch" <<'SBATCH'
#!/bin/bash -l
set -euo pipefail
: "${SLURM_JOB_ID:?}" "${MATHCRAFT_WORK:?}" "${MATHCRAFT_MODEL:?}"
module load StdEnv/2023 python/3.11
cd "$MATHCRAFT_WORK/repo"
source "$MATHCRAFT_WORK/bootstrap/bin/activate"
export HF_HOME="$MATHCRAFT_WORK/hf-home" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-6}" TOKENIZERS_PARALLELISM=false
out="$MATHCRAFT_WORK/results/generation/$MATHCRAFT_MODEL"
mkdir -p "$out"
trap 'sacct -n -P -j "$SLURM_JOB_ID" --format=JobIDRaw,State,ElapsedRaw,AllocTRES,Submit,Start,End > "$out/slurm-in-job-$SLURM_JOB_ID.txt" || true' EXIT
python -u -m benchmarks.mathcraft run --model "$MATHCRAFT_MODEL" \
    --cache "$MATHCRAFT_WORK/models" --output "$out" --suite generation \
    --preflight "$MATHCRAFT_WORK/tokenization.json" \
    --environment-lock "$MATHCRAFT_WORK/environment.narval.json"
SBATCH

while IFS=$'\t' read -r key repo revision gpus cpus ram; do
    if [[ -n "$(squeue --user="$USER" --noheader --name="mc-$key-generation" --format='%i %T')" ]]; then
        printf '%s already has a queued/running generation job; skipping.\n' "$key"
        continue
    fi
    state="$(python - "$work" "$key" <<'PY'
import json, sys
from pathlib import Path
from benchmarks.mathcraft.suite import load_items
p = Path(sys.argv[1]) / 'results/generation' / sys.argv[2] / 'records.jsonl'
rows = [json.loads(line) for line in p.read_text().splitlines() if line.strip()] if p.exists() else []
expected = {r['id'] for r in load_items('generation')}
if len({r['id'] for r in rows}) != len(rows) or any(r['id'] not in expected for r in rows):
    raise SystemExit('Unexpected or duplicate saved records; preserve and inspect them.')
print('complete' if {r['id'] for r in rows} == expected else 'remaining')
PY
)"
    if [[ "$state" == complete ]]; then
        printf '%s already has all 25 records; preserving them without another job.\n' "$key"
        continue
    fi
    shards=()
    while IFS= read -r shard; do shards+=("$shard"); done < <(python - "$work/models/$key/model.safetensors.index.json" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    print('\n'.join(sorted(set(json.load(f)['weight_map'].values()))))
PY
)
    [[ "${#shards[@]}" -gt 0 ]]
    printf 'Downloading only indexed weights for %s using one download worker.\n' "$key"
    hf download "$repo" "${shards[@]}" --revision "$revision" \
        --local-dir "$work/models/$key" --max-workers 1
    python -m benchmarks.mathcraft stage --cache "$work/models" --model "$key"
    jobid="$(MATHCRAFT_WORK="$work" MATHCRAFT_MODEL="$key" sbatch --parsable \
        --account=def-nikkilob --nodes=1 --ntasks=1 \
        --gpus-per-node="a100:$gpus" --cpus-per-task="$cpus" --mem="${ram}G" \
        --time=02:00:00 --export=ALL --chdir="$work/repo" \
        --job-name="mc-$key-generation" --output="$work/logs/%x-%j.out" \
        "$work/remaining-generation.sbatch")"
    printf '%s\t%s\n' "$key" "$jobid" | tee -a "$work/remaining-generations-submitted.tsv"
done < "$work/remaining-generations-plan.tsv"
