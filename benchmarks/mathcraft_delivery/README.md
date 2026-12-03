# Delivery corrections after the Stage C pilot

The original v3 source, Narval exports, scores, audit seals and transfer archive
are preserved. This module is a separate correction/diagnostic layer. It is not
injected into the frozen runner and has not been run on Narval. No model is
promoted and no new generation job is submitted here.

## Root causes

**Mistral decoder API mismatch.** The v3 adapter unconditionally calls the
underlying tokenizer with the Hugging Face keyword `skip_special_tokens`.
`mistral_common.tokens.tokenizers.mistral.MistralTokenizer.decode` instead takes
`tokens` and `special_token_policy`. The model weights loaded and generation
was attempted, but decoding raised TypeError for all 25 requests. The old
backend constructs its result only after decoding; those error records contain
neither output text nor generated token IDs. Their generated content cannot be
recovered from the exported evidence. Slurm COMPLETED does not mean successful
requests. This is an implementation failure, not a Mistral capability result.

`backend.Tokenizer` dispatches explicitly by model family, using Mistral's
KEEP/IGNORE policies for raw/final text and the unchanged Hugging Face behavior
for Qwen. `backend.TransformersBackend` explicitly selects that tokenizer for a
subsequent versioned experiment. Regression tests exercise the real installed
Mistral wrapper with a stub instruct tokenizer: the historical adapter raises
the same TypeError, and the corrected adapter succeeds without GPU inference.
The historical tests used a permissive Hugging Face-style fake, so they did not
exercise the incompatible API. A new campaign must select this backend in its
own versioned runner and record the new source identity; do not monkey-patch or
resume the frozen campaign. A genuine Mistral generation result still needs a
new run with the corrected integration.

**Formatting responsibility remained with the model.** Stage C removes metadata,
field order, the final questions wrapper and option labels from model output.
It still prompts the model to emit valid JSON strings, escape LaTeX correctly,
choose dollar delimiters and place display blocks on separate lines. Its schema
is included in the prompt, not enforced by a constrained decoder. Consequently,
application assembly runs only after successful parsing and cannot eliminate
serialization errors. This was partial responsibility transfer, not full
application-owned formatting.

**Rendering policy amplified the problem.** The legacy scorer treats every
`$$...$$` span as a requested display block. The Markdown parser can render a
same-line double-dollar expression inline, so the count of KaTeX display nodes
falls below that expectation. Many failures were a display-layout mismatch,
not missing or mathematically wrong equations. Inline fractions are also
rejected by the legacy presentation policy even if valid mathematical content.
Other outputs have real invalid escapes, JSON-decoded form-feed/tab characters,
unsupported delimiters, bare LaTeX, or ambiguous currency-dollar use. Those are
distinct problems and are not silently repaired here.

## What the correction implements

`formatting.format_question` operates only on successfully assembled content.
Code places existing display expressions on separate block lines and promotes
fractions inside supported inline math to display blocks. It preserves every
LaTeX expression, prose content and metadata; serializes through Python JSON;
and checks that mathematical expression bodies have not changed. Ambiguous or
unbalanced delimiters, escaped currency, and code are rejected instead of
reinterpreted. It does not alter answers, solve equations, repair JSON, remove
duplicate correct options, or hide original failures.

Run the separate offline ablation with a new output directory:

```bash
python -m benchmarks.mathcraft_delivery \
  --evidence midreport-human-only/narval-evidence/evidence/qwen-9b-c.json \
             midreport-human-only/narval-evidence/evidence/qwen-27b-c.json \
             midreport-human-only/narval-evidence/evidence/mistral-24b-c.json \
  --output /tmp/mathcraft-delivery-diagnostic
```

It rechecks source hashes and emits original-versus-adapted counts, transformed
copies, per-field changes and remaining error categories. The raw evidence is
never overwritten. `output/benchmarking/stage-c-delivery-diagnostic/` records the
first diagnostic. Reconstructed static rendering is not new inference or a new
latency measurement. No mathematical-quality claim follows from a formatting
pass. This ablation has not applied the same adapter to every baseline, so do
not use it as evidence of an improved Stage C versus baseline comparison.

## Correct boundary for the next generation pipeline

The model should construct exercise content and its mathematical meaning. Code
should own metadata, JSON serialization, option labels, field order, math block
placement and teacher-visible presentation. To enforce that boundary:

1. Use a constrained structured-output backend for a typed content schema,
   rather than merely mentioning a schema in the prompt. JSON escaping must
   be guaranteed by the decoder/transport. The existing D schema experiment
   was not run and its backend compatibility still needs verification.
2. Represent text and mathematical expressions as separate typed blocks. Code
   selects block/inline presentation and renders expressions directly, avoiding
   model-authored Markdown dollar delimiters, layout newlines and currency
   ambiguities. The adapter above is a conservative bridge for old string-based
   evidence, not an implementation of that entire future contract.
   JSON syntax alone does not guarantee valid mathematical notation: JSON can
   legally decode `\\frac` written with an insufficiently escaped backslash into
   a form-feed character followed by `rac`. Prefer typed mathematical objects
   (for example, a fraction with numeric numerator and denominator) and let
   application code produce LaTeX. An unconstrained LaTeX string inside otherwise
   valid JSON still leaves part of the representation problem with the model.
3. Keep structural/transport/rendering checks separate from content correctness.
   Wrong arithmetic, tied graph optima, missing correct choices and duplicate
   correct options remain genuine content failures after formatting is fixed.
4. Before any full rerun, run a tokenizer decode smoke test and one complete
   generated exercise per family inside Slurm. Verify the actual output and
   render before spending a full allocation. Preserve generated tokens and
   timing before decoding so future post-generation errors do not erase evidence.

## Checks

```bash
python -m unittest discover -s benchmarks/mathcraft_delivery/tests -v
```

These cover reproduction of the old API failure against the real Mistral
wrapper, corrected Mistral special-token handling, unchanged Qwen leak checks,
backend adapter selection, deterministic layout, expression preservation,
JSON serialization and rejection of ambiguous input. They do not establish
GPU execution or constrained-decoder compatibility.

## Primary references

- Mistral tokenizer API: https://github.com/mistralai/mistral-common/blob/main/src/mistral_common/tokens/tokenizers/mistral.py
- remark-math syntax examples distinguish inline math from block math: https://github.com/remarkjs/remark-math
