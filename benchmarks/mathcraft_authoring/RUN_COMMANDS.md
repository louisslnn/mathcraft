# Authoring/revision v1 — manual Narval execution

No cluster access has been used by the assistant. These commands use the existing `narval` SSH alias, account, cached model revisions and Python environment. No install or model download is performed.

## 1. Upload from your Mac

```bash
cd "/Users/maximerobatche-claive/Documents/McGill/Cours/Capstone Design/mathcraft/Benchmarking open weight models/benchmark-authoring-revision-v1"
shasum -a 256 -c SHA256SUMS
scp mathcraft-authoring-revision-v1.tar.gz narval:scratch/mathcraft/
```

## 2. Extract and launch on Narval

```bash
work="$SCRATCH/mathcraft/authoring-revision-v1"
mkdir "$work"
tar -xzf "$SCRATCH/mathcraft/mathcraft-authoring-revision-v1.tar.gz" -C "$work"
bash -l "$work/repo/benchmarks/mathcraft_authoring/narval/launch.sh"
```

Launch submits three parallel jobs: Qwen 9B (1 A100), Qwen 27B (2), Mistral 24B (2). Each has 95 minutes allocation including at most 30 minutes startup/preflight and at most 60 minutes scored generation. Queue delays and startup are separate from generation. Smoke tests are unscored. Five GPUs are needed for simultaneous jobs; queue availability can stagger starts.

## 3. Monitor

```bash
squeue -u "$USER"
cat "$SCRATCH/mathcraft/authoring-revision-v1/submitted-jobs.txt"
```

Use actual printed job IDs with `sacct -j JOB_ID --format=JobID,State,ExitCode,Elapsed,AllocTRES`. Preserve this accounting with the downloaded evidence. Inspect per-model logs. A Slurm COMPLETED state alone does not establish successful generation.

The runner exports `results/MODEL/evidence.json` automatically on termination. If an allocation was killed before the supervisor finalized, export only AFTER sacct confirms that job is terminal:

```bash
source "$SCRATCH/mathcraft/benchmark-v1/bootstrap/bin/activate"
cd "$SCRATCH/mathcraft/authoring-revision-v1/repo"
python -m benchmarks.mathcraft_authoring export --run "$SCRATCH/mathcraft/authoring-revision-v1/results/qwen-9b" --output "$SCRATCH/mathcraft/authoring-revision-v1/results/qwen-9b/evidence.json"
```

Repeat export for another interrupted model as needed, never inference. Started requests are retained as interrupted; descendants not executed remain not_started. Do not delete output directories or rerun launch. If one job was never submitted or failed before the output directory was created, inspect the failure first; do not invent a model result or substitute historical output.

## 4. Download from your Mac after termination

```bash
cd "/Users/maximerobatche-claive/Documents/McGill/Cours/Capstone Design/mathcraft/Benchmarking open weight models/benchmark-authoring-revision-v1"
mkdir downloaded
scp -r 'narval:scratch/mathcraft/authoring-revision-v1/results' downloaded/
scp -r 'narval:scratch/mathcraft/authoring-revision-v1/logs' downloaded/
scp 'narval:scratch/mathcraft/authoring-revision-v1/submitted-jobs.txt' downloaded/
```

Return the three `downloaded/results/MODEL/evidence.json` files for assistant diagnostic assessment. Preserve token files and logs too, including partial runs.

## 5. Local review and comparison

From the mathcraft repository, use Python 3 (no GPU dependencies imported by these commands):

```bash
python3 -m benchmarks.mathcraft_authoring controls --output authoring-controls
python3 -m benchmarks.mathcraft_authoring prepare-review --evidence "Benchmarking open weight models/benchmark-authoring-revision-v1/downloaded/results/qwen-9b/evidence.json" "Benchmarking open weight models/benchmark-authoring-revision-v1/downloaded/results/qwen-27b/evidence.json" "Benchmarking open weight models/benchmark-authoring-revision-v1/downloaded/results/mistral-24b/evidence.json" --output authoring-review
```

Complete controls and statement-only calculations according to README.md. Withhold private maps/control keys from the assessor until judgments are recorded. Then:

```bash
python3 -m benchmarks.mathcraft_authoring unlock-full --audit authoring-review --solutions authoring-review/independent-solutions.json
```

Complete assessments.json, preserving actual assistant identity, uncertainty and calculation evidence. Then:

```bash
python3 -m benchmarks.mathcraft_authoring report --audit authoring-review --assessments authoring-review/assessments.json --control-assessments authoring-controls/control-assessments.json --output authoring-comparison
```

`comparison.json` retains per-output evidence, paired comparisons, capabilities, revision results, uncertainty and repeat checks; `comparison.md` is the concise summary. No empirical model-comparison report can be completed before the new outputs and assessments exist.
