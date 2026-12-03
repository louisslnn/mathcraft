# Mid-project experiment status

Status recorded on 2026-12-02. The mid-project report has **not** been started.
The user will explicitly request drafting when ready.

## Completed and available locally

- Generation: all three Stage C exports are now downloaded and locally verified. Each contains 25 recorded first attempts (24 curriculum requests and one separate robustness probe). The three parent Slurm jobs are COMPLETED with exit code 0:0. The audit contains 24 selected outputs, six unassessable outputs, and unused judge-input metadata.
- The three supplied review files are preserved unchanged: `statements-first.csv`, `full-review.html`, and `student-review.csv`.
- The existing v1/v2/Stage A results, frozen protocols, benchmark implementation, original transfer package, and local validation records are retained elsewhere in this repository.
- A separate companion script, `scripts/report_midreport_human.py`, validates one student's completed CSV and produces technical and human-content summaries without running or consulting an LLM judge. It is outside the frozen pilot source fingerprint.
- `assistant-solutions.md` records the assistant's independent answers and subsequent comparison with generated solutions. All simple paths in the four available networks were enumerated independently to verify global minima. This is assistant diagnostic evidence, not a human assessment or an independent teacher review.

## Evaluation scope

The user dropped the optional LLM judge. Do not submit it, retry generation,
change the frozen campaign, or start a new experiment merely to remove judge
metadata. No judge submission or judge outputs were supplied to this checkout.
The `judge_requests` count printed by preparation describes unused inputs, not
executed evaluation. The original transfer archive retains the former design
for reproducibility; its instructions to submit the judge are superseded.

The requested content assessment is by the user alone. At this snapshot,
**0/24 rows** in `student-review.csv` are marked reviewed. The later request for
assistant solutions did not authorize attributing those solutions to the user.
If the user chooses to validate the exercises personally, record their own
judgments and disclose that assistant answers were already shown. The review
can remain blinded to generator/condition, but is no longer independent of the
assistant's answers. If no human review is completed, the report must describe
content findings as assistant diagnostics rather than human validation.

## Verified Stage C evidence and report readiness

The full evidence is now preserved under `narval-evidence/`:

- `evidence/`: the three Stage C exports plus the Qwen Stage A and Mistral v2 baselines.
- `audit/`: sealed audit inputs, technical checks, six byte-preserved source bundles, private mapping and review sheets.
- `logs/`: the three original generation job logs.
- `submitted-jobs.jsonl`: the submission record.

| Model | Job ID | Recorded attempts | Curriculum / robustness | Slurm state | Elapsed allocation |
|---|---|---:|---|---|---|
| Qwen 9B | 11347917 | 25 | 24 / 1 | COMPLETED, 0:0 | 00:16:44 |
| Qwen 27B | 11347918 | 25 | 24 / 1 | COMPLETED, 0:0 | 00:34:00 |
| Mistral 24B | 11347919 | 25 | 24 / 1 | COMPLETED, 0:0 | 00:24:34 |

The checked run identities match the frozen Stage C configuration. All per-record
hashes, audit seals, and baseline/source copies pass validation. The three public
review files match the original local downloads exactly. The validation record
is `output/validation/midreport-2026-12-02/stage-c-download-validation.json`;
it includes byte checksums for every downloaded evidence file.

All execution and provenance inputs needed for the new-experiment comparison
are now local. No additional GPU experiment is required. Completed allocations
do not imply mathematically correct or pedagogically usable outputs: calculate
and discuss those measures separately when drafting is requested.

The remaining distinction concerns evaluation claims: both local and downloaded
student sheets are 0/24 reviewed. A report can describe automatic technical
results and the saved assistant diagnostics immediately. Claims of human content
validation require actual human judgments. Do not fill those blanks using the
assistant's identity or attribute its answers to the user. Keep the private
mapping away from the reviewer if generator/condition blinding is still desired.

After the user completes their student review, the already supplied Narval
workflow uploads only `student-review.csv` and runs:

```bash
work="$SCRATCH/mathcraft/midreport-20261202"
cd "$work/repo"
python scripts/report_midreport_human.py --audit "$work/audit" --output "$work/report-human-only"
```

The companion script must first be uploaded to `$work/repo/scripts/`, as in the
chat instructions. Do not enter the assistant's labels under the student's
identity. With unfinished rows the tool reports incomplete human review.

## Drafting boundaries

When the user requests the mid-project report, distinguish completed historical
benchmarks, locally verified Stage C execution and evidence, technical
checks, assistant diagnostics, and any actual human assessments. Report the
24-output content-audit denominator separately from all 24 curriculum requests
per model/condition. Keep robustness probes separate. Missing parseable content
does not establish incorrect mathematics. Do not claim broad curriculum
alignment, teacher validation, improved student learning, or production readiness.

Use measurement theory and ECBD to explain the evaluation design. LLJ Cards is
relevant only as a considered, unused option for future automated evaluation.
