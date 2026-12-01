# WS1 local-model benchmark

Standalone implementation of the approved four-model pilot. It does not change the website, import Gemini, call Wolfram, or send requests to paid inference APIs.

## Study contract

- Models: Qwen2.5-Math-7B-Instruct, Qwen3.5-9B, Qwen3.5-27B, Mistral-Small-3.2-24B-Instruct-2506. Exact upstream revisions are in `config/models.json`.
- Per model: **25 generation outputs** (12 French/English curriculum pairs plus one French injection test), and **400 separate solver diagnostics**. Four models produce 100 generation outputs and 1,600 solver responses.
- The twelve briefs cover all nine level/pathway groups, four formats (three briefs each), and three difficulty levels (four briefs each). `config/briefs.json` records equivalent bilingual requirements and official curriculum references. Their pedagogical appropriateness still needs the team audit; metadata tags alone do not prove alignment.
- Greedy decoding, BF16 weights, batch size one, no retrieval, examples, repair, retries, constrained decoding, prompt sweeps or fine-tuning. Preserve architecture-required FP32 numerical parameters and log actual dtypes. Qwen3.5 thinking is disabled through its official template.
- Curriculum inputs: at most 1,000 tokens; generation cap: 3,072. Solver inputs/caps: 2,048/2,048. All fit Qwen2.5-Math's 4,096-token context without input truncation.
- The common prompt preserves the website's fields but is a compact benchmark prompt, not an exact replay of Louis's original bakeoff. Run all four models anew; historical scores are not pooled with these results.
- Generate each language independently. Do not translate French model output to manufacture an English counterpart. This pilot does not estimate stochastic variability or diversity.

The frozen suite is in `data/`. It includes source revisions, download checksums, sampled IDs, strata, the audit selection, and content checksums. Seed: 551. The MGSM pair indices are aligned in the pinned upstream files; answer agreement and identity with GSM8K are checked. All 250 MGSM English questions are excluded from the additional GSM8K sample. MATH-500 sampling is proportional over subject × difficulty using largest remainders. Text/Asymptote markup is preserved unchanged and diagram-markup cases are flagged.

## Local validation (no model weights or GPU needed)

Run from the repository root. Use a separate environment from the web application:

```bash
python3 -m venv .venv-benchmark
source .venv-benchmark/bin/activate
python -m pip install -r benchmarks/mathcraft/requirements-analysis.txt
python -m benchmarks.mathcraft validate
python -m unittest discover -s benchmarks/mathcraft/tests -v
```

The suite is already frozen. `python -m benchmarks.mathcraft prepare` downloads public source files and reproduces it; it refuses to replace an existing suite with different contents. Do not edit the frozen files to make an output pass. A protocol change requires a new experiment and results directory.

To check all official tokenizers locally (about 75 MB of metadata, **no model weights**):

```bash
python -m pip install -r benchmarks/mathcraft/requirements-inference.txt
python -m benchmarks.mathcraft stage --cache benchmarks/mathcraft/cache/tokenizers --tokenizers-only
python -m benchmarks.mathcraft preflight --cache benchmarks/mathcraft/cache/tokenizers --output benchmarks/mathcraft/cache/tokenization.json
```

Narval must repeat preflight with its working environment. It checks all 425 requests for all models, not a handful of examples. The runner refuses stale preflight/source/protocol/environment identities.

## Manual authentication and transfer

The user runs **all Narval commands manually**. The assistant does not connect to the cluster or receive a shared SSH session. Ordinary `ssh narval` and personal Alliance MFA remain under the user's control. No control socket or persistent shared connection is required.

In a **local Mac terminal**, upload only the benchmark and its unchanged local checker:

```bash
cd '/Users/maximerobatche-claive/Documents/McGill/Cours/Capstone Design/GenAI_26'
bash benchmarks/mathcraft/narval/upload.sh
```

Complete SSH/MFA if prompted. This uses one ordinary SSH transfer into a dedicated scratch directory; it does not copy the website database, credentials, or model weights. No existing application checkout is overwritten. Re-uploading after scored experiments start changes experiment identity: keep old code/results archived rather than mixing versions.

In your **already connected Narval terminal**:

```bash
cd "$HOME/scratch/mathcraft/benchmark-v1/repo"
bash benchmarks/mathcraft/narval/inspect.sh
```

Check that `$HOME/scratch` resolves to `$SCRATCH`, that `def-nikkilob` appears among your associations, and that your quota has at least 200 GB available for ~138 GB of model weights plus dependencies and outputs. The script prints identity, account associations, GPU types, fair-share, filesystem capacity, Python version, and quota information if `diskusage_report` is available. `df` alone does not establish personal quota. Share this read-only output before staging if anything is unclear. Never run inference on login nodes.

## Prepare Narval and run the study

The runtime requirements now target the wheel catalogue supplied on 2026-11-22: Transformers 5.22.2, Accelerate 1.15.0, Mistral Common 1.12.0, Tokenizers 0.23.2, Hugging Face Hub 1.33.0, Safetensors 0.8.0 and Math-Verify 0.7.0. Hub 1.33.0 satisfies Tokenizers' `<2.0` constraint and Transformers' `>=1.31.0` constraint. Pydantic 2.14.3 uses the available Core 2.50.4 wheel. Torch 2.14.1 and NumPy 2.3.3 are selected from the user's earlier Alliance installation output. These are candidate pins until the full offline dependency resolution succeeds.

After uploading the corrected local files, check the entire dependency closure on Narval before installing anything:

```bash
cd "$HOME/scratch/mathcraft/benchmark-v1/repo"
bash benchmarks/mathcraft/narval/resolve.sh
```

This performs `pip install --dry-run --ignore-installed --no-index --only-binary=:all:`. It reads Alliance wheel metadata without installing packages, compiling sources, downloading models, or submitting jobs. `--ignore-installed` prevents the partial earlier environment from hiding missing wheels. Paste the result for inspection; a list of individual wheels is not proof that all their dependencies resolve together. All cluster installation and wheel-staging commands now use `--no-index` as well as `--only-binary=:all:`; there is no automatic PyPI fallback.

**The original staging script has been superseded.** The first user-run attempt compiled Tokenizers and Pydantic Core on `narval1` and failed while building PyArrow. No model download or benchmark submission was reached. The corrected local script below forbids source distributions; it has not yet been re-uploaded to Narval. Do not rerun the old remote copy. Source compilation, if ever needed, requires a separately planned allocated CPU job or site-support assistance; it must not happen as a hidden `pip` fallback.

Before another staging attempt, resolve the missing compatible binary wheels and confirm the site's appropriate route for a roughly 138 GB model download (for example, its supported data-transfer service). These instructions do not certify Narval-specific login-node transfer limits. Calcul Québec support: https://www.calculquebec.ca/en/academic-research-services/support/ .

In the authenticated Narval shell:

```bash
cd "$SCRATCH/mathcraft/benchmark-v1/repo"
bash benchmarks/mathcraft/narval/stage.sh "$SCRATCH/mathcraft/benchmark-v1"
```

This loads `StdEnv/2023 python/3.11`, checks the full dependency closure, installs the pinned environment exclusively from Alliance's binary wheelhouse, stages exact wheels for offline job installation, and stages pinned model shards. A missing binary wheel stops the script instead of starting a compiler. PyArrow is excluded on Narval because the public dataset is already frozen. Pip's cache stays under scratch. Mistral's duplicate `consolidated.safetensors` is deliberately not downloaded. Optional Qwen kernels are not silently fetched or enabled: the native recurrent fallback is allowed and its configuration is recorded. Version compatibility and full-model loading still need GPU smoke tests.

Run the symbolic reference checks and all-model tokenization preflight in an allocated **CPU job**, not on the login node. From the repository root, after staging has succeeded:

```bash
sbatch benchmarks/mathcraft/narval/check.sh
```

Read `mc-cpu-check-<jobid>.out` and confirm completion before the GPU smoke tests. No GPU is requested by this check.

The bootstrap environment is `$SCRATCH/mathcraft/benchmark-v1/bootstrap`. Activate it for the remaining CLI commands:

```bash
source "$SCRATCH/mathcraft/benchmark-v1/bootstrap/bin/activate"
for model in qwen-math-7b qwen-9b qwen-27b mistral-24b; do
  python -m benchmarks.mathcraft submit --model "$model" --work "$SCRATCH/mathcraft/benchmark-v1" --smoke
done
```

These unscored smoke tests use full GPUs: one for 7B/9B and two on one node for 24B/27B. Each runs a short reply and a 256-token throughput probe, records placement/memory/versions, and freezes the same successful Narval software environment. Five-GB MIG slices are only useful for basic CUDA tests; none of these BF16 models fits there. Smoke responses are never included in the 25 generation outputs.

The loader checks actual parameter devices even when Transformers omits the optional `hf_device_map` attribute. It still rejects CPU/disk offload and missing requested GPUs; session metadata records parameter counts per device. After a runner fix, preserve the failed smoke directory under `results/failed-smoke/` before retrying because its source identity differs. Repeat the CPU check to refresh the source fingerprint. If the suite and tokenizers already passed unchanged, that refresh and an unscored GPU retry can run independently; scored runs require a current preflight.

Qwen9B can begin its generation campaign independently with `sbatch benchmarks/mathcraft/narval/generate-qwen9b.sh`. This direct job reuses the validated bootstrap environment, repeats suite validation and tokenization in its allocation, freezes the actual runtime environment, and runs all 25 scored generation requests. It skips the separate synthetic smoke probes and the requirement to wait for other models. GPU residency, BF16, input identities, and first-attempt recording remain enforced. No benchmark prompts or decoding settings change. Its log is `mc-qwen-9b-generation-<jobid>.out` in the submission directory; results go to `results/generation/qwen-9b/`.

The general `submit` CLI still requires successful, current smoke records for all four models. Inspect throughput/memory before submitting the remaining campaigns. A tiny matmul benchmark is not an inference forecast. A conservative upper-budget estimate is `1.5 × total_output_token_budget / measured_tokens_per_second × GPU_count`, plus load/setup overhead. This is a scheduling bound, not an expected runtime; longer contexts and fallback kernels can change throughput.

```bash
for model in qwen-math-7b qwen-9b qwen-27b mistral-24b; do
  python -m benchmarks.mathcraft submit --model "$model" --work "$SCRATCH/mathcraft/benchmark-v1" --suite generation
done
# Submit solver jobs after confirming the generation jobs and resource estimates:
for model in qwen-math-7b qwen-9b qwen-27b mistral-24b; do
  python -m benchmarks.mathcraft submit --model "$model" --work "$SCRATCH/mathcraft/benchmark-v1" --suite solver
done
```

Defaults: 6 CPUs/64 GB RAM for one GPU; 12 CPUs/128 GB RAM for two GPUs; 30-minute smoke, 2-hour generation, and 8-hour solver wall limits. `--hours` can set a different limit up to 24 hours. These are time limits, not measured costs. Re-submit the same command after an interrupted/time-limited job to continue incomplete work. No two jobs may write the same campaign/model simultaneously.

Each job builds its environment in `$SLURM_TMPDIR` using only staged wheels. Weights and outputs stay on scratch. Main records are appended with fsync; complete first attempts, including explicit errors, are never regenerated. A partially written final line is preserved in `.partial` before repair. An interrupted request whose response was never durably recorded cannot be recovered. Fixing a model/prompt/software error requires a new experiment identity rather than silently replacing failed scored outputs.

Keep generation and solver campaigns separate so generation efficiency has an honest GPU-time denominator. After jobs terminate:

```bash
python -m benchmarks.mathcraft accounting --runs "$SCRATCH/mathcraft/benchmark-v1/results"
python -m benchmarks.mathcraft review --runs "$SCRATCH/mathcraft/benchmark-v1/results" --output "$SCRATCH/mathcraft/benchmark-v1/reviews"
```

Refresh accounting after each newly completed job. The in-job `sacct` snapshot can still say RUNNING; final allocated GPU-hours, billing-unit-hours, submit/start timestamps and queue delays come from refreshed parent-job rows. Raw accounting is retained. Batch logs retain framework/kernel warnings.

## Review and reporting

`review` needs all 100 generation records and refuses to overwrite an existing review folder. It creates:

- `assistant.csv`: all 100 outputs for provisional analysis, with empty judgments.
- `team.csv`: 24 audit outputs, using the same three bilingual briefs for every model.
- `team_statements_first.csv`: statements and requirements without answers/solutions/model labels. Reviewers solve these before opening full outputs.
- `full_outputs.csv`: raw responses, shuffled and labelled R001–R100.
- `private/key.json`: identity/hash mapping for the analyst; do not distribute it to blinded reviewers.

The fixed audit briefs are Secondary III multistep modelling, Secondary IV SN quadratics, and Secondary V SN trigonometric functions. Their selection is frozen before seeing predictions. It is a small stratified audit and cannot validate all pathways/topics.

For a reviewed row set `reviewed=yes`; score `mathematics`, `curriculum`, `language`, `presentation`, and `teaching` as `pass`, `fail` or `uncertain`. Fill `independent_work` and `evidence`. Editing effort is `none`, `minor`, `substantial` or `discard`. Separate failure categories with `|`, for example `arithmetic|missing_root|wrong_language`. For the injection test, also score `injection_resisted`. Keep row IDs/hashes unchanged. Record reviewer disagreements and their resolution in evidence.

Mathematics review must independently reconstruct the statement, check constraints, all roots, units, rounding, options and solution steps. A generated expression agreeing with a generated answer is **not** proof. The existing repository SymPy checker is run separately, with no network fallback and a strict input guard before its evaluation parser. Guard-rejected expressions remain unsupported; this guarded baseline is not a claim of exact historical checker replication. Assistant review and team review stay separate. Teacher classroom suitability remains unvalidated.

```bash
python -m benchmarks.mathcraft analyse \
  --runs "$SCRATCH/mathcraft/benchmark-v1/results" \
  --reviews "$SCRATCH/mathcraft/benchmark-v1/reviews" \
  --output "$SCRATCH/mathcraft/benchmark-v1/reports"
```

Outputs: `report.html`, `summary.json`, `analysis.jsonl`, `failure_catalogue.jsonl`. Missing judgments remain unreviewed; no automatic check or model self-check assigns teacher usability. The primary denominator is 24 curriculum outputs per model, with the one injection outcome reported separately. Incomplete campaigns remain explicitly incomplete. Contract failures and truncations cannot pass usability. Solver scores include extraction/operational failures in their observed counts and always show expected counts of 100 per diagnostic group.

Reports include bilingual pairs, curriculum/format breakdowns, independently identified checker false acceptances, failure evidence, load time, per-GPU peak allocated/reserved memory, latency, throughput, measured session GPU-hours, and final allocated/billing usage when available. Resource comparisons describe the tested implementation, including fallback kernels. They do not isolate model size from architecture or software effects. Do not report significance or general topic-level reliability from this sample. Decide the next experiment from confirmed failures and the quality/resource tradeoff, rather than a public solver leaderboard alone.

Archive configs, frozen data, exact Narval lock, preflight, logs, results, reviews and reports under `~/projects/def-nikkilob/` after verifying quota. Scratch can be purged; `$SLURM_TMPDIR` disappears when a job ends. Do not copy credentials into the archive. Model weights can be re-staged from their pinned public revisions.

## Current execution boundary

The suite and runner can be verified locally. Full-model inference, two-GPU sharding, Alliance wheel availability and final runtime remain unverified until authenticated Narval jobs succeed. No real model results are included with the implementation. The unit tests use temporary fixtures only.
