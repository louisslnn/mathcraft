# Exercise authoring and coherent revision: three-model comparison

**Date:** 3 December 2026. **Purpose:** choose the most promising tested configuration for the next MathCraft iteration. **Assessment:** assistant diagnostics with independent calculations; no human/teacher validation.

**Qwen 27B is the provisional leader in this run, with 7/25 outputs requiring no substantive correction, compared with Mistral 24B at 3/25 and Qwen 9B at 1/25.** This is a comparison of the evaluated settings, prompts and limits. None demonstrated dependable low-correction authoring and revision across the requested capabilities. The result supports prioritizing Qwen 27B for further development, not approving generated exercises for unchecked classroom use.

## Design and completed execution

Each model received the frozen 15 initial authoring requests and ten follow-ups: 75 primary outputs. All model/task identities, raw record hashes, predecode token captures and exact parent conversations were verified. Frozen run protocols match the committed runtime source. The real Mistral tokenizer adapter worked: this campaign contains actual generated text, unlike the earlier Stage C decode failures.

Initial tasks cover the twelve prior topic briefs plus English/French counterparts for proportional reasoning, probability and weighted graphs. Targets span Secondary I–V and CST/TS/SN, four formats, and easy/medium/hard requested difficulty. Initial language allocation is 8 French/7 English; including revisions it is 13 French/12 English per model. Follow-ups test numerical changes, a harder reasoning demand, substantive variation, recontextualization and translation, including a three-turn probability conversation.

Each request supplied an educational objective and a short excerpt checked against the official curriculum PDF. Source content was verified, but these excerpts do not independently certify every graphical year/pathway marker or validate classroom difficulty. The model selected its mathematical structure and values; no solved template, RAG, deterministic constructor, solver feedback, automatic repair or retry was used.

Pinned Qwen 3.5-9B, Qwen 3.5-27B and Mistral-Small-3.2-24B revisions, Transformers/BF16 and family-specific historical sampling profiles were retained. Qwen's formal thinking mode was disabled. Inputs used native complete conversation history; outputs were readable sections with a 2048-token ceiling and cooperative 120-second request limit. The scored phase had a hard 60-minute supervisor deadline per model.

| Model | Usable C0+C1 /25 | Initial /15 | Revisions /10 | C0 | C1 | C2 | C3 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Qwen 9B | 1 | 1 | 0 | 0 | 1 | 21 | 3 |
| Qwen 27B | 7 | 5 | 2 | 5 | 2 | 18 | 0 |
| Mistral 24B | 3 | 3 | 0 | 2 | 1 | 20 | 2 |

C0 means no correction identified; C1 only cosmetic edits; C2 substantive correction; C3 contradictory or underspecified content requiring reconstruction. All 75 were readable enough to assess; no missing outputs or unreviewed primary rows are hidden in these denominators. Ordinal categories are not averaged. These judgments estimate correction burden; no teacher editing time was measured.

## Timing and resource limits

| Model | Loading (min) | Scored wall time (min) | Median request (s) | Normal EOS /25 | Capped outputs |
|---|---:|---:|---:|---:|---:|
| Qwen 9B | 9.07 | 29.08 | 81.57 | 12 | 13 at token ceiling |
| Qwen 27B | 11.95 | 44.14 | 120.04 | 12 | 13 at request time limit |
| Mistral 24B | 8.89 | 8.86 | 15.25 | 25 | 0 |

The combined scored window—from the earliest model's ready time to the last supervisor ending—was 46.13 minutes. All three Slurm parent allocations completed with 0:0 exits. Their recorded allocations were 39:07, 57:07 and 18:27 respectively; the span from the earliest allocation start to the latest end was 57:07. Queue waiting cannot be reconstructed from the supplied accounting because Submit timestamps were not included. Loading and unscored smoke generation are separate from scored time. Assessment duration was not instrumented; this report does not fabricate it.

All 75 requests returned text, but only 49 ended with EOS;26 were resource-capped. `status=ok` means the backend returned a result, not that the exercise was complete or correct. Cooperative request limits may slightly exceed 120 seconds, hence Qwen 27B's120.04-second median. The outer generation deadline was not reached.

Caps are not automatic quality failures. Qwen 27B P07 stopped on time but receives C1: its statement, mathematics, hint and complete first teaching paragraph were usable after deleting a dangling extra sentence. Conversely, all Mistral outputs ended normally, yet 22/25 needed substantive correction. More time is not established as a sufficient fix for the failures.

## What each capability showed

| Capability | Qwen 9B pass/applicable | Qwen 27B | Mistral 24B |
|---|---:|---:|---:|
| Understand and satisfy the educational request | 3/25 | 15/25 | 10/25 |
| Construct a well-defined problem with requested properties | 22/25 | 24/25 | 20/25 |
| Correct and consistent answer plus worked solution | 5/25 | 12/25 | 6/25 |
| Pedagogical content, hint, teaching note and choices | 1/25 | 10/25 | 9/25 |
| Clear requested-language classroom content | 4/25 | 14/25 | 24/25 |
| Requested revision step succeeds | 1/10 | 4/10 | 3/10 |

A capability pass requires all applicable grouped criteria to pass. Bilingual/clarity judgments include intrusive self-editing prose and English teaching notes inside French requests; they are not general language-proficiency scores. Pedagogy is judged from requested reasoning, prerequisites and content, not teacher-calibrated difficulty. Curriculum content fit is recorded per output but does not establish broad alignment.

Step-level revision success is distinct from a usable revision. For example, a model can translate its latest exercise faithfully while preserving an inherited wrong key or an already failed quantity update. Qwen 27B completed one of the nine chains with every initial and subsequent output usable (P13 → R05); the other two models completed none. Qwen 27B's two usable revision outputs were the ratio-representation variant R05 and translated trigonometry R10; the latter also reconciled its parent's stale key with the parent's correctly worked value.

Paired task comparisons by correction category favour Qwen 27B over Qwen 9B9–1 with 15 ties, and over Mistral 7–2 with 16 ties. Mistral beats Qwen 9B5–2 with 18 ties. These are paired descriptive counts, not significance tests: revisions are dependent and the task sample is small and purposive.

## Recurring failures, with reproducible examples

**A correct calculation often coexists with a wrong canonical answer.** Qwen 27B P03 solves its equation asx=4 but leaves ANSWERx=18. Mistral P03 derivesx=1 but printsx=5. Qwen 27B's budget revision R06 correctly finds 51 students and computes 2132.50CAD, yet its key still gives 2107.50CAD. These require substantive correction even when the calculation is recoverable.

**Some solutions change their own problem to fit a preselected answer or option.** Qwen 9B P03 prints an equation yielding 27/5, then changes the right-hand side from 10 to 13 within its solution to make the key 6 valid. Qwen 27B P14 first correctly obtains 3/5, notices it is missing from the choices, then changes the bag contents inside the solution rather than updating the original exercise. No internal redraft is treated as an automatic repair of the canonical statement.

**Probability remained a weak point in every configuration.** None of the 15 primary probability outputs—five per model—passed the complete usability rubric. Failures include missing correct options, equivalent choices, wrong keys, false simplifications and unsupported misconception explanations. In Mistral R02,4/7 and 12/21 are equivalent choices, while the key is 24/49. In Qwen 27B R02 the 3/5 calculation is correct, but the teaching note attributes 8/25 to sampling with replacement; that error actually gives 12/25. Correct probability alone does not validate the MCQ.

**Revision instructions are often lost even when a new calculation is correct.** Qwen 9B R01 should change 3 red/2 blue to 5 red/3 blue, but prints 4 red/2 blue. Qwen 27B R01 leaves 3 red/2 blue unchanged. Mistral R01 should change 2 red/3 blue to 4 red/4 blue, but prints 4 red/3 blue. The last error is particularly revealing: both 4 red/4 blue and 4 red/3 blue give 4/7 for the requested event, so final-answer checking alone cannot detect the failed edit.

**Units and unrelated constraints drift.** Qwen 27B's original French graph uses seconds. The request adds three minutes to its first edge while preserving the rest; instead R08 relabels the entire graph/deadline in minutes and adds 3 to the first weight. Qwen 9B R06 changes the budget despite an instruction to preserve it, then invents a bus count in the solution. Its R09 changes principal, interest rate and threshold instead of only increasing the threshold by 20%.

**Graph answers can overlook explicit edges or fail uniqueness.** Mistral P15 ignores the listed directA-Zedge of 1 hour and declares a long chain optimal. Qwen 27B P15 has two equal 12-second optimal routes despite the unique-optimum requirement. Separate independent enumeration checked every simple route using the statement's edges; model-provided route lists were not treated as certificates.

**Correct mathematics may still violate the brief or teaching purpose.** Qwen 27B P09 correctly solves a quadratic with roots{-3,1/2}, but the request requires two integer roots. Qwen 9B P09 has correct roots but includes a false explanation about the discriminant determining their signs. Mistral's harder fraction version adds a measuring-cup detail without explicitly asking the extra measurement-count question; its supposed new variant mainly substitutes context/numbers into the same missing-value proportion. Qwen 27B P12 gives a French exercise with an English teacher note.

Some issues are presentation-only. They are not confused with incorrect mathematics. Mistral P12's actual positive coefficients make its calculation valid, but the short answer needs the stated radians and the general hint benefits from an absolute value. This is C1 rather than C2.

## Framework application and evaluator limits

The design follows the concept-to-observation separation in [Wallach et al.'s measurement framework](https://arxiv.org/abs/2411.10939): useful authoring/revision is the broad construct; the six capabilities define what is meant; statement solving, criteria and correction categories are instruments; individual observations are retained. Assistant-estimated correction burden is an unvalidated proxy for actual teacher effort.

The five [ECBD modules](https://aclanthology.org/2024.acl-long.861/) are documented in the frozen campaign README: capability, content, adaptation, assembly and evidence. All planned outputs were assessed, with fixed follow-ups and no quality-based sample selection. Raw outputs, exact settings, parent conversations and evidence-bearing judgments are preserved.

[LLJ Cards](https://arxiv.org/abs/2609.24516) applies because this assistant is an LLM evaluator. The record documents context, criteria, prototyping, pipeline and evaluation. It also discloses what the original plan did not achieve: there was no independent assessor or teacher; the assistant implemented the instrument; controls were authored/known, not held out; recognizable repeats were assessed in one session; one statement itself exposed draft calculations. See `../authoring-revision-v1-review/assessment-method.md` for the actual procedure.

All eight authored control focal labels matched their known expected outcomes, and all six repeat checks match. These are sanity/bookkeeping results, **not evaluator-validity or independent reliability estimates**. Their rows do not enter the 75-output denominators. The original statement-only calculations were sealed before full answer review, with the contaminated statement explicitly flagged. No ratings are attributed to a human reviewer.

## Sensitivity and decision

Several judgments deserve an explicit alternative reading. Under the frozen strict rubric, a worked solution claiming an exhaustive path list fails when it omits a path, even if its optimum is correct. If those four graph outputs are accepted as adequate candidate comparisons instead, usable counts becomeQwen 27B=9,Mistral=5,Qwen 9B=1. Additionally accepting Mistral's unstated student domain and implicit measuring-cup extension makesMistral=7. Disallowing Qwen 27B's incidental key repair during translation makes its original count 6. Applying these displayed alternatives together consistently givesQwen 27B=8,Mistral=7,Qwen 9B=1.

These are illustrative sensitivity scenarios, not newly scored observations, confidence intervals or preregistered tests. They leave Qwen 27B ahead but can narrow its lead substantially. Real teachers could reasonably judge some pedagogical/correction-burden items differently. One seed, sparse coverage, different family-specific sampling and resource censoring mean that this study cannot establish intrinsic model superiority or general classroom readiness.

**Decision:** prioritize Qwen 27B for the next iteration if one model must be chosen from these tested configurations. Retain Mistral as a faster comparison candidate. Do not present the selected model as already meeting the project requirements. The most valuable next changes are to prevent contradictory labelled keys/solutions, require genuine count/constraint propagation, and demand verifiable misconception-based distractors. Keep the model responsible for constructing the mathematical exercise; deterministic tools can verify/reject supported claims and application code can package content. Any repair loop, prompt revision or different resource limit needs a separately versioned evaluation before claiming improvement. No additional generation was run for this assessment.

## Reproduction and evidence

- `comparison.json`: frozen-report aggregates, all 81 assessment rows, sealed statement calculations, six repeat checks and eight known controls.
- `per-output.csv`: one row per 75 primary outputs with criteria, correction evidence and independent answer.
- `supplementary.json`: verified hashes/conversations/token captures, execution timings and sensitivity scenarios.
- `../authoring-revision-v1-review/`: statement-first/full review materials, sealed calculations, judgments and exposure record. Private maps are now included for auditability after assessment; they were not used to assign model-specific scores.
- `../../../Benchmarking open weight models/benchmark-authoring-revision-v1/downloaded/`: unchanged raw exports, predecode tokens, logs, job ledger and accounting.

Run from the repository root:

```bash
python3 -m benchmarks.mathcraft_authoring report --audit output/benchmarking/authoring-revision-v1-review --assessments output/benchmarking/authoring-revision-v1-review/assessments.json --control-assessments output/benchmarking/authoring-revision-v1-controls/control-assessments.json --output /tmp/mathcraft-authoring-recomputed
python3 -m scripts.build_authoring_findings
```

The first command requires a fresh output directory and regenerates the original aggregate report without inference. The second verifies the saved real runs/assessments and regenerates supplemental JSON/CSV. Do not rerun scored generation or overwrite the sealed statement-only assessment. Earlier campaign evidence and scores are preserved.
