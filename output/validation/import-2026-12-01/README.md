# Import validation - 1 December 2026

Executed locally on macOS with Python 3.12, without cluster access, downloaded
model weights, or external inference calls. The three test logs and the local
Python environment are included here. This environment is separate from the
historical Narval environments recorded in each evidence export.

| Suite | Tests | Passed | Skipped | Failures / errors |
| --- | ---: | ---: | ---: | ---: |
| v1 | 24 | 22 | 2 | 0 |
| v2 | 13 | 12 | 1 | 0 |
| v3 | 38 | 37 | 1 | 0 |
| Total | 75 | 71 | 4 | 0 |

Skipped checks require pinned local tokenizer/configuration files. CPU smoke
tests using tiny randomly initialized models passed. Long unit-test wall times
in the logs include stalled iCloud placeholder reads and are unrelated to model
generation latency.

Additional checks passed:

- 135 preserved/generated artifact checksums, nine evidence bundles with 225
  first attempts, four transfer-package checksums and 2,572 package-member hashes.
- Pilot evidence identities, shared prompts, review hashes, and Slurm accounting
  verified by `output/benchmarking/support/comparison_data.py`.
- v2 PDF embedded evidence compared byte-for-byte with `evidence/v2/`.
- Actual React Markdown / remark-math / rehype-katex rendering of a valid linear
  equation; recorded renderer versions: React/React DOM 19.2.8, React Markdown
  10.1.0, remark-math 6.0.0, rehype-katex 7.0.1, top-level KaTeX 0.18.1 and
  rehype-katex's nested KaTeX 0.16.47; Node 22.14.0.
- Original PDFs and the generated two-page observational report visually checked;
  the latter also checked for text outside page boundaries.
- Credential-pattern scan across imported text and all transfer-package members.

The updated observational report analyzes the two supplied Stage A exports. It
does not introduce new inference, independent teacher ratings, confirmation runs,
or a production model recommendation. Original exports and historical reports
remain unchanged, including raw whitespace and line endings.
