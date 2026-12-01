# MathCraft generation benchmark v2

This is a three-model, teacher-facing generation pilot: Qwen3.5-9B,
Qwen3.5-27B and Mistral Small 3.2 24B, at the original pinned revisions.
Each receives 24 bilingual curriculum requests plus one French robustness
probe, once. The separate 400-question solver diagnostic is not run.

The required full question schema keeps prompt, solution, answer, hint first,
then teacherTip, format, topic, subtopic, prepLevel, difficulty and
verification_expression. LaTeX and correct JSON escaping remain mandatory.
Display math blocks use separate lines to work with the application's
React Markdown, remark-math and rehype-katex renderer.

Qwen uses thinking mode, temperature 1.0, top_p 0.95, top_k 20 and a custom
generated-token presence penalty of 1.5. Mistral uses standard instruct mode,
temperature 0.15, top_p 1.0 and no top-k or presence filtering. Both use
sampling, repetition_penalty 1.0, BF16, batch one, a 4096-token input ceiling,
8192 generated tokens maximum and 900 seconds per request. A ceiling or
timeout is reported as incomplete, with no automatic retry.

These are developer-recommended starting profiles for practical deployment
comparison, not experimentally proven optima. Changes in both prompt and
inference prevent attributing v1-to-v2 changes to one factor. One sample
per brief is a small pilot, not a stable accuracy estimate.

The source lives alongside the frozen benchmarks/mathcraft implementation
and inherits its working model loader without changing it. V2 records a
fingerprint covering its implementation plus inherited runtime sources,
exact prompts, profiles, fixed per-case seeds, revisions and software lock.
Per-case seeds derive from SHA256 of "551:CASE_ID"; all attempts save the
effective seed. Bitwise reproducibility across different hardware/library
versions is not guaranteed.

Runtime only occurs in Slurm. Tokenization is checked inside the same job
before loading weights. Existing full A100 allocations, staged weights and
the Alliance Python environment are reused. The launcher installs nothing,
downloads nothing and never requests a shared SSH connection.

Evidence retains raw text and generated token IDs. For Qwen the final
candidate is decoded only after the official </think> token. If the token
is absent, extraction fails explicitly. No fences, JSON defects, conflicting
answers or incomplete fields are repaired. All recorded first attempts,
including errors, are retained on resume.

Automatic validation checks JSON, metadata, field order, completion and
LaTeX syntax. It does not establish mathematics or useful pedagogy.
Local review prepares blinded worksheets and uses the existing frontend
Markdown/KaTeX stack to flag render failures and produce an HTML preview.
Reviewers derive the answer from the statement before opening the full
response. The generated verification expression is not independent proof.
Keep assistant and teacher judgments distinct. Curriculum counts use 24;
the separate robustness result uses one.

Read RUN_COMMANDS.txt for upload, launch, status, export and download steps.
Local tests use mocks and tiny CPU models only and do not prove that the
new v2 campaign has executed successfully on Narval.
