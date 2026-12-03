---
name: test-design
description: How to design a black-box test suite that actually catches bugs - spec-derived cases, boundaries, oracles, mutation-resistance. Used by qa-engineer (and reviewed by code-reviewer).
---
# Test design for a spec you did not implement
1. **Derive tests from docs/01_requirements.md and the client brief ONLY.** Do not read `src/`. Your independence from the implementation is the point;
   tests shaped by the code inherit its bugs.
2. **One requirement id -> at least one test**, named `test_<AREA>_<id>_<what>`; put the requirement id in the docstring. Keep a coverage matrix in
   `tests/README.md` (requirement id -> test names) and list any requirement you could not test and why.
3. **Assert exact values**: full `columns`, full `rows` (order matters only where the spec guarantees order), exact exception type via `assertRaises(SQLError)`.
   Never assert only "no exception" or `assertTrue(result)`.
4. **Boundary & trap coverage** (each is a mutation the implementation might hide): empty tables, single row, duplicates, NULL in every position, NULL vs empty string vs 0,
   negative numbers, zero, large ints, empty group, all-NULL group, LIMIT 0 / OFFSET past the end, ties in ORDER BY (stability), NOT IN with NULL, LIKE with `_` `%` and regex metacharacters
   (`a.c`, `a+b`), quote escapes, keyword case, whitespace/comment placement, operator precedence (`1 + 2 * 3`, `NOT a OR b`), integer-vs-float results (`4 / 2` is `2.0`),
   bool-vs-int confusion, type rejections, atomicity of failed multi-row statements, rollback of DDL, aliasing/copy-safety of returned rows.
5. **Negative tests are half the suite:** every `SQLError` rule in the brief needs a test, including malformed syntax (missing paren, trailing comma, unknown keyword, empty input).
6. **Oracles:** hand-computed expected values (show the arithmetic in a comment). Prefer small datasets where you can verify by eye. A property test with a seeded `random` is welcome
   (e.g. ORDER BY output is sorted; DISTINCT has no duplicates; COUNT(*) equals len(rows)) but never your only test.
7. **No cheating the runner:** no skips, no `expectedFailure`, no try/except that passes on failure, no assertion-free tests. Each test builds its own `Database()` (no shared state).
8. **Run the suite once the implementation exists** (via the director's go-ahead). Real failures are findings: report them with the exact SQL and expected-vs-actual. Never "fix" a test to match wrong behaviour - only if the test contradicts the brief.
9. Target >= 120 focused test methods. Suite must run with `cd workspace && PYTHONPATH=src python -m unittest discover -s tests` in under 60 seconds.
