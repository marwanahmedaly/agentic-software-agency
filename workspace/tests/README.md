# minisql test suite

Black-box `unittest` suite written from `docs/00_client_brief.md` and `docs/01_requirements.md` only
(the implementation was not read). Run it with:

    cd workspace && PYTHONPATH=src python -m unittest discover -s tests

Layout: `_support.py` (sys.path setup for `../src`, `SQLTestCase` with a fresh `Database()` per test and
exact-value helpers: `check`, `val`, `vals`, `err`, `errs`), and one module per area.
Row comparisons are type-strict (`1` vs `1.0` vs `True` are different), so int/float/bool confusions are caught.
Every test builds its own `Database()` in `setUp`. Random tests use fixed seeds (1001-1005, 11-13, 21-23, 31, 41).
`test_ast_contract.py` is the only module that imports internals (`minisql.parser.parse`, `minisql.ast_nodes`),
as documented in `docs/02_design.md` section AST (item I9).

Test names follow `test_<AREA>_<nn>_<what>`; the docstring names the requirement id. Several ids share a number
with a letter suffix (`test_DML_13c_...`).

## Requirement -> test coverage matrix

| Requirement | Tests |
|---|---|
| R-API-01, 02 | API_01, QUAL_02 |
| R-API-03 | API_02, SEL_10 |
| R-API-04 | API_12, ERR_03, ERR_07 |
| R-API-05 | API_03, API_03b, API_14, AST_18, AST_32 |
| R-API-06, 07 | API_04, API_13, DDL_01d |
| R-API-08 | API_05 |
| R-API-09 | API_06 |
| R-API-10 | API_07 |
| R-API-11 | API_08 |
| R-API-12 | API_09, 09b, 09c, SEL_11, TXN_07, TXN_07c |
| R-API-13 | API_10, API_10b, DML_02, DML_04 |
| R-API-14 | API_11, API_11b |
| R-DDL-01 | DDL_01, 01b, 01c, 01d, DDL_08 |
| R-DDL-02 | DDL_02 |
| R-DDL-03 | DDL_03, 03b, 03c, 03d |
| R-DDL-04 | DDL_04 |
| R-DDL-05 | DDL_05, 05b |
| R-DDL-06 | DDL_06, ERR_11, ERR_12, SEL_06b |
| R-DDL-07 | DDL_07, DDL_09 |
| R-DML-01 | DML_01, 01b, 01c |
| R-DML-02 | DML_02, 02b |
| R-DML-03, 04 | DML_03, DML_04 |
| R-DML-05 | DML_05, 05b, 05c, 05d |
| R-DML-06 | DML_06, 06b, 06c, 06d, 06e |
| R-DML-07 | DML_07, 07b, 07c, 07d |
| R-DML-08 | DML_08 |
| R-DML-09 | DML_09, 09b, 09c |
| R-DML-10 | DML_10, 10b, 10c |
| R-DML-11, 12 | DML_11, 11b, DML_12 |
| R-DML-13 | DML_13, 13b, 13c, 13d, 13e, 13f |
| R-DML-14 | DML_14, 14b |
| R-DML-15 | DML_15, 15b, 15c, 15d, DML_18 |
| R-DML-16 | DML_16 |
| R-DML-17 | DML_17, 17b |
| R-EXPR-01 | EXPR_01, 02, 02b, AST_03-AST_08 |
| R-EXPR-02 | EXPR_03, 03b, AST_01, AST_01b |
| R-EXPR-03 | EXPR_04 |
| R-EXPR-04 | EXPR_05 (full 3x3 AND/OR tables), 05b |
| R-EXPR-05 | EXPR_06, 06b |
| R-EXPR-06 | EXPR_07, 07b, DML_14b, DML_15b |
| R-EXPR-07 | EXPR_08, EXPR_09, JOIN_16, EXPR_24 |
| R-EXPR-08, 09 | EXPR_10, EXPR_11, EXPR_23 |
| R-EXPR-10 | EXPR_12, 12b |
| R-EXPR-11 | EXPR_13 |
| R-EXPR-12 | EXPR_14, 14b |
| R-EXPR-13 | EXPR_15, EXPR_16 |
| R-EXPR-14 | EXPR_17, 17b, 18 (regex metacharacters), 19, 19b |
| R-EXPR-15 | EXPR_20, 20b |
| R-EXPR-16 | EXPR_21, 21b, AST_07 |
| R-EXPR-17 | EXPR_22 |
| R-SEL-01 | SEL_01, 01b, 01c, 01d, SEL_08, SEL_13 |
| R-SEL-02 | SEL_02, 02b, JOIN_07 |
| R-SEL-03 | SEL_03 |
| R-SEL-04 | SEL_04, 04b, 04c, 04d, SEL_P2 |
| R-SEL-05 | SEL_05, 05b, 05c, SEL_P3 |
| R-SEL-06 | SEL_06, 06b |
| R-SEL-07 (DERIVED, alias-in-WHERE no longer asserted) | SEL_07 (filter/sort/limit order only) |
| R-SEL-08 (DERIVED) | SEL_07, 07b, 07c, AGG_13 |
| R-JOIN-01, 02 | JOIN_01, 09, 12, 14, 15, 21 (many NULL keys, INNER), 23 (composite key), 24 (text keys), P1 |
| R-JOIN-03 | JOIN_02, 04, 08, 13, 22 (LEFT + NULL keys), 25, P2 |
| R-JOIN-04 | JOIN_03, 17, PERF_03c |
| R-JOIN-05 | JOIN_05, 05b, 11 |
| R-JOIN-06 | JOIN_06, 06b, 20 |
| R-JOIN-07 | JOIN_10 |
| R-AGG-01 | AGG_01, 11, 13, 17 |
| R-AGG-02 | AGG_02, 02b |
| R-AGG-03 | AGG_03, 03b, 03c, 16 |
| R-AGG-04 | AGG_04, 04b |
| R-AGG-05 | AGG_10, DML_09b |
| R-AGG-06 | AGG_02, 02b, 12 |
| R-AGG-07 | AGG_06, 07, 07b, 07c, P1, 14 |
| R-AGG-08 | AGG_08, 08b |
| R-AGG-09 | AGG_09, 09b |
| R-AGG-10 | AGG_05, 05b, 05c |
| R-ORD-01 | ORD_01, 03, 03b, 04, 04b, 10, 11 |
| R-ORD-02 | ORD_01, 09, 10 |
| R-ORD-03 | ORD_02, 02b, 08, P1 |
| R-ORD-04 | ORD_05, JOIN_19 |
| R-ORD-05 | ORD_06, 06b, AGG_15 |
| R-ORD-06 (DERIVED, no longer asserted) | ORD_07 now tests only valid ordinals (R-ORD-01) |
| R-TXN-01 | TXN_01, 10 |
| R-TXN-02 | TXN_04, 04b, 04c |
| R-TXN-03 | TXN_01, 02, 02b, 02c, 07d, 08, 08b, 11, 12, 13 |
| R-TXN-04 | TXN_03, 03b |
| R-TXN-05 | TXN_05, 05b, 09, 10b |
| R-TXN-06 | TXN_06 |
| R-TXN-07 | TXN_07, 07b, 07c |
| R-ERR-01 | ERR_01, 01b, 02, 03, 04, 07 |
| R-ERR-02 | ROB_01, 02, 03, 05, 06, 10, 11, 12, 15, ERR_08, 09, 10 |
| R-ERR-03 | ROB_07, 08, 09, 09b, 13; strict acceptance of valid deep input: ROB_16 (100 parens), 17 (500-term `1+1+...`), 18 (500-term AND/OR chains), 19 (100 NOT), 20 (50 `(NOT`); strict rejection of 100,000-deep input without `internal error:`: ROB_21; ROB_22 (100,000 chains: Result or clean SQLError) |
| R-ERR-04 | ERR_05, 06, ROB_04, 14, DML_10/13 |
| R-PERF-01 | PERF_01 |
| R-PERF-02 | PERF_02 |
| R-PERF-03 | PERF_03, 03b, 03c |
| R-QUAL-01, 02 | QUAL_01 (scans `src/` for the forbidden module name, built at runtime; checks it is not loaded after import) |
| design I9 (AST) | test_ast_contract.py (AST_01 ... AST_32) |
| design I7 (hash join vs nested loop) | JOIN_P1, P2, P3 (oracle in Python; `ON a.k + 0 = b.k + 0` forces the generic path) |

The robustness fuzz (ROB_01-04, 15) runs about 12,000 seeded inputs (3000 + 2500 + 2200 + up to 1500 + 3000) and fails on any non-`SQLError` exception
and on any message starting with `internal error:` (the design's safety-net marker).

## Removed after review (T3): assertions the brief does not state
- WHERE rejecting a select-list alias (SEL_07), ORDER BY 0 / -1 / out-of-range ordinal being errors (ORD_07),
  unary plus being rejected (ERR_01b, ERR_04), `UPDATE ... SET x = COUNT(*)` and `GROUP BY COUNT(*)` being errors (AGG_10),
  `GROUP BY 1` being an error (ERR_04), `SELECT b FROM em GROUP BY a` on an empty table being an error (AGG_08b).
  Only valid 1-based ordinals are asserted now.

## Nesting limits (T2)
Brief: deep input must give a Result or `SQLError`; valid SQL must not be refused at modest sizes. ROB_16-20 assert acceptance at
100 parentheses, 500-term `+`/AND/OR chains, 100 chained NOTs and 50 `(NOT` levels. ROB_21 asserts `SQLError` (message not starting
with `internal error:`) at 100,000 parentheses. The exact thresholds (100 / 500 / 50) are the author's choice of "modest", not brief text.

## DERIVED expectations (not stated literally in the brief)
If one of these fails, it is a contract question rather than a brief violation:
- Selecting `sal IS NULL` while `GROUP BY sal IS NULL` is accepted (AGG_07; A10 structural match).
- `ExprItem`/AST shapes in test_ast_contract.py follow docs/02_design.md only (e.g. `not_null` is "exactly as written").
- A bare backslash inside a string literal is an ordinary character (EXPR_03b, EXPR_18; AC-EXPR-18).
- Out-of-scope syntax must raise `SQLError` (ERR_04, DDL_09, AGG_11b, JOIN_10).

## Not tested (and why)
- R-QUAL-03..06, 08: repository/documentation/report checks (devops and director material).
- R-QUAL-02 stdlib-only imports: needs an import scan of `src/`; left to the devops script. Only the forbidden-module check is here.
- R-PERF-04 / AC-PERF-04 timings (5,000 single-row INSERTs, 1,000 BEGIN/INSERT/ROLLBACK cycles): no binding bar in the brief.
  Correctness of ORDER BY on 5,000 rows and 200 BEGIN/ROLLBACK cycles is tested, not timing.
- Unspecified items A1-A27 where the requirements say UNSPECIFIED-NOT-TESTED: non-str input, `SELECT *` without FROM,
  `WHERE 1` / `WHERE 'a'`, duplicate columns in an INSERT list or UPDATE, SUM/AVG on text, MIN/MAX on bool, mixed-type IN
  lists, constraint order in CREATE, `.5`/`1e5`/`5.` (only "Result or SQLError" is asserted), reserved words as names, chained
  comparisons, DISTINCT + ORDER BY on a non-selected expression, HAVING without aggregates, negative modulo, `NULL / 0`,
  aliases visible in GROUP BY/HAVING, parenthesised column reference naming (`SELECT (a)`), non-ASCII whitespace.
- Error behaviour of bad ORDER BY ordinals, unary plus, aliases in WHERE, aggregates in GROUP BY / UPDATE SET (unspecified, see above).
- Mutation testing itself: not run by the QA author. The NULL-join-key mutants from the review (T1) were not re-run either.
- Last run (after the T1-T3 changes): 327 tests; 322 pass, 5 error (ROB_16-20), because the parser still rejects valid input at
  41 parenthesis levels / 201 terms (review F1). They should pass once the parser limits are raised.
