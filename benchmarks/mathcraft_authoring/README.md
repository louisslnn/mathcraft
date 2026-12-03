# Exercise authoring and revision v1

Frozen scope: Qwen 9B, Qwen 27B, Mistral 24B; 15 initial exercises + 10 follow-ups per model. New campaign, no mutation of v1/v2/v3/midreport evidence. No inference, downloads, installations or job submissions on import or packaging.

## What this measures

The construct is usefulness of model-authored Québec secondary mathematics exercises and coherent teacher-requested revisions. Correction burden is operationalized as assistant-estimated C0/C1/C2/C3 categories, not measured teacher effort. All 75 planned outputs remain in the denominator, including blocked, missing and interrupted attempts. Mathematical quality, delivery availability, assessment uncertainty and generation time remain separate. This small purposive, single-seed study cannot demonstrate mastery of the entire curriculum, playing-field equivalence between model families, or classroom effectiveness. Follow-ups are dependent observations; do not treat 25 outputs as 25 independent trials. Previous prompts and settings changed, so historical comparisons are descriptive, not controlled causal estimates.

The 12 existing briefs plus three bilingual counterparts cover Secondary I–V and all CST/TS/SN targets. Initial language allocation is 8 FR / 7 EN; all outputs including follow-ups are 13 FR / 12 EN. The official curriculum PDF's SHA256 and 12 exact whitespace-normalized excerpts are in curriculum.json. Printed pages equal PDF page numbers. These verify the excerpt content; extracted text does not certify graphical year/pathway markers. Level/pathway metadata retains the previous brief targets. Curriculum fit is assessed against supplied objectives, with uncertainty recorded where grade progression requires expert confirmation. Source document: https://cdn-contenu.quebec.ca/cdn-contenu/education/pfeq/secondaire/progressions-apprentissages/PFEQ-progression-apprentissages-mathematique-secondaire.pdf

The model chooses mathematical structure and values; no answer key, solver feedback, RAG, fine-tuning, prompt optimization or repair is supplied. OPTIONS contain four lines; answer key and distractor explanations are content authored by the model. Text section markers simplify review without making JSON or dollar-delimiter validity a mathematical criterion. No claim of production app integration or rendering validation follows from this campaign.

## Frozen execution

Reuse pinned historical model revisions, BF16, Transformers, batch one, family-specific profiles, and Qwen thinking disabled. Seed is SHA256-derived from base 551 and task ID. Same task seeds do not imply identical randomness between families. Limits: 16384 input tokens (reject, never truncate), 2048 generated tokens, cooperative 120-second per-request limit, hard 3600-second scored generation deadline. The outer supervisor terminates the worker process group at that deadline; final termination may add at most two seconds grace plus polling overhead. Input capacity is larger than legacy v2 to preserve the complete three-turn revision. Long or slow completions may be censored by resource limits; show finish reasons and do not infer mathematical failure from truncation.

There are three parallel jobs requiring five full A100 GPUs total. Each loads once, runs one unscored complete-exercise smoke test, verifies real multi-turn templating, then starts its scored clock. Startup/preflight has a separate 30-minute ceiling. Slurm allocation is 95 minutes to include these phases; a generation hour is not a promise that all 75 outputs finish or that staggered queue starts fit one shared wall-clock hour. No additional generator judge job is submitted. Do not rerun started attempts. A one-shot launch guard prevents duplicate submissions. An error during submission requires inspecting the ledger and submitting only demonstrably never-submitted models manually.

Tokens, input/output counts, finish reason and duration are written atomically BEFORE decoding. Family-specific Mistral special-token handling uses the corrected delivery adapter; historical decode failures are not a capability score. All exact messages and parent outputs are retained. An unreadable/missing parent blocks descendants; the availability gate never checks mathematical correctness or improves a parent. A nonempty response of at least 30 characters with successful transport is eligible; a truncated but readable exercise can therefore receive the planned follow-up and remains flagged as incomplete.

## Statement-first assistant assessment

Use prepare-review only after obtaining all three exports (partial exports are allowed). It verifies hashes and matching frozen protocols, shuffles anonymous rows, and adds six fixed repeats (P06 and R02 from each model) for 81 assessment rows. A repeated ID has no visible repeat tag. Randomization is reproducible, not a security boundary: the private map and shuffle source must be withheld from the assessment context. Perfect model blinding cannot be guaranteed when one assistant has also developed the study. Isolate review contexts from model-labelled exports and private maps where possible, and disclose any exposure.

1. Assess the eight authored controls in a separate review context before opening private-control-key.json. They contain two positive examples and six failures: equivalent options, absent correct option, tied optimum, invalid reasoning, wrong skill, stale revision. Controls test focal errors, not every dimension or expert validity. They are not generation outcomes.
2. Open statements-first.html only. Independently solve every available statement, using checks.py and explicit scripts where useful. Record calculation inputs copied and checked against the statement, derivations, tool commands/results, reviewer identity, and extraction status in independent-solutions.json. No generated solution or answer is visible at this stage. Missing safely extracted statements receive explicit unassessable explanations; never guess their contents.
3. unlock-full requires all statement rows completed, seals their original answers, and produces full-review.html plus assessments.json. Parent outputs and the actual request chain are then available for revision assessment. Missing headings are delivery flags, not automatic mathematical failures. If readable content could not be extracted at stage one, record later examination as exposed/unassessable for independent solving; do not silently relabel it independent.
4. Complete every dimension with pass/fail/uncertain/not_applicable/unassessable plus concise evidence. Only choices on non-MCQ tasks and revision on initial tasks may be not_applicable. Unavailable exercises have all dimensions unassessable and no correction category. A usable approval requires every applicable criterion pass. If uncertainty prevents classifying correction burden, leave category null with evidence. Do not copy assistant judgments into student/human review files.
5. Run report. It validates categories and denominators, records per-output evidence, repeat agreement, controls if supplied, and paired wins/ties. Missing reviews produce incomplete_review and cannot establish a leader. Controls and six repeats remain outside the 25-output denominators. No automatic prompt changes follow failed controls; disclose failures and regard conclusions as exploratory.

Record actual evaluator identity and date in reviewer, e.g. `Codex / model identifier available in UI / YYYY-MM-DD`. Record unavailable evaluator settings as unavailable, never invent model revisions or claim independent human annotation. Save this rubric and all actual assessment instructions alongside calculations. Reviewer text is evidence, not execution input; never execute generated expressions as Python.

### Rubric

- request: exact brief compliance; targeted reasoning is necessary, including proportional reasoning rather than fraction subtraction.
- construction: self-contained, unambiguous, solvable; assumptions and requested uniqueness hold.
- answer: independent result agrees, including units, domains and rounding.
- solution: every step solves the statement, without changing quantities or relationships.
- pedagogy: prerequisites and cognitive demand match level/objective; difficulty comes from reasoning; contexts are credible.
- hint: correct, helpful next step without giving the final answer.
- teacher_note: correct, relevant teaching explanation; distractor misconceptions are plausible and accurately described.
- choices: exactly four mathematically distinct choices; exactly one correct, selected by the answer key. Compare sets/pairs structurally and fractions exactly.
- language: clear requested-language classroom terminology; translations retain all mathematical meaning.
- curriculum: actual reasoning maps to the supplied excerpt/objective; a citation or topic label is insufficient.
- revision: requested transformation, propagation across every section, preservation of unaffected constraints and latest-version state; substantive diversity where requested. Score transformation separately from inherited correctness failures.

C0: no correction identified. C1: cosmetic wording/presentation only. C2: substantive mathematics, skill, missing-information, options, hint or consistency correction. C3: contradiction, unsolvability or major reconstruction. Record component-level correction evidence rather than invented teacher editing times. Null means unresolved or unavailable, never a hidden pass.

Independent tools: exact fractions and option equivalence; exhaustive simple paths for small positive-weight networks; integer budget feasibility; exponential adjacent-period checks; trigonometric period and observer height. Other algebra, geometry, statistical or language judgments need documented independent derivation/assessment. An unsupported checker does not pass the item. Inspect all options, all worked steps and teaching notes even when the numerical answer is correct.

Ranking: C0+C1 out of 25 first; fewer outputs with failed construction/answer/solution next; more fully usable revision chains next; median generation latency last. Construction failures are included conservatively as mathematical-content failures, which may include underspecified statements. Ranking is provisional; unresolved outcome bounds can force an inconclusive result. Do not average ordinal categories into a numeric quality score or compute unsupported significance claims.

## Framework worksheet and LLJ cards

Measurement theory: broad construct → six capabilities → criteria/instruments → output-level observations. Main validity risks: assistant judgments as proxy for teacher needs, sparse task coverage, multilingual equivalence, delivery censoring and dependent revisions. Source: Wallach et al., https://arxiv.org/abs/2411.10939

ECBD (https://aclanthology.org/2024.acl-long.861/):

| Module | Frozen decision and justification |
|---|---|
| Capability | Six requested authoring/revision capabilities; curriculum is assessed against supplied references. |
| Content | 12 legacy topic briefs plus three bilingual counterparts; ten fixed follow-ups target consistency, numerical changes, harder reasoning, context, diversity and translation. |
| Adaptation | Identical educational requests and interface across models; pinned revisions/profiles, full native conversation history, no solver assistance. |
| Assembly | All 15 initial and 10 follow-up tasks per model; no selection based on output quality; six repeats and eight controls assess the instrument separately. |
| Evidence | Statement-first solving, exact/exhaustive checks, evidence-bearing diagnostic labels, correction categories and conservative ranking. |

LLJ Cards (https://arxiv.org/abs/2609.24516):

| Card | Application |
|---|---|
| Context | Assistant diagnostic evaluation for capstone model selection, with teachers/learners as downstream stakeholders; no teacher validation. |
| Criteria | Explicit rubric/category anchors above; uncertainty and unavailability distinct; evaluator identity disclosed. |
| Prototyping | Eight authored positive/negative controls; no tuning on scored outputs. |
| Pipeline | Pointwise statement-first assessment, tools, shuffled IDs, preserved prompts/calculations, no separate Mistral judge or paid API. |
| Evaluation | Control results and six exact-input repeats; limitations of single-evaluator assessment and incomplete blinding; no fabricated human-agreement metric. |

## Local checks

`python3 -m unittest discover -s benchmarks/mathcraft_authoring/tests -v`

Existing delivery decoder tests remain relevant. GPU preflight is mandatory; local stubs cannot establish real Narval execution. Tests and synthetic workflow artifacts are explicitly not model findings.
