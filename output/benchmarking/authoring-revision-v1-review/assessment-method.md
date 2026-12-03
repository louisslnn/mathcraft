# Assessment record and limitations — 2026-12-03

Assessor: Codex assistant, described by the system as based on GPT-6. Exact serving revision, inference sampling and backend settings are not exposed. There is no independent human or Québec teacher assessment. No additional model/API judge job was run.

## Order and instruments actually used

1. Inspected execution metadata and verified all 75 record hashes plus frozen source identities, without printing generated answer/solution fields.
2. Prepared the shuffled 81-row review: 75 primary outputs and six repeated outputs. Read only statements-first.html (including user requests, curriculum excerpts, parent statements and any options embedded in statements).
3. Copied numerical inputs into scripts/assess_authoring_20261203.py and independently computed each statement's answer. Exact fractions, logarithms with adjacent-period evaluation, direct algebra, trigonometry, and exhaustive graph path enumeration are preserved in independent-solutions.json. The 26-vertex sparse graph needed a separate bounded enumerator because the generic helper intentionally rejects more than eight vertices.
4. Sealed these answers using unlock-full before opening full-review.html. The statement-stage-sealed.json hash verifies that the original calculations were not replaced after viewing answers. A later revision-unit finding is recorded in assessments.json, not inserted retroactively into the sealed statement work.
5. Examined canonical answers, options, hints and teaching notes, and checked worked mathematical steps and consistency. Long incomplete drafts were inspected in excerpts sufficient to establish explicit failures; omitted middle passages were never used to justify a mathematical pass. All candidate approvals had their complete available mathematical sections inspected. Results are pointwise judgments, not automatic numeric-answer matching.
6. Compared revision outputs with their actual parent messages, including the third turn of the probability conversation. Recorded final component judgments and correction categories in assessments.json. Assessed the eight authored controls as instrument sanity checks and compared the six repeated rows.
7. Unmasked model/task identities through the report generator only after recording the anonymous judgments. Model-labelled raw exports remain in the repository for reproducibility.

## Exposure and independence

The assistant previously implemented this benchmark, knows its shuffle algorithm, and has access to private maps. Anonymous IDs reduce visible model cues but do not establish a formally blinded independent assessment. The assessor did not consult the model map when assigning judgments. Public convenience extracts statements-public.json and full-public.json contain the review content without generator labels.

AUDIT-036's STATEMENT itself contains draft reasoning, candidate route totals and its claimed optimum. These could not be hidden without changing the model's statement. Its independent-solution record explicitly discloses this contamination and checks the conditional final multigraph numerically; its contradictory full statement is judged C3. This item must not be claimed as an uncontaminated statement-only solve.

Some repeated texts were recognizable. Repeated rows use the same case-specific judgment rationale in one assessment session. The resulting agreement is **within-session bookkeeping/self-consistency**, not independent re-annotation, test–retest reliability, or proof that an LLM evaluator is valid.

The eight control cases and their expected outcomes were authored by this assistant and already known from implementation. Their 8/8 matching focal labels are **known-answer sanity checks**, not blind or held-out evaluator validation. No human agreement or teacher-validity statistic is available. The controls were recorded after the primary statement-solving stage, rather than in the originally proposed separate pre-review context; disclose this protocol deviation. No rubric/prompt tuning or generator reruns followed these checks.

## Interpretation rules actually applied

- All 75 outputs have readable statements and are assessed, even when generation stopped at length/time limits. A stop flag alone is not a mathematics failure. Qwen27 P07 is C1 despite timeout because its mathematics, hint and complete first teaching paragraph are usable after deleting a dangling extra sentence.
- C0/C1 means no substantive correction identified under this diagnostic rubric. It is not observed teacher readiness. C2 includes a wrong key even when the worked calculation is correct; unsupported distractor explanations are substantive teaching corrections. C3 indicates a contradictory/underspecified scenario requiring reconstruction.
- `solution=fail` can mean a stale key conflicting with a correct worked derivation, a false worked claim, changed problem data, or an unjustified exhaustive-search claim. It does not mean every line of the calculation is incorrect. `mathematically_incorrect` in the frozen report is conservatively any failed construction/answer/solution; interpret it as a **mathematical-content inconsistency count**, not pure arithmetic accuracy.
- A correct four-choice set still fails `choices` when the canonical answer key selects another option. Unexpected choices on a non-MCQ task are assessed under request compliance; choices is not_applicable as required by the frozen rubric.
- For graph outputs claiming to list all possible paths, omission of a path is a solution-completeness failure even if the true optimum matches. This conservative rule affects Mistral P10/R07 and Qwen27 P10/R07. A sensitivity view accepting their candidate-only arguments can be reported separately, never replacing original labels.
- A translation may successfully preserve the actual parent exercise while inheriting a wrong answer or an earlier failed numeric revision. These are step-level transformation passes, not fully usable revisions or successful whole chains. Qwen27's translated trigonometry also reconciles the parent's correctly calculated22.3m with its stale22.6m key; this incidental repair is disclosed.
- Relative difficulty is assessed only from requested reasoning and prerequisites. It has not been calibrated with student performance or a teacher. For Mistral's harder fraction request the new measuring-cup detail does not explicitly ask the extra measurement-count question, so a substantive clarification is needed. Alternative judgments are examined in the sensitivity view.
- Curriculum pass means the required mathematics relates to the supplied objective/excerpt. The excerpts do not independently certify all graphical year/pathway markers, broad Québec curriculum coverage, or classroom suitability. No expert grade-alignment claim is made.
- French/English clarity includes teacher-facing self-editing digressions and mixed-language passages, not just vocabulary. A fail is not a claim that the model cannot speak that language generally.

All judgments, repeats and controls are finite assistant diagnostics. One sampled response per task, different family-specific decoding profiles and dependent revisions prevent broad intrinsic-model or statistical superiority claims.
