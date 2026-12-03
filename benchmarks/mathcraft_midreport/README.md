# Mid-project pilot: content-only generation and evaluator audit

> Current scope (2026-12-02): the user dropped the optional LLM judge.
> Generation jobs were reported finished, and the blinded review files were
> downloaded. Use [the current human-only workflow](../../midreport-human-only/README.md).
> Judge-related sections below document the original design; do not submit
> a judge job. The already transferred archive remains unchanged.

Research question: does application-owned metadata and packaging improve usable exercise generation, and how reliably can an LLM judge assess the content?

This module adds a separate campaign and does not modify the v1/v2/v3 protocols, baselines, sampling, renderer or teacher workflow. No code connects to Narval, submits jobs on import, downloads weights, installs dependencies or deploys a model. Use RUN_COMMANDS.md for manual execution. Work only in `$SCRATCH/mathcraft/midreport-20261202`; do not edit package source during a campaign.

## Measurement definitions

The background concept is usefulness of bilingual Québec secondary mathematics exercises for teacher-assisted preparation. Operationally, content must be self-contained and solvable, correct in its answer and every worked step, have a helpful non-revealing hint and relevant teacher tip, use the requested language, satisfy the explicit brief, and have exactly one correct choice when applicable. The eight dimension definitions are frozen in protocol.py and used by both student and judge instructions.

Instruments: strict deterministic parsing/assembly; actual React Markdown/KaTeX rendering; restricted independent equation checker; blinded student review; experimental Mistral judge. Observations: per-dimension labels, technical pass, independent-check status, runtime/tokens and allocation. `unsupported`, `uncertain`, missing and `unassessable` are never passes. A combined pass requires technical pass, all applicable student content dimensions passing, and no independently detected mathematical failure. Technical failures remain in the denominator. Latency is descriptive only.

## ECBD worksheet

| Element | Decision and justification | Evidence and limits |
|---|---|---|
| Intended use | Compare generation configurations to guide the next capstone iteration, for the project team/report reader. | Single-seed pilot; not deployment approval. |
| Capability | Construct a complete mathematically valid exercise satisfying an explicit bilingual brief. | Eight explicit dimensions; student judgment is fallible and not teacher validation. |
| Content | Existing 12 bilingual briefs, 24 curriculum requests and one separate injection probe per model. | Existing curriculum references retained; no new claim of comprehensive alignment. |
| Adaptation | Pinned revisions, same BF16, engine, sampling, limits, request seeds; content-only responsibility boundary changes. | Qwen compared to non-thinking A; Mistral to v2 raw plus separately reported outer-fence view. |
| Assembly (benchmark selection) | All 24 requests for technical outcomes; four predetermined request IDs for content audit, across three models/two conditions. | Four formats and two languages, intentionally selected rather than representative. Distinct from output assembly. |
| Evidence extraction | Strict parsing/rendering, restricted equation check, statement-first student solving, independent judge labels with justifications. | JSON validity does not establish mathematics; unsupported checker results remain unsupported. |
| Evidence accumulation | Counts and denominators by model/condition/dimension, paired human/judge agreement, confusion counts, repeats, controls. | Small sample; no significance or general learning-outcome claim. |

## Five LLJ Cards

**Context.** Academic capstone pilot, not a production evaluator. Cases are generated exercises in French and English; stakeholders include student developers, report readers, teachers and eventual learners. Student reviewers bring engineering/mathematical training, not established Québec teaching expertise. Record actual reviewer identity and date. A false approval could mislead model selection or admit a mathematically incorrect exercise.

**Evaluation criteria.** Use the eight frozen definitions in protocol.py. Labels are pass/fail/uncertain; multiple_choice is not_applicable only outside that format. Explicit brief compliance is measured; educational effectiveness, classroom difficulty calibration and broad curriculum alignment are not validated. Student judgments are comparison references, not infallible gold labels.

**Prototyping.** Eight authored bilingual controls: correct answers, wrong answers, invalid worked reasoning, and equivalent correct options. Control labels are authored expectations and must be disclosed, not included as generation outcomes. Inspect results without adjusting the frozen rubric/prompts on this audit. Future prompt changes require a separately versioned study and fresh held-out evaluation. The fixed audit plus controls covers common errors; it is not comprehensive judge validation.

**Pipeline.** Pointwise Mistral Small 3.2 24B, exact repository/revision in pilot-protocol.json. Greedy decoding, BF16, Transformers, 2 A100s; 8192 input tokens (reject, never truncate), 2048 new tokens and soft 90-second generation ceiling, hard 60-minute allocation. No external API. System prompt, rubric, settings, source hashes, environment, starts and raw responses are preserved. The model gets only exercise, language, format and requirements. Output parsing rejects extra/duplicate keys, invalid dimensions, missing evidence, nonfinite values and incomplete completions. No repairs or retries. Up to 24 primary judgments, 12 exact-input repeats and 8 controls; unparseable exercises are logged as unassessable and not sent. Mistral also judges Mistral output; results are disaggregated by self/cross-family without claiming this isolates bias.

**Evaluation.** Report successful/missing/failed judge requests; content dimension scores and uncertainty; raw label agreement excluding not-applicable dimensions; human-label -> judge-label confusion counts; false approvals as judge=pass with student!=pass, divided by student nonpasses; output-level false approvals; repeat-label agreement; control expected/observed labels. Disaggregate by language and generator family. No validated-judge threshold is inferred from this small pilot. Greedy repeats measure execution consistency, not robustness to prompt changes. Deduplicate parent Slurm allocations; disclose missing accounting instead of treating it as zero. Reassess before a different domain, prompt, language distribution or model revision.

## Student procedure

Share only statements-first.csv, full-review.html and student-review.csv with reviewers. Keep audit.json, sources/, control-key.json, private-key.json, technical.json and judge outputs private during review. First solve all statements and record independent_answer without opening full-review.html. Then inspect full outputs and complete all eight labels, reviewer identity and brief evidence; keep reviewer_role=student. For absent parseable content, use unassessable for every dimension and explain why; do not infer a mathematical failure from broken JSON. `reviewed=no` is an explicit unfinished review.

The HTML displays escaped Markdown/LaTeX source for transparent content inspection. Actual application rendering is checked separately by the preserved renderer; this HTML is not a screenshot of the teacher UI. One designated student reviewer completes each row; teammates can split rows. Do not overwrite judgments with LLM answers. If multiple independent human opinions are desired, preserve separate CSVs and adjudicate transparently outside this bounded pilot.

## Time and failures

Target 30–45 minutes setup/checks, <=90 minutes generation in parallel, <=60 minutes judging alongside approximately 60–90 minutes human audit, then analysis, within four hours excluding queue waits. This is a target, not a completion guarantee. All three parallel generator jobs require five GPUs total. Per-request generation caps remain the historical 900 seconds; timeout/truncation remains a first-attempt failure. A job allocation may end first. Never resubmit to retry a started request or extend this pilot beyond the budget automatically. `collect` snapshots partial raw records and prevents preparation of a falsely completed audit. Preserve result directories/logs and mark incomplete coverage in the report. Allocation ceilings do not enforce the human experiment's four-hour clock: the operator stops at that deadline.

## Sources

- Wallach et al., Evaluating Generative AI Systems is a Social Science Measurement Challenge: https://arxiv.org/abs/2411.10939
- Liu et al., ECBD: Evidence-Centered Benchmark Design for NLP: https://aclanthology.org/2024.acl-long.861/
- Chehbouni et al., LLJ Cards: Best practices for the Use of LLMs as Judges: https://arxiv.org/abs/2609.24516
