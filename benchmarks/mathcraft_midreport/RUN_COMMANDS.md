# Run the bounded experiment yourself

> Current scope (2026-12-02): the user dropped the optional LLM judge.
> Generation jobs were reported finished, and the blinded review files were
> downloaded. Use [the current human-only workflow](../../midreport-human-only/README.md).
> Judge-related sections below document the original design; do not submit
> a judge job. The already transferred archive remains unchanged.

No jobs have been launched by preparing this package. Read README.md first. The existing `benchmark-v1` environment and all three model revisions must already be staged on Narval. Allow at most four hours of active experiment time, excluding queue waits, and stop if that budget is exhausted. Do not extract into an existing campaign or change source after submission.

## 1. Mac: verify and upload the prepared package

From the transfer directory supplied with this document:

```bash
shasum -a 256 -c SHA256SUMS
scp mathcraft-midreport-20261202.tar.gz narval:scratch/mathcraft/
```

## 2. Narval: extract once and submit three generation jobs

In your existing Narval terminal:

```bash
module load StdEnv/2023 python/3.11
source "$SCRATCH/mathcraft/benchmark-v1/bootstrap/bin/activate"
work="$SCRATCH/mathcraft/midreport-20261202"
if [[ -e "$work" ]]; then
  echo 'Campaign already exists: inspect it; do not extract over it.'
else
  mkdir -p "$work"
  tar -xzf "$SCRATCH/mathcraft/mathcraft-midreport-20261202.tar.gz" -C "$work"
fi
cd "$work/repo"
python -m benchmarks.mathcraft_midreport verify-package --work "$work"
command -v node
```

If Node is absent, inspect `module avail nodejs` and load an available compatible Linux Node module, or set `MATHCRAFT_NODE` to an existing executable. No automatic installation is performed. Then:

```bash
python -m benchmarks.mathcraft_midreport preflight --work "$work" --node "${MATHCRAFT_NODE:-node}"
python -m benchmarks.mathcraft_midreport submit-generation --work "$work" --node "${MATHCRAFT_NODE:-node}"
squeue -u "$USER"
cat "$work/submitted-jobs.jsonl"
```

This checks the preserved environment, staged shards/revisions, token ceilings and actual renderer before requesting GPUs. The three jobs use 1/2/2 A100s and 90 minutes each; no thinking or serving-engine intervention. It refuses to duplicate old Stage C runs. Repeated submission preserves existing job journal entries and attempts. Never manually resubmit a timed-out run to fill this pilot.

## 3. Narval: after all three jobs are terminal

Use job IDs from submitted-jobs.jsonl with `sacct` and inspect logs. Then:

```bash
python -m benchmarks.mathcraft_midreport collect --work "$work"
python -m benchmarks.mathcraft_midreport prepare-work --work "$work" --node "${MATHCRAFT_NODE:-node}"
python -m benchmarks.mathcraft_midreport submit-judge --work "$work"
cat "$work/judge-submitted.json"
```

If generation is incomplete, collect preserves `*-partial.json` snapshots and prepare-work stops. Keep the original results and logs; report the incomplete experiment rather than relabeling partial data as complete. The judge is a single 2-A100, 60-minute job; its inference remains inside Slurm. Do not submit if your remaining active budget cannot accommodate it.

## 4. Mac: download the audit and review while the judge runs

Choose a fresh local directory; replace this example only if it already exists:

```bash
mkdir midreport-return
scp -r narval:scratch/mathcraft/midreport-20261202/audit midreport-return/
```

Review statements-first.csv before opening full-review.html. Complete student-review.csv with the eight rubric labels, independent answers, reviewer identity and evidence. Only students use this sheet; no teacher assessment is implied. Keep the private files and judge outputs away from reviewers until their judgments are recorded. Instructions are in README.md.

## 5. Narval: retrieve judge accounting after the job is terminal

```bash
judge_id=$(python -c 'import json,os; print(json.load(open(os.environ["SCRATCH"]+"/mathcraft/midreport-20261202/judge-submitted.json"))["job_id"])')
sacct -j "$judge_id" --parsable2 --format=JobID%50,State%30,ExitCode,Elapsed,AllocTRES%500,Start,End > "$work/judge/slurm.txt"
```

On your Mac:

```bash
scp -r narval:scratch/mathcraft/midreport-20261202/judge midreport-return/
```

Use the packaged source from this campaign for analysis, or the unchanged checkout from which it was built. From that repository root (adjust the absolute return path to where you created midreport-return):

```bash
python -m benchmarks.mathcraft_midreport report \
  --audit /absolute/path/to/midreport-return/audit \
  --judge /absolute/path/to/midreport-return/judge \
  --output /absolute/path/to/midreport-return/report
```

The audit embeds byte-preserved copies of the six source bundles; analysis therefore works after download without Narval filesystem paths. Student-review.csv is intentionally editable; other audit files are hash-sealed. Report uses completed human and judge observations with explicit missingness; no missing judgment counts as a pass. For an unavailable judge, an empty judge directory produces an explicit missing-coverage report. Final artifacts: report.md, summary.json, disagreements.json, failure-examples.json. Allocation data is unavailable unless accounting was captured.

For an incomplete generation campaign, download the entire isolated campaign's `results/`, `evidence/`, `logs/` and submission journal. The normal report requires complete paired generation evidence; retain these partial artifacts for an explicitly incomplete report.
