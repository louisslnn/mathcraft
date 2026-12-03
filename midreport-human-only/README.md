# Mid-project experiment status

Status recorded on 2026-12-02. The mid-project report has **not** been started.
The user will explicitly request drafting when ready.

## Completed and available locally

- Generation: the user reported that the three Stage C jobs finished and ran `collect`. Successful `prepare-work` output reported 24 selected outputs, six unassessable outputs, and unused judge-input metadata. Full Slurm state and complete Stage C exports have not yet been independently inspected in this checkout.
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

## What remains before reporting final new-experiment results

No additional GPU experiment is required. Preserve the full Stage C evidence
exports and audit provenance on the Mac before making complete quantitative
claims about this campaign. They are currently on Narval according to the user;
only the three public review files have been downloaded here.

On your Mac, from this repository root, download into a fresh destination:

```bash
mkdir midreport-human-only/narval-evidence
scp -r narval:scratch/mathcraft/midreport-20261202/evidence midreport-human-only/narval-evidence/
scp -r narval:scratch/mathcraft/midreport-20261202/audit midreport-human-only/narval-evidence/
scp narval:scratch/mathcraft/midreport-20261202/submitted-jobs.jsonl midreport-human-only/narval-evidence/
```

Do not overwrite existing downloads or human judgments. The exported bundles
should include all 25 attempts per model, the run identities, original outputs,
sessions and terminal Slurm accounting. The full audit supplies the sealed
technical checks, evidence copies and private mapping required for quantitative
analysis. Its private mapping should remain away from the reviewer while they
finish labels. If any export is partial, retain that fact in the report.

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
benchmarks, user-reported new execution, locally verified new evidence, technical
checks, assistant diagnostics, and any actual human assessments. Report the
24-output content-audit denominator separately from all 24 curriculum requests
per model/condition. Keep robustness probes separate. Missing parseable content
does not establish incorrect mathematics. Do not claim broad curriculum
alignment, teacher validation, improved student learning, or production readiness.

Use measurement theory and ECBD to explain the evaluation design. LLJ Cards is
relevant only as a considered, unused option for future automated evaluation.
