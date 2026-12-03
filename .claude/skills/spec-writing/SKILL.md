---
name: spec-writing
description: How to turn a client brief into unambiguous, testable requirements and a buildable technical design. Used by product-manager and architect.
---
# Writing specs people can build and test from

## Requirements (product-manager)
- Number every requirement `R-<area>-<nn>` (e.g. R-SEL-07). One behaviour per requirement, phrased with MUST / MUST NOT.
- Every requirement carries >= 1 acceptance criterion in Given/When/Then form with CONCRETE values
  (the exact SQL string and the exact expected `columns`/`rows`/exception), never "works correctly".
- Mine the brief for traps and list them explicitly: NULL handling, empty-input aggregates, atomicity, type coercion, ordering guarantees,
  name resolution/ambiguity, error-vs-NULL decisions, resource limits. For every ambiguity write: the question, the options, the decision, and why.
  If the brief decides it, quote the brief rather than inventing.
- Include an "Out of scope" list (subqueries, indexes, ...) so nobody builds - or tests - what was not asked.
- Traceability: finish with a table mapping each brief section to the requirement ids covering it. A brief sentence with no requirement id is a defect.

## Design (architect)
- Fix the module boundaries and the PRECISE interfaces between them: module names, public function/class signatures, dataclass fields with types.
  Two engineers will implement from your document without talking to each other; whatever you leave vague WILL be implemented incompatibly.
- Specify the grammar as EBNF with the precedence ladder, the token list, the AST node classes (name, fields, field types, immutability),
  the evaluation model (row representation, NULL = None, 3VL tables), the execution pipeline order for SELECT
  (FROM/JOIN -> WHERE -> GROUP/aggregate -> HAVING -> SELECT list -> DISTINCT -> ORDER BY -> LIMIT/OFFSET), the transaction/rollback mechanism
  (and its cost), the error model (only SQLError escapes; where each error is raised) and a performance plan (what is O(n), where hash joins/grouping matter).
- Prefer the simplest design that meets the stated limits. Call out the 3 riskiest design decisions and how you reduced the risk.
- State invariants the code and tests can check ("a failed statement leaves the storage byte-for-byte unchanged").
