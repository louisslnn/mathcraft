# MathCraft evaluations

Tests, benchmark protocols, original model outputs, reviews, and reports for
bilingual Québec secondary-school mathematics generation. This repository
preserves completed evaluations alongside the code for subsequent experiments.

## Reports and evidence

| Evaluation | Status | Report / evidence |
| --- | --- | --- |
| Initial phase-two experiment | Existing repository results, preserved | [Summary](mathcraft/phase2_9554882/summary.md), [outputs](mathcraft/phase2_9554882/outputs.jsonl), [run metadata](mathcraft/phase2_9554882/run_meta.json) |
| Four-model pilot (v1) | Completed: 25 first attempts per model, including one robustness probe | [PDF report](Benchmarking%20open%20weight%20models/MathCraft%20model%20benchmarking%20report.pdf), [summary](Benchmarking%20open%20weight%20models/benchmark-summary.json), [verbatim prompts and outputs](Benchmarking%20open%20weight%20models/Complete%20prompts%20and%20model%20outputs.txt) |
| Three-model campaign (v2) | Completed: 75 first attempts across Qwen 9B, Qwen 27B, and Mistral 24B | [PDF report](output/pdf/MathCraft%20model%20benchmarking%20report%20-%20v2.pdf), [original evidence](evidence/v2/) |
| Controlled experiments (v3), Stage A | Completed observational non-thinking pilots: 25 first attempts each for Qwen 9B and Qwen 27B; content reviews and confirmation pending | [Updated PDF](output/benchmarking/v3-observational-report/MathCraft%20controlled%20benchmark%20v3.pdf), [summary](output/benchmarking/v3-observational-report/comparison-summary.json), [original evidence](Benchmarking%20open%20weight%20models/benchmark-v3-observational/evidence/) |
| Controlled experiments (v3), remaining stages | Code and local validation available; C/D/E runs are not included | [Current protocol](benchmarks/mathcraft_v3/README.md), [historical diagnostic PDF](output/benchmarking/v3-report/MathCraft%20controlled%20benchmark%20v3.pdf), [baseline](output/benchmarking/v3-baseline/) |

The four-model pilot includes Qwen Math 7B, Qwen 9B, Qwen 27B, and Mistral 24B.
Raw exported evidence files and their recorded model revisions, messages,
first attempts, timing, software, and Slurm accounting are retained unchanged.
The [content review JSON](Benchmarking%20open%20weight%20models/content-review.json)
and [CSV](Benchmarking%20open%20weight%20models/content-review.csv) are unblinded
assistant diagnostics, not independent teacher assessments. Numerical agreement,
schema validity, rendering, and full pedagogical quality are separate measures.
The solver diagnostic is implemented; the completed generation bundles do not
establish that it was run. No model is established as ready for unchecked use.

## Run local checks

Use Python 3.11+ from this repository's root. The unit suites do not submit
cluster jobs, download model weights, or call external AI services:

```bash
python -m pip install -r benchmarks/mathcraft/requirements-scoring.txt torch transformers accelerate
python -m unittest discover -s benchmarks/mathcraft/tests -v
python -m unittest discover -s benchmarks/mathcraft_v2/tests -v
python -m unittest discover -s benchmarks/mathcraft_v3/tests -v
python scripts/verify_evidence.py
python output/benchmarking/support/comparison_data.py
```

[Import validation](output/validation/import-2026-12-01/README.md) records 71
passing tests and four skipped artifact-dependent checks, plus integrity and
renderer checks. The original exported evidence is not altered by these tests.

The v1/v2 suites require the scoring dependencies, and v2 CPU tests require
Torch and Transformers. Optional checks that need pinned local tokenizers or
model configurations skip when those artifacts are unavailable. The legacy SymPy checker is included at its
original import path. Scoring dependencies are listed in
`benchmarks/mathcraft/requirements-scoring.txt`; inference and Narval requirements
have separate files. PDF generation requires `reportlab`; the older Word report
builders require `python-docx` and a document-to-PDF converter.
The historical v2 PDF builder additionally uses the Arial fonts supplied by macOS.

The `frontend/` directory contains the original application package manifest and
lockfile so the benchmark renderer can use the same dependency resolution. It
does not contain the teacher application. Install the dependencies with
`npm ci --prefix frontend` before renderer checks or rebuilding v3 packages.
Do not use the application's build or dev scripts in this evaluation repository.

For example, preview the current experiment without inference:

```bash
python -m benchmarks.mathcraft_v3 preview --stage a-no-thinking --model qwen-9b --output /tmp/mathcraft-preview.json
```

## Historical packages and reproducibility

`Benchmarking open weight models/` retains the original v2, v3, verified v3,
and observational v3 transfer packages, checksums, launch instructions, and
local validation records. These are frozen historical snapshots. Their commands
may refer to the former `GenAI_26` checkout or the author's Mac directories;
for current source commands, run from this repository root. Narval operations
remain manual; nothing is launched by importing this repository.

The current v3 source uses **descriptive latency with no pass/fail threshold**.
Older v3 PDFs, summaries, and packages retain historical 15-second median /
30-second p95 criteria. They are archived evidence of that protocol version,
not the policy of the current source. The observational package preserves the
later protocol. The two Stage A exports are completed runs; a prepared package
alone does not imply completed inference for the other stages.

`output/benchmarking/support/` contains the pilot report builders and evidence
checks, adjusted to this repository root. `output/benchmarking/review/` retains
the review working records. `output/benchmarking/v2-validation/` contains local
test, tokenizer, and renderer validation evidence. Model weights, environments,
caches, duplicate PDF render images, and temporary layout previews are omitted.
The benchmark dataset's sources and license are recorded under
`benchmarks/mathcraft/data/`.

## Bounded mid-project experiment

The [mid-project pilot](benchmarks/mathcraft_midreport/README.md) compares the
three models' content-only Stage C outputs with the completed A/v2 baselines.
The current evaluation scope is **human review only**; the optional LLM judge
from the original transfer package was dropped before submission.
[Current status and remaining evidence](midreport-human-only/README.md) records
the verified completed Stage C jobs, the downloaded full evidence and audit,
and the distinction between assistant solutions and completed human reviews.

The original transfer package is retained as a frozen execution artifact,
including its superseded optional judge instructions. Follow the current
human-only workflow rather than submitting the judge. The separate
`scripts/report_midreport_human.py` produces a report from a single student's
completed review without changing the frozen experiment identity.
