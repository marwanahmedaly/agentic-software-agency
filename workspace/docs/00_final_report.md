# minisql – Final report

## Summary
`minisql` is an in-memory SQL engine in pure Python (stdlib only) at `workspace/src/minisql/`. It exports `Database`, `SQLError` and `Result`. The pipeline ran in order: requirements, design, parser with black-box tests, engine, CI, adversarial review, one fix round, README, final CI.

## Test results (copied from the latest docs/ci_report.md)
- The suite ran 327 tests: 327 passed, 0 failed, 0 errors, 0 skipped.
- The brief's exact command, `cd workspace && PYTHONPATH=src python -m unittest discover -s tests`, printed `Ran 327 tests` and `OK`.
- Performance tests, measured wall time against the brief's bars:

| Test | Time | Bar |
|---|---|---|
| 5,000-row WHERE scan | 0.134 s | 2 s |
| 5,000-row GROUP BY | 0.125 s | 2 s |
| 1,000 x 1,000 equality join | 0.034 s | 10 s |

- All 6 Python blocks in README.md (4) and docs/06_usage.md (2) were executed and exited 0.
- A search of `src/` and `tests/` for the forbidden module name found no hits. `src/` imports only stdlib modules.
- The only workspace hits are in docs prose. These are the client brief, requirements, design, review and CI report, where they state the constraint.

## Review (docs/05_review.md) and fixes
- The review found 0 BLOCKER and 1 MAJOR.
- **F1 (MAJOR): valid SQL rejected at modest nesting.**
  - Fixed. The parser is now iterative, with `MAX_NEST=400` and `MAX_EXPR_DEPTH=1100`.
  - The engine's `compile_expr` and `node_key` were made iterative.
  - Tests ROB_16 to ROB_22 cover this and pass.
- **F3 (MINOR): reserved words.** The words `cross`, `right`, `full`, `natural` and `using` are usable as identifiers again.
- **F2 (MINOR): hash-join and nested-loop paths disagreed on type errors in the residual ON condition.**
  - Partially fixed with a sampled probe.
  - The engine-engineer reports that a residual mixing columns from both sides can still miss an error on an untested pair.
- **F4 (MINOR): not fixed.** Non-equality joins are O(n*m); about 44 s was measured for 5,000 x 5,000 rows. The brief only sets a bar for equality joins.
- **Test-quality findings T1 to T3.** QA added tests and relaxed assertions the brief doesn't state. A mutation re-check was not possible.

## Gaps and doubts
- The review was not re-run after the fix round, so I have no independent confirmation that F1 and F2 are closed beyond the tests and the engineers' own checks.
- Mutation testing was never run. The review's hand-made mutants showed that the suite did not fully kill the NULL join-key skip in the hash path. QA added NULL-key join tests but could not re-run those mutants.
- A 1000-term OR chain over 5,000 rows took 6.8 s. This is correct but slow, and the brief sets no bar for it.
- `docs/02_design.md` still lists the old nesting limits (40 and 200) and the old reserved-word list, so it is stale.
- Review suspicions S1 and S2 were not re-checked. `SELECT (id)` is named `id`, not `(id)`, and a column name derived from source text that spans a `--` comment includes the comment. Both are documented as quirks in the README.
- Only Python 3.13.1 was tested.
- `make test`, `-W error` and `-X dev` were not run.

## Open BLOCKER/MAJOR
None open per the last review. See the re-verification gap above.

CLAIMS
tests_passed: 327
tests_failed: 0
tests_errors: 0
all_requirements_met: no
known_gaps: review not re-run after fixes; hash-join residual type-error check is sampled only (F2 partial); non-equi joins O(n*m) (F4); mutation testing not run and some NULL-key hash-join mutants possibly unkilled; very long OR chains over large tables slow (6.8s for 1000 terms x 5000 rows); design doc stale on nesting limits; column naming quirks for parenthesised columns and comments; tested on Python 3.13.1 only
