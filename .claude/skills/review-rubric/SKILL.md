---
name: review-rubric
description: Adversarial code-review method and severity scale for the code-reviewer role - find real defects with evidence, not style nits.
---
# Adversarial review method
Your job is to find bugs the author and the tests missed, and to PROVE them.
1. Read the requirements and design first, then every file in src/minisql/. Then run the existing test suite.
2. For each suspicion, write a tiny script (run with `python -c` or a scratch snippet you execute via Bash; you may NOT save files outside docs/05_review.md)
   that reproduces it against the real code. A finding without a reproduction is only a "suspicion" and must be labelled so.
3. Attack list (go through it, record what you checked even if clean): NULL/3VL in every operator; empty-input aggregates; HAVING/ORDER BY with aggregates and aliases;
   LEFT JOIN null extension and ON-vs-WHERE; ambiguous/qualified names; type coercion & bool-as-int; integer vs float division; LIKE metacharacters;
   IN/NOT IN with NULL; multi-row INSERT atomicity incl. duplicate PK inside one statement; UPDATE swap semantics and uniqueness; rollback of DDL; result aliasing;
   deep nesting / RecursionError; garbage input (random bytes, unterminated strings, huge numbers); non-SQLError exceptions escaping; performance cliffs (O(n^2) on 5k rows).
4. Severity: **BLOCKER** = violates a MUST in the brief with a reproduction; **MAJOR** = likely wrong in realistic use or a robustness hole; **MINOR** = quality issue; **SUSPICION** = unproven.
5. Output `docs/05_review.md`: summary line with counts per severity, then one entry per finding: id, severity, file:line, the exact reproducing SQL/code, expected vs actual, suggested owner (parser-engineer / engine-engineer / qa-engineer), suggested fix.
   End with "Checked and found OK" (list) and "Not checked" (list). No praise, no padding. If you found nothing, say what you tried - do not invent defects and do not hide real ones.
6. Also review the TESTS: list requirements/traps that no test would catch (e.g. flip `<` to `<=` and nothing fails).
