---
name: python-craft
description: Engineering standards for the Python implementation - structure, robustness, error handling, performance and self-verification. Used by parser-engineer and engine-engineer.
---
# Python craft standards
1. **Read before you write.** Read docs/01_requirements.md and docs/02_design.md fully. Follow the interfaces literally; if the design is
   ambiguous or wrong, choose the most conservative reading, note it in GAPS/NEEDS, do not silently diverge.
2. **Only `SQLError` may escape the public API.** Wrap boundaries: the public `Database.execute` converts unexpected internal failures
   (RecursionError, IndexError, ...) into `SQLError`, but do not rely on that to hide bugs - fix the cause. Guard recursion depth explicitly
   (e.g. parser nesting limit that raises `SQLError("expression too deeply nested")`).
3. **Atomicity by construction.** Validate first, mutate last (build the new rows, check all constraints, then swap them in), or work on a copy.
   A failed statement must leave state untouched.
4. **Immutability & value semantics.** Rows handed to callers are copies. AST nodes are frozen dataclasses. No mutable default arguments.
5. **NULL is `None`; never use truthiness on SQL values.** `0`, `''`, `False` are real values. Use explicit `is None` / `is True` checks.
   Note `True == 1` in Python: type-check (`type(x) is int`) before treating a value as INT; BOOL must never be accepted as INT.
6. **Performance.** No accidental O(n^2) in hot paths: hash-based grouping/DISTINCT/uniqueness checks, and hash join for equality ON conditions
   where easy. Avoid re-parsing per row; compile expressions to closures or evaluate an AST with no per-row allocation storms.
7. **Self-verification is mandatory.** After writing code, run it: import the package, execute a few statements, run the unit tests that exist.
   Report real results. Do not claim "should work".
8. **Small, readable modules,** type hints on public functions, docstrings stating contracts and edge cases. No dead code, no TODO left as a promise.
9. Do not edit tests. If a test fails because of your code, fix the code; if you believe the test is wrong, say so in NEEDS with evidence.
