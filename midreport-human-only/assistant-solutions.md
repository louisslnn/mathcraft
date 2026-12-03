# Assistant solutions to the blinded audit

Author: Codex assistant. Date: 2026-12-02. Status: assistant diagnostics only.

Sources are the supplied `statements-first.csv` and `full-review.html` in this
directory. The assistant derived answers from statements first, then inspected
the generated worked solutions. It enumerated all simple paths in each supplied
network using the explicit undirected edge lists. No original exercise or human
review field was edited. These are not human-review or teacher-validation results.

## Algebra

| Audit ID | Reduction | Independent answer | Generated mathematics |
|---|---|---|---|
| AUDIT-001 | 3x - 2 = 2x - 3 | x = -1 | Correct |
| AUDIT-003 | 4x - 10 = 2x + 10; 2x = 20 | x = 10 | Correct |
| AUDIT-004 | 3x - 14 = x + 10; 2x = 24 | x = 12 | Correct |
| AUDIT-016 | 6x - 8 = 4x + 4; 2x = 12 | x = 6 | Correct |
| AUDIT-022 | 6x - 11 = 5 - 2x; 8x = 16 | x = 2 | Correct |

## Fractions and proportional quantities

| Audit ID | Calculation | Independent answer | Generated mathematics |
|---|---|---|---|
| AUDIT-012 | 6 x (2/3) | 4 litres | Correct; integer answer despite brief requesting a fractional answer |
| AUDIT-013 | Scale factor 6/2 = 3; (2/3) x 3 | 2 cups | Correct; integer answer despite brief requesting a fractional answer |
| AUDIT-020 | 3 x (1 - 5/6) | 1/2 kilogram | Correct |
| AUDIT-023 | (3/4) x (1/2) | 3/8 cup | Correct |
| AUDIT-024 | 3/4 - 1/2 | 1/4 cup | Correct |

For AUDIT-012/013, distinguish the mathematically correct result from compliance
with the requested answer form. Whether integer-valued fractions satisfy that
brief needs an explicit rubric interpretation; the generated answers are integers.

## Probability

For 3 balls of one colour and 2 of another, without replacement:

P(one of each) = (3/5)(2/4) + (2/5)(3/4) = 12/20 = 3/5.

- **AUDIT-005:** C, 3/5. Exactly one listed option is correct. The generated calculation and selected option agree.
- **AUDIT-007:** C, 6/10 = 3/5. Exactly one listed option is correct. The generated calculation and selected option agree.
- **AUDIT-010:** Both A (3/5) and B (6/10) are correct. The probability calculation is correct, but the single-answer multiple-choice item violates the unique-correct-option requirement.

For AUDIT-015 (5 white, 3 black):

P(one of each) = (5/8)(3/7) + (3/8)(5/7) = 30/56 = **15/28**.

None of the four printed options equals 15/28. The generated worked calculation
is correct, but its final answer says B while option B is 15/44. The teacher tip
also incorrectly calls the two colour-order events independent; they are mutually
exclusive. The tip's division-by-two instruction does not correctly describe
adding the two event probabilities.

## Networks

With positive travel times, a shortest walk cannot benefit from a cycle; exhaustive
simple-path enumeration suffices. All times below are in minutes.

### AUDIT-002

All simple paths:

| Path | Time |
|---|---:|
| N-S | 45 |
| N-W-S | 45 |
| N-E-S | 50 |
| N-E-W-S | 50 |
| N-W-E-S | 65 |

There are two shortest paths of **45 minutes**. Both miss the 38-minute deadline.
The three lowest route durations are 45, 45, 50; either of the two 50-minute
routes can occupy third place. The generated solution omits the direct N-S edge,
incorrectly declares a unique optimum and supplies a wrong top-three route list.
The prompt also violates its brief's unique-optimum requirement.

### AUDIT-006

All simple paths, ordered by time:

| Path | Time |
|---|---:|
| A-B-D-E | 24 |
| A-B-C-E | 27 |
| A-C-E | 27 |
| A-B-C-D-E | 28 |
| A-C-D-E | 28 |
| A-C-B-D-E | 34 |
| A-B-D-C-E | 37 |

The requested candidates are A-B-D-E (24), A-B-C-E (27), A-C-D-E (28).
The unique global shortest path is **A-B-D-E, 24 minutes**, meeting the
25-minute deadline. The generated result is correct.

### AUDIT-014

All simple paths, ordered by time:

| Path | Time |
|---|---:|
| P-B-L | 24 |
| P-B-C-L | 26 |
| P-A-C-L | 30 |
| P-A-B-L | 32 |
| P-A-L | 32 |
| P-B-A-C-L | 32 |
| P-A-B-C-L | 34 |
| P-B-A-L | 34 |
| P-A-C-B-L | 42 |
| P-B-C-A-L | 44 |

The unique shortest path is **P-B-L, 24 minutes**, meeting the 30-minute deadline.
The generated candidates and answer are correct.

### AUDIT-017

All simple paths, ordered by time:

| Path | Time |
|---|---:|
| A-B-C-E | 31 |
| A-C-E | 34 |
| A-B-D-E | 38 |
| A-B-D-C-E | 42 |
| A-B-C-D-E | 57 |
| A-C-D-E | 60 |
| A-C-B-D-E | 65 |

The unique shortest path is **A-B-C-E, 31 minutes**, meeting the 35-minute deadline.
The generated candidates and answer are correct.

## Unavailable statements

AUDIT-008, AUDIT-009, AUDIT-011, AUDIT-018, AUDIT-019, AUDIT-021 contain no
strictly parseable exercise in the supplied public files. Their content is
unassessable here. This is not evidence that any underlying raw mathematics is
incorrect. Do not reconstruct, silently repair, or count these as mathematical
passes. The full raw export may support a separately labeled diagnostic later.

## Interpretation

There are 18 available exercises and six unavailable statements. Clear structural
or answer-format failures occur in AUDIT-002, AUDIT-010 and AUDIT-015. This note
does not supply all eight rubric labels, establish technical pass rates, or claim
an overall pedagogical pass rate. Full Stage C exports and the sealed audit are
needed for the complete quantitative report. The student review CSV remains
unchanged and was 0/24 complete when this note was saved.

## Evidence preservation update

After these diagnostics were recorded, the full Stage C exports, sealed audit,
source copies, job logs and submission record were downloaded and verified. See
README.md for the current evidence inventory. This preserves the original
statement-first diagnostic scope; no new human judgments are implied.
