# MathCraft controlled benchmark: observational latency

Latency is measured and reported, never used as a pass/fail criterion. There is
no 15-second median or 30-second p95 requirement. Quality judgments remain
independent of runtime. The scientific generation controls are unchanged.
Old v3 evidence can be reanalysed without rerunning inference just to remove
those criteria. This package uses a new campaign directory and job-name prefix
to preserve existing experiments.

V2 source, evidence and results are preserved. This adds benchmark adapters and
an application-compatible assembly boundary; it does not change the production
teacher workflow. No assistant cluster connection, automatic installation,
model download, model promotion or deployment is performed.

## Experiment order and what is held fixed

- **A `a-no-thinking`**: Qwen 9B and 27B only. Exact v2 messages and per-case
  seeds; same hardware, BF16, sampling profile, 4096 input / 8192 output token
  ceilings and 900-second generation ceiling. Only thinking is disabled and
  non-thinking extraction is used. Mistral retains its original v2 baseline.
- **B `baseline`**: re-score existing Mistral outputs after removing exactly one
  complete outer JSON/Markdown fence. Preserve both views. Do not repair internal
  JSON, escaping, content or mathematics. This is offline, not new inference.
- **C `c-content`**: non-thinking for all three models; the application owns
  metadata and final packaging. Compare Qwen with A and Mistral with raw v2.
  Metadata/packaging removal is one responsibility-boundary intervention, not
  evidence about any individual removed instruction.
- **D `d-plain` versus `d-schema`**: identical content prompts and profiles on
  the same proven local vLLM server; only schema-constrained decoding differs.
- **E `c-content` versus `d-plain`**: ordinary decoding and identical prompts,
  profiles and ceilings; serving execution differs. Compare nominal configuration
  equivalence, not identical random streams or outputs. Engine-native sampling,
  kernels and distributed execution are part of this runtime intervention.

Do not change temperature, penalties, output limits, precision or substantive
mathematics requirements during these comparisons. The prompt, engine, model
revision, source fingerprint, software and seeds are frozen in run.json; resume
rejects a changed identity. Stages D/E remain unavailable until the compatibility
probe passes. Confirmation uses all base seeds 551, 552, 553, with request seeds
SHA256("BASE:CASE_ID") as in v2. Pilot base 551 matches the original campaign.

## Deterministic assembly contract

For C/D/E the model returns one JSON content object with nonempty strings:
`prompt`, `solution`, `answer`, `hint`, `teacherTip`. It does not return a wrapper,
metadata or `verification_expression`. For multiple choice it additionally
returns `options` (four nonempty strings without letters) and
`correct_option_index` (integer 0..3). `answer` contains the value without a
letter, and `prompt` contains no options. Code adds A)-D) and the answer letter.

Code copies format/topic/subtopic/prepLevel/difficulty from the request, sets
verification_expression=null, and emits the original ordered application schema:
prompt, solution, answer, hint, teacherTip, format, topic, subtopic, prepLevel,
difficulty, verification_expression. Duplicate keys, extras, missing fields,
non-finite values, labels, invalid indices and equivalent supported scalar
choices are rejected. JSON and mathematics are never silently repaired.

The independent checker safely derives the solution of one explicit linear
scalar equation in x from the question, without eval or a model-generated
verification expression. Other problems are explicitly unsupported. A target
match is not a full mathematical, multiple-choice or pedagogical pass.

Actual rendering uses the frontend's installed React Markdown, remark-math,
rehype-katex and KaTeX versions/defaults. The worker renders every field and
checks KaTeX errors, missed expressions and display-math loss. This is the real
rendering stack, not a browser screenshot or a teacher assessment.

## Local preparation and tests

Run from the GenAI_26 repository. Use Python 3.11 or newer with reportlab for PDF reports
(the Codex bundled Python includes it) and a Node version compatible with the
frontend dependencies. These commands perform no GPU inference:

```bash
python -m unittest discover -s benchmarks/mathcraft_v3/tests -v
python -m benchmarks.mathcraft_v3 preview --stage a-no-thinking --model qwen-9b --output /tmp/mathcraft-a-preview.json
python -m benchmarks.mathcraft_v3 baseline --evidence ../'Benchmarking open weight models/benchmark-v3-observational/evidence' --output ../'output/benchmarking/v3-baseline'
python -m benchmarks.mathcraft_v3 report --baseline ../'output/benchmarking/v3-baseline' --output ../'output/benchmarking/v3-report'
python -m benchmarks.mathcraft_v3 package --output ../'Benchmarking open weight models/benchmark-v3-observational'
```

The package includes the transitive renderer-only JavaScript/JSON files and licenses from
frontend/node_modules, preserving nested dependency versions (not fonts, build tools or a browser preview bundle), inherited frozen code and v3 tests.
Node itself and GPU inference environments are not bundled. The package manifest
hashes every included member. Do not change code under a running campaign.

## User-executed Narval pilot

On the Mac, outside SSH:

```bash
cd "/Users/maximerobatche-claive/Documents/McGill/Cours/Capstone Design/Benchmarking open weight models/benchmark-v3-observational"
scp mathcraft-benchmark-v3-observational.tar.gz narval:scratch/mathcraft/
```

In your existing Narval terminal:

```bash
module load StdEnv/2023 python/3.11
work="$SCRATCH/mathcraft/benchmark-v3-observational"
mkdir -p "$work"
tar -xzf "$SCRATCH/mathcraft/mathcraft-benchmark-v3-observational.tar.gz" -C "$work"
source "$SCRATCH/mathcraft/benchmark-v1/bootstrap/bin/activate"
cd "$work/repo"
```

Make a Linux Node executable available (`command -v node`, or export
`MATHCRAFT_NODE=/absolute/path/to/node`). If absent, inspect the available cluster
modules and load a compatible Node module before submitting. Nothing installs
Node or packages automatically. The worker fails before loading model weights
if rendering cannot start. Renderer JS assets are already in the package.

Submit **A only first**, inspect and export its results before choosing C:

```bash
python -m benchmarks.mathcraft_v3 submit --work "$work" --stage a-no-thinking --model qwen-9b
python -m benchmarks.mathcraft_v3 submit --work "$work" --stage a-no-thinking --model qwen-27b
squeue -u "$USER"
cat "$work/submitted-jobs.jsonl"
```

These use the original A100 allocations: 9B = 1 GPU / 6 CPUs / 64 GiB;
27B and 24B = 2 GPUs / 12 CPUs / 128 GiB. Account def-nikkilob; seven-hour
allocation ceiling per job, not a prediction. No solver suite or automatic
retry runs. Errors and interrupted started requests remain first attempts;
resumption generates only requests that were never started. A renderer or
backend initialization failure can be corrected and resumed before attempts start.

After jobs finish:

```bash
python -m benchmarks.mathcraft_v3 export --run "$work/results/a-no-thinking/qwen-9b/pilot" --output "$work/qwen-9b-a-evidence.json"
python -m benchmarks.mathcraft_v3 export --run "$work/results/a-no-thinking/qwen-27b/pilot" --output "$work/qwen-27b-a-evidence.json"
```

Then C, retaining all other controls (run these after A review):

```bash
python -m benchmarks.mathcraft_v3 submit --work "$work" --stage c-content --model qwen-9b
python -m benchmarks.mathcraft_v3 submit --work "$work" --stage c-content --model qwen-27b
python -m benchmarks.mathcraft_v3 submit --work "$work" --stage c-content --model mistral-24b
```

Export each C run with the same export command structure. Download evidence
JSONs using scp from the Mac. Original environment and staged weights under
benchmark-v1 are read only. Results live only in benchmark-v3-observational.

## Serving compatibility and D/E

Do not install or assume vLLM in the preserved environment. In a separate,
compatible environment and Slurm allocation, start a **local-only** vLLM server
using the exact staged revision, BF16 and original GPU count. Inspect that
installed release's `vllm serve --help`; use its actual supported flags for
local model path, served model name (qwen-9b, qwen-27b or mistral-24b), reasoning
disabled, tensor parallel size, and max context >=12288. No quantization. Keep
plain/schema runs on the same server and software. Disable cross-request prefix
caching and speculative decoding so stage order cannot create an accidental
cache advantage or introduce another decoding factor. The client tokenizes with the pinned local tokenizer before submission and enforces
the 4096 prompt-token ceiling. The server-reported input count must match exactly.
The operator must additionally confirm the pinned startup identity; the API alone
cannot attest which weight files the server loaded.

Create a server-description.json containing:

```json
{
  "model_repo": "Qwen/Qwen3.5-9B",
  "model_revision": "c202236235762e1c871ad0ccb60c8ee5ba337b9a",
  "dtype": "bfloat16",
  "gpu_count": 1,
  "max_model_len": 12288,
  "enable_thinking": false,
  "prefix_caching_enabled": false,
  "speculative_decoding_enabled": false,
  "input_ceiling_enforced": 4096,
  "startup_command": "REPLACE with the exact command actually running",
  "software": {"REPLACE": "exact serving environment manifest"}
}
```

Do not submit this example as evidence. Fill it from the actual server and
configuration. Use the correct pinned model values from a preview for other models.

Inside that allocation, on the same host as the server:

```bash
python -m benchmarks.mathcraft_v3 probe --model qwen-9b --cache "$SCRATCH/mathcraft/benchmark-v1/models" --server-url http://127.0.0.1:8000/v1 --description server-description.json --output compatibility-proof.json
python -m benchmarks.mathcraft_v3 run --stage d-plain --model qwen-9b --cache "$SCRATCH/mathcraft/benchmark-v1/models" --output "$work/results/d-plain/qwen-9b/pilot" --environment-lock serving-environment.json --server-url http://127.0.0.1:8000/v1 --compatibility-proof compatibility-proof.json
python -m benchmarks.mathcraft_v3 run --stage d-schema --model qwen-9b --cache "$SCRATCH/mathcraft/benchmark-v1/models" --output "$work/results/d-schema/qwen-9b/pilot" --environment-lock serving-environment.json --server-url http://127.0.0.1:8000/v1 --compatibility-proof compatibility-proof.json
```

The probe makes four unscored warmup requests across both languages and ordinary/
schema modes. It verifies API acceptance/completion and whether constrained
outputs assemble; it records raw responses and the server version. Acceptance
of a sampling field is not proof the server implements it identically to
Transformers. Failed/unsupported probes cannot enable structured experiments.
The proof distinguishes exercised capabilities from operator-declared settings.
Use an actual environment JSON for serving-environment.json; it is frozen as
part of the experiment identity. Client Python still needs the supplied v3
code and renderer. Localhost only; no external credentials or service calls.

First use concurrency 1. Only afterward run a separately versioned output folder
with `--concurrency 2` (then higher only if needed). Workload uses waves of N
requests, no artificial batching wait and no retry. Queueing within HTTP duration
counts. D comparisons require the same concurrency. HTTP duration is not
attributed GPU compute time; use server/Slurm accounting for aggregate allocation.

## Reviews, confirmation and reporting

```bash
python -m benchmarks.mathcraft_v3 review --evidence qwen-9b-a-evidence.json qwen-27b-a-evidence.json --output review-a
node benchmarks/mathcraft_v2/render-review.mjs review-a/render-input.json review-a/rendered
python -m benchmarks.mathcraft_v3 report --evidence qwen-9b-a-evidence.json qwen-27b-a-evidence.json --reviews review-a --baseline ../'output/benchmarking/v3-baseline' --output report-a
```

Reviewers derive answers from statements-first.csv before opening full outputs.
Keep private-key.json away from blinded reviewers; send the CSV and rendered
preview only. Assistant and teacher sheets are separate; reviewer identity,
evidence and all dimensions must be supplied. Allowed judgments: pass, fail,
uncertain; multiple_choice must be not_applicable for other formats. Independent
checker failures and disagreements require review; no model is promoted automatically.

Choose the best two configurations after these reviews, considering complete
content quality and the observed latency and GPU demand together. For each finalist, add `--confirmation`
to submit/run and use a **new** confirmation directory. This produces 72
curriculum outputs plus three separate probes, with bases 551/552/553. A
seven-hour interrupted confirmation can resume never-started cases; interrupted
started requests are retained as failures, not silently regenerated.

Reports include HTML, PDF and JSON, first-attempt technical results, both review
roles, language breakdowns, warm/cold timing, incomplete attempts and matched
comparison checks. Every attempt stays in the denominator. Latency uses median
and interpolated empirical p95, descriptive for this small sample. All warm
attempt timings enter latency statistics, including failures. A separate latency distribution covers jointly reviewed
usable outputs. No configuration is accepted or rejected by its latency. Teacher reviews are asynchronous quality
audits, not included as an online latency measurement. Online latency includes
request generation, assembly, automated validation and actual rendering.

Transformers first request after load is marked separately; startup cost is
recorded and added to its cold-inclusive value. Warm measurements exclude that
request. A pre-warmed server does not measure server cold start. Allocation
queue delay before a job starts is not an interactive serving latency estimate.
No successful retry is hidden: this campaign runs zero retries. An independently reviewed problem bank remains an optional alternative,
not a fallback triggered by a latency cutoff. Do not declare a bank usable before its content review.

If you later want to evaluate a reviewed-bank alternative locally:

```bash
python -m benchmarks.mathcraft_v3 bank --evidence finalist-1.json finalist-2.json --reviews review-finalists --output prepared-bank-evaluation
```

Only jointly reviewed, technically valid, renderer-checked curriculum content
can enter the bank. Equivalent full entries are deduplicated. The command times
100 warm in-memory retrieval/validation/rendering operations and records their
limited scope; it does not measure deployed network/storage latency or publish
anything. With no approved entries it refuses to manufacture a bank.
