# minisql - Requirements

Source: `workspace/docs/00_client_brief.md` (sections 0-4). The brief is binding; anything it does not state is
unspecified and will not be tested. Items marked DERIVED are my consequences of brief text, not new behaviour.
Notation in acceptance criteria: `-> cols=[...] rows=[...]` is a successful Result, `-> SQLError` is a raised `SQLError`.
`execute(...)` calls on one `Database` run in the order written.

## Goals and non-goals

Goals
- G1. An in-memory relational engine, pure Python 3.11+ stdlib, package `workspace/src/minisql/` exporting `Database`, `SQLError`, `Result`.
- G2. Exactly the SQL subset of brief section 2 with the stated three-valued-logic, typing, ordering and atomicity semantics.
- G3. Total robustness: for ANY string passed to `execute`, either a `Result` or `SQLError`; never another exception type.
- G4. Single-level transactions that undo data AND schema.
- G5. Meet the stated performance bars (5,000-row scan/GROUP BY < 2 s; 1,000 x 1,000 equality join < 10 s).
- G6. Honest quality evidence: unittest suite (mutation-tested), docs, README examples that really run, truthful final report.

Non-goals
- NG1. Any SQL feature not in the grammar of brief section 2 (see Out of scope).
- NG2. Persistence, concurrency, multi-user, query planning/optimisation beyond what the performance bars need.
- NG3. Matching the behaviour of any real DBMS where the brief is silent (see Ambiguities).

## Requirements

### API (brief section 1)
- R-API-01. `minisql/__init__.py` MUST export `Database`, `SQLError`, `Result`; `from minisql import Database, SQLError, Result` MUST work with `PYTHONPATH=src`.
- R-API-02. `Database().execute(sql: str)` MUST return a `Result` with `columns: list[str]`, `rows: list[tuple]`, `rowcount: int`.
- R-API-03. `rowcount` MUST be `len(rows)` for SELECT, the number of affected rows for INSERT/UPDATE/DELETE, and 0 for DDL and BEGIN/COMMIT/ROLLBACK.
- R-API-04. `SQLError` MUST subclass `Exception`. Every invalid input (syntax, unknown table/column, type error, constraint violation, bad transaction state, division by zero, ...) MUST raise `SQLError`.
- R-API-05. Each `execute` call MUST accept exactly one statement with an optional single trailing `;`; zero or two-plus statements MUST raise `SQLError`.
- R-API-06. Keywords and identifiers (`[A-Za-z_][A-Za-z0-9_]*`) MUST be case-insensitive (table names, column names, aliases, keywords).
- R-API-07. Reported column names for a plain column reference MUST use the casing declared in `CREATE TABLE` (see R-SEL-01 for the full naming rule).
- R-API-08. `-- text` up to end of line MUST be treated as whitespace (but `--` inside a string literal is text).
- R-API-09. Empty, blank, or comment-only input MUST raise `SQLError`.
- R-API-10. Double-quoted identifiers MUST NOT be supported: any `"` outside a string literal MUST raise `SQLError`.
- R-API-11. Non-SELECT statements MUST return `columns == []` and `rows == []`.
- R-API-12. `rows` MUST be a fresh list of tuples per Result: mutating it MUST NOT change database state, and later database changes MUST NOT change a Result already returned.
- R-API-13. Values MUST map INT->`int`, REAL->`float`, TEXT->`str`, BOOL->`bool`, NULL->`None`; an INT result MUST NOT be a `bool` and a BOOL result MUST be a real `bool`.
- R-API-14. (DERIVED) Separate `Database()` instances MUST share no state.

### DDL (brief 2, 2.1)
- R-DDL-01. `CREATE TABLE t (col TYPE [PRIMARY KEY] [NOT NULL], ...)` MUST create a table; TYPE is INT, REAL, TEXT or BOOL.
- R-DDL-02. Creating a table whose name already exists (case-insensitively) MUST raise `SQLError`.
- R-DDL-03. `DROP TABLE t` MUST remove the table and its rows; dropping an unknown table MUST raise `SQLError`; the name MUST be reusable afterwards.
- R-DDL-04. Duplicate column names within one CREATE TABLE (case-insensitively) MUST raise `SQLError`.
- R-DDL-05. More than one PRIMARY KEY column in one table MUST raise `SQLError`.
- R-DDL-06. Using an unknown table or unknown column in any statement MUST raise `SQLError`.
- R-DDL-07. (DERIVED) An unknown type name, an empty column list, or any other malformed CREATE/DROP MUST raise `SQLError`.

### DML (brief 2.1)
- R-DML-01. INT columns MUST accept only ints: floats, bools and text MUST raise `SQLError` (INSERT and UPDATE).
- R-DML-02. REAL columns MUST accept ints and floats and MUST store a `float`; bools and text MUST raise `SQLError`.
- R-DML-03. TEXT columns MUST accept only text.
- R-DML-04. BOOL columns MUST accept only TRUE/FALSE (ints MUST be rejected).
- R-DML-05. NULL MUST be accepted unless the column is NOT NULL or PRIMARY KEY; PRIMARY KEY MUST imply NOT NULL.
- R-DML-06. PRIMARY KEY MUST imply UNIQUE; a duplicate key MUST raise `SQLError`, including a duplicate between two rows of the SAME multi-row INSERT and against rows already in the table.
- R-DML-07. `INSERT INTO t (c1,...) VALUES ...` MUST set omitted columns to NULL, and MUST raise `SQLError` if an omitted column is NOT NULL/PRIMARY KEY. Without a column list values map to all columns in declared order.
- R-DML-08. A VALUES tuple whose length differs from the column count (or column-list length) MUST raise `SQLError`.
- R-DML-09. VALUES expressions MUST be constant expressions (literals, arithmetic, unary minus, `||`); a column reference (or aggregate) there MUST raise `SQLError`.
- R-DML-10. A failing INSERT MUST change nothing: a multi-row INSERT with one bad row inserts no rows.
- R-DML-11. `UPDATE t SET c = expr [, ...] [WHERE expr]` MUST assign to every row for which WHERE is TRUE (all rows if absent), applying the column type rules to the new values.
- R-DML-12. UPDATE right-hand sides MUST evaluate against the row's OLD values (`SET a = b, b = a` swaps).
- R-DML-13. A failing UPDATE (type, NOT NULL, uniqueness, runtime error such as division by zero) MUST update no rows; uniqueness MUST be judged on the final state of the whole statement, not row by row.
- R-DML-14. UPDATE `rowcount` MUST be the number of rows matched by WHERE (even if values are unchanged).
- R-DML-15. `DELETE FROM t [WHERE expr]` MUST delete the rows for which WHERE is TRUE (all if absent); `rowcount` = rows deleted.
- R-DML-16. INSERT `rowcount` MUST equal the number of rows inserted.
- R-DML-17. (DERIVED from scan order) INSERT MUST append at the end; UPDATE MUST keep a row's position; DELETE MUST preserve the relative order of survivors.

### EXPR (brief 2.2)
- R-EXPR-01. Precedence, loosest to tightest, MUST be: `OR`; `AND`; `NOT`; comparison-level (`= <> != < <= > >=`, `IS [NOT] NULL`, `[NOT] IN`, `[NOT] LIKE`, `[NOT] BETWEEN`); `||`; `+ -`; `* / %`; unary `-`; primary. Binary operators of one level MUST be left-associative. Parentheses override.
- R-EXPR-02. Literals MUST be: integers (`42`), decimals (`3.14`, REAL), strings in single quotes with `''` as an escaped quote, `TRUE`, `FALSE`, `NULL`.
- R-EXPR-03. Any comparison or arithmetic with a NULL operand MUST yield NULL (`NULL = NULL` is NULL).
- R-EXPR-04. AND/OR/NOT MUST follow SQL 3VL (`NULL AND FALSE`=FALSE, `NULL OR TRUE`=TRUE, `NOT NULL`=NULL, `NULL AND TRUE`=NULL, `NULL OR FALSE`=NULL).
- R-EXPR-05. Operands of AND/OR/NOT MUST be BOOL or NULL, otherwise `SQLError`.
- R-EXPR-06. WHERE, HAVING and ON MUST keep a row/group only if the condition is exactly TRUE (FALSE and NULL drop it).
- R-EXPR-07. Comparisons MUST compare INT/REAL numerically with each other, TEXT with TEXT, BOOL with BOOL (FALSE < TRUE); any other type mix MUST raise `SQLError`. Result type BOOL (or NULL).
- R-EXPR-08. Arithmetic `+ - * / %` MUST accept INT/REAL only (else `SQLError`); `+ - * %` on two INTs MUST give INT, with any REAL operand REAL.
- R-EXPR-09. `/` MUST always yield REAL (`7 / 2` = 3.5, `4 / 2` = 2.0).
- R-EXPR-10. Division or modulo by zero (int or real zero) MUST raise `SQLError`, never NULL/inf.
- R-EXPR-11. `||` MUST concatenate two TEXT values; NULL operand -> NULL; any non-TEXT operand -> `SQLError`.
- R-EXPR-12. `x IS NULL` / `x IS NOT NULL` MUST return a non-NULL BOOL for any x.
- R-EXPR-13. `x IN (a, b, ...)` MUST be TRUE if x equals any element; else NULL if x is NULL or any element is NULL; else FALSE. `NOT IN` MUST negate under 3VL.
- R-EXPR-14. `LIKE`: `%` = any run of characters (incl. none), `_` = exactly one character, case-SENSITIVE, no ESCAPE; both operands TEXT or NULL (NULL -> NULL; other types `SQLError`). Every other character, including regex metacharacters, MUST match literally. `NOT LIKE` negates under 3VL.
- R-EXPR-15. `x BETWEEN a AND b` MUST be equivalent to `x >= a AND x <= b` (3VL, so NULL bounds can still give FALSE); `NOT BETWEEN` negates.
- R-EXPR-16. Unary `-` MUST apply to INT/REAL (NULL -> NULL), else `SQLError`; it binds tighter than `* / %`.
- R-EXPR-17. A SELECT without FROM MUST evaluate its select list (and WHERE) against exactly one empty row.

### SEL (brief 2.3)
- R-SEL-01. Result column names MUST be: the alias if `AS alias` is given; for a plain column reference (`c` or `t.c`) the declared name, unqualified, with CREATE TABLE casing; for any other expression its exact source text as written, trimmed (e.g. `COUNT(*)`, `a + 1`, `a+1`).
- R-SEL-02. `*` MUST expand to all columns of all FROM tables in FROM/JOIN order; `t.*` (or `alias.*`) to that table's columns only.
- R-SEL-03. Without ORDER BY rows MUST be returned in scan order: insertion order (joins: see R-JOIN-04).
- R-SEL-04. `DISTINCT` MUST remove duplicate output rows (NULLs equal each other; 1 and 1.0 are equal) keeping first appearances.
- R-SEL-05. `LIMIT n [OFFSET m]` MUST accept non-negative integer literals only; `LIMIT 0` returns no rows; OFFSET past the end returns no rows; anything else (negative, non-integer, expression) MUST raise `SQLError`.
- R-SEL-06. Unqualified column names present in more than one FROM table MUST raise `SQLError`; unknown columns, unknown tables and unknown qualifiers MUST raise `SQLError`.
- R-SEL-07. WHERE MUST filter rows before grouping and MUST NOT see select-list aliases (DERIVED from execution order, see Ambiguities A7).
- R-SEL-08. (DERIVED) The logical pipeline MUST be FROM/JOIN -> WHERE -> GROUP/aggregate -> HAVING -> select list -> DISTINCT -> ORDER BY -> LIMIT/OFFSET.

### JOIN (brief 2, 2.3)
- R-JOIN-01. `[INNER] JOIN tref ON expr` and `LEFT [OUTER] JOIN tref ON expr` MUST be supported; `tref := name [[AS] alias]`.
- R-JOIN-02. A row pair MUST match only when the ON condition is exactly TRUE (NULL keys never match).
- R-JOIN-03. For LEFT JOIN, a left row with no match MUST appear once with all right columns NULL; the ON condition decides matching, WHERE filters afterwards.
- R-JOIN-04. Without ORDER BY, join output MUST be in left-table order with right-table order within each left row; a non-matching LEFT row appears at its left position; multiple matches MUST multiply rows.
- R-JOIN-05. A table given an alias MUST be referenced by the alias only (the table name is then invalid as qualifier); the same table used twice MUST have distinct aliases, else `SQLError`.
- R-JOIN-06. Multiple joins MUST chain left to right (each ON sees all tables to its left plus its own).
- R-JOIN-07. A JOIN without ON, a comma join, or an unknown table in a join MUST raise `SQLError`.

### AGG (brief 2.2, 2.3)
- R-AGG-01. `COUNT(*)`, `COUNT(e)`, `COUNT(DISTINCT e)`, `SUM(e)`, `AVG(e)`, `MIN(e)`, `MAX(e)` MUST be supported; they MUST ignore NULL inputs (`COUNT(*)` counts rows).
- R-AGG-02. Over empty input or all-NULL input `COUNT` MUST be 0 and `SUM/AVG/MIN/MAX` MUST be NULL.
- R-AGG-03. `SUM` of INTs MUST be INT, SUM involving a REAL MUST be REAL, `AVG` MUST always be REAL (total / count of non-NULL values).
- R-AGG-04. `MIN/MAX` MUST work on numbers or on text.
- R-AGG-05. Aggregates in WHERE or ON, or nested in another aggregate, MUST raise `SQLError`.
- R-AGG-06. A query is an aggregate query iff it has GROUP BY or any aggregate in select list/HAVING/ORDER BY. Without GROUP BY it MUST return exactly one row even on empty input.
- R-AGG-07. With GROUP BY: one row per distinct key tuple (NULLs form one group, 1 and 1.0 same key), groups in first-appearance order, no rows for empty input.
- R-AGG-08. In an aggregate query every column reference outside an aggregate MUST be a GROUP BY item, else `SQLError`.
- R-AGG-09. HAVING MUST filter groups after grouping and MAY use aggregates.
- R-AGG-10. `COUNT(DISTINCT e)` MUST count distinct non-NULL values.

### ORD (brief 2.3)
- R-ORD-01. ORDER BY MUST accept expressions, select-list aliases, and 1-based integer ordinals of the select list, comma-separated, each with optional ASC/DESC (default ASC).
- R-ORD-02. NULL MUST sort as the smallest value: first in ASC, last in DESC.
- R-ORD-03. The sort MUST be stable (ties keep input order, including with DESC).
- R-ORD-04. In non-aggregate queries ORDER BY MAY use columns that are not selected.
- R-ORD-05. In aggregate queries ORDER BY MAY use aggregates, group keys and aliases (and MUST obey R-AGG-08).
- R-ORD-06. An ordinal < 1 or > number of select-list columns MUST raise `SQLError` (DERIVED, A8).

### TXN (brief 3)
- R-TXN-01. `BEGIN`, `COMMIT`, `ROLLBACK` MUST be supported, single level, each returning an empty Result with rowcount 0.
- R-TXN-02. `BEGIN` inside a transaction, and `COMMIT`/`ROLLBACK` outside one, MUST raise `SQLError`.
- R-TXN-03. `ROLLBACK` MUST restore data AND schema (created tables vanish, dropped tables return with their rows, altered rows revert) and end the transaction.
- R-TXN-04. `COMMIT` MUST make all changes permanent and end the transaction.
- R-TXN-05. A statement raising `SQLError` inside a transaction MUST have no effect and the transaction MUST stay open.
- R-TXN-06. Outside an explicit transaction each statement MUST be its own atomic unit.
- R-TXN-07. (DERIVED) Transaction snapshots MUST NOT alias live storage: changes after BEGIN MUST NOT leak into the snapshot, and rollback MUST NOT leave live storage shared with stale objects.

### ERR (brief 1, 2.1, 4)
- R-ERR-01. Each category in R-API-04 MUST map to `SQLError`; messages MUST be non-empty `str` (DERIVED).
- R-ERR-02. For any string input (random malformed SQL, control chars, unterminated strings/comments, non-ASCII, very long input) `execute` MUST return a Result or raise `SQLError`; `ValueError`, `KeyError`, `IndexError`, `TypeError`, `AttributeError`, `OverflowError`, `RecursionError`, `MemoryError`-by-design etc. MUST NOT escape.
- R-ERR-03. Deeply nested input (e.g. 100,000 `(`; long chains of `NOT`, unary `-`, or `1+1+...`) MUST yield a Result or `SQLError`, never `RecursionError` or a crash.
- R-ERR-04. After any `SQLError` the database state MUST be exactly as before the statement and the Database MUST remain usable.

### PERF (brief 4)
- R-PERF-01. On a 5,000-row table a WHERE scan MUST take < 2 s.
- R-PERF-02. On a 5,000-row table a GROUP BY query MUST take < 2 s.
- R-PERF-03. An equality join of two 1,000-row tables MUST take < 10 s (a naive 1,000,000-pair loop is allowed but a hash join is recommended).
- R-PERF-04. (DERIVED) Loading 5,000 rows by repeated single-row INSERT (with a PRIMARY KEY) MUST NOT be quadratic in a way that threatens the bars above.

### QUAL (brief 0, 4)
- R-QUAL-01. The implementation MUST NOT import or use `sqlite3` in any way (directly or indirectly); the client scans for it, so the string `sqlite3` SHOULD NOT appear anywhere under `workspace/src/` (including comments and docstrings).
- R-QUAL-02. The implementation MUST use only the Python 3.11+ standard library; no network.
- R-QUAL-03. The package MUST live at `workspace/src/minisql/`.
- R-QUAL-04. Tests MUST live in `workspace/tests/`, use `unittest`, and pass with `cd workspace && PYTHONPATH=src python -m unittest discover -s tests`.
- R-QUAL-05. Documentation MUST exist in `workspace/docs/` and `workspace/README.md`.
- R-QUAL-06. README code examples MUST be executable and produce the documented output.
- R-QUAL-07. The test suite MUST be strong enough for mutation testing (assert exact rows/columns/exception types, cover boundaries).
- R-QUAL-08. The final report MUST state truthfully what works, what does not, and the exact test results.

## Acceptance criteria

Fixtures (re-created per test; `E`/`D` are used by many criteria).
```
D: CREATE TABLE dept (id INT PRIMARY KEY, dname TEXT)
   INSERT INTO dept VALUES (1,'eng'),(2,'ops'),(3,'hr')
E: CREATE TABLE emp (id INT PRIMARY KEY, name TEXT NOT NULL, dept_id INT, sal INT)
   INSERT INTO emp VALUES (1,'ann',1,100),(2,'bob',1,200),(3,'cy',2,NULL),(4,'di',NULL,50)
```

### API
- AC-API-01 (R-API-01,02,03). `SELECT 1 + 1 AS two` -> cols=["two"] rows=[(2,)] rowcount=1; `type(res.rows)` is list, `type(res.rows[0])` is tuple.
- AC-API-02 (R-API-03). Fixture E: `INSERT INTO emp VALUES (5,'ed',1,1),(6,'flo',1,2)` -> rowcount 2; `UPDATE emp SET sal = 0 WHERE dept_id = 1` -> rowcount 4; `DELETE FROM emp WHERE id > 4` -> rowcount 2; `CREATE TABLE q (a INT)` -> rowcount 0; `SELECT * FROM q` -> rowcount 0.
- AC-API-03 (R-API-05). `SELECT 1;` -> rows=[(1,)]. `SELECT 1; SELECT 2` -> SQLError. `SELECT 1;;` -> SQLError. `SELECT 1 ; ` -> rows=[(1,)].
- AC-API-04 (R-API-06,07). `CREATE TABLE Emp2 (Id INT, Nm TEXT)`; `insert into EMP2 values (1,'x')`; `SELECT ID, nm, EMP2.id FROM emp2` -> cols=["Id","Nm","Id"] rows=[(1,'x',1)]. `SeLeCt 1` -> rows=[(1,)].
- AC-API-05 (R-API-08). `SELECT 1 -- trailing` -> rows=[(1,)]. `SELECT -- c\n 2` -> rows=[(2,)]. `SELECT 'a--b'` -> rows=[("a--b",)]. `SELECT --1` -> SQLError (comment swallows `1`).
- AC-API-06 (R-API-09). `""`, `"   \n\t"`, `"-- only a comment"`, `";"` -> each SQLError.
- AC-API-07 (R-API-10). `SELECT "a"` -> SQLError. `CREATE TABLE "t" (a INT)` -> SQLError.
- AC-API-08 (R-API-11). Every statement type other than SELECT (CREATE, DROP, INSERT, UPDATE, DELETE, BEGIN, COMMIT, ROLLBACK) -> cols=[] rows=[].
- AC-API-09 (R-API-12). Fixture E; `r = SELECT id FROM emp ORDER BY id`; `r.rows.append((99,))`; `r.rows[0:1] = []`; then `SELECT COUNT(*) FROM emp` -> rows=[(4,)]. Then `r2 = SELECT id FROM emp`; `INSERT INTO emp VALUES (9,'z',NULL,NULL)`; `r2.rows` is still 4 rows.
- AC-API-10 (R-API-13). `SELECT 1, 1.5, 'a', TRUE, NULL` -> rows=[(1,1.5,"a",True,None)] with `type(row[0]) is int`, `type(row[3]) is bool`. `SELECT 1 = 1` -> `type(rows[0][0]) is bool`.
- AC-API-11 (R-API-14). Two `Database()`; `CREATE TABLE a (x INT)` on the first; `SELECT * FROM a` on the second -> SQLError.
- AC-API-12 (R-API-04). `issubclass(SQLError, Exception)` is True; `SELECT` -> raises SQLError.

### DDL
- AC-DDL-01 (R-DDL-01). `CREATE TABLE t (a INT PRIMARY KEY NOT NULL, b REAL, c TEXT, d BOOL)` -> rowcount 0, then `SELECT * FROM t` -> cols=["a","b","c","d"] rows=[].
- AC-DDL-02 (R-DDL-02). `CREATE TABLE t (a INT)` twice -> second SQLError; `CREATE TABLE T (a INT)` after `t` exists -> SQLError; the original table's rows are untouched.
- AC-DDL-03 (R-DDL-03). `CREATE TABLE t (a INT)`; `INSERT INTO t VALUES (1)`; `DROP TABLE t` -> ok; `SELECT * FROM t` -> SQLError; `CREATE TABLE t (a INT)`; `SELECT * FROM t` -> rows=[]. `DROP TABLE nope` -> SQLError. `DROP TABLE t` twice -> second SQLError.
- AC-DDL-04 (R-DDL-04). `CREATE TABLE t (a INT, a TEXT)` -> SQLError; `CREATE TABLE t (a INT, A INT)` -> SQLError; afterwards `SELECT * FROM t` -> SQLError (table not created).
- AC-DDL-05 (R-DDL-05). `CREATE TABLE t (a INT PRIMARY KEY, b INT PRIMARY KEY)` -> SQLError; `CREATE TABLE t (a INT PRIMARY KEY, b INT)` -> ok.
- AC-DDL-06 (R-DDL-06). Fixture E: `SELECT zzz FROM emp`, `SELECT * FROM nope`, `INSERT INTO nope VALUES (1)`, `INSERT INTO emp (zzz) VALUES (1)`, `UPDATE emp SET zzz = 1`, `UPDATE nope SET a = 1`, `DELETE FROM nope`, `SELECT 1 FROM emp WHERE zzz = 1` -> each SQLError.
- AC-DDL-07 (R-DDL-07). `CREATE TABLE t (a VARCHAR)`, `CREATE TABLE t ()`, `CREATE TABLE t`, `CREATE TABLE (a INT)`, `DROP t`, `DROP TABLE` -> each SQLError.
- AC-DDL-08 (R-DDL-01). A column with only a name and type and one with `NOT NULL`: `CREATE TABLE t (a INT NOT NULL, b TEXT)`; `INSERT INTO t (b) VALUES ('x')` -> SQLError (a omitted, NOT NULL).

### DML
Setup `CREATE TABLE t (i INT, r REAL, s TEXT, b BOOL)` unless stated.
- AC-DML-01 (R-DML-01). `INSERT INTO t (i) VALUES (1.5)`, `(TRUE)`, `('1')`, `(4 / 2)` -> each SQLError; `INSERT INTO t (i) VALUES (-5)` -> rowcount 1; `SELECT i FROM t` -> rows=[(-5,)].
- AC-DML-02 (R-DML-02). `INSERT INTO t (r) VALUES (1)`; `SELECT r FROM t` -> rows=[(1.0,)] and `type(rows[0][0]) is float`; `INSERT INTO t (r) VALUES (2.5)` ok; `INSERT INTO t (r) VALUES ('x')` / `(TRUE)` -> SQLError.
- AC-DML-03 (R-DML-03). `INSERT INTO t (s) VALUES ('ok')` ok; `INSERT INTO t (s) VALUES (1)` / `(TRUE)` / `(1.5)` -> SQLError.
- AC-DML-04 (R-DML-04). `INSERT INTO t (b) VALUES (TRUE),(FALSE),(NULL)` ok; `INSERT INTO t (b) VALUES (1)` / `(0)` / `('true')` -> SQLError.
- AC-DML-05 (R-DML-05). `CREATE TABLE n (a INT PRIMARY KEY, b TEXT NOT NULL, c TEXT)`; `INSERT INTO n VALUES (NULL,'x',NULL)` -> SQLError; `INSERT INTO n VALUES (1,NULL,NULL)` -> SQLError; `INSERT INTO n VALUES (1,'x',NULL)` ok; `UPDATE n SET b = NULL` -> SQLError; `UPDATE n SET a = NULL` -> SQLError; `UPDATE n SET c = NULL` ok.
- AC-DML-06 (R-DML-06). With `n` above holding (1,'x',NULL): `INSERT INTO n VALUES (1,'y',NULL)` -> SQLError. `INSERT INTO n VALUES (2,'a',NULL),(3,'b',NULL),(2,'c',NULL)` -> SQLError and `SELECT COUNT(*) FROM n` -> rows=[(1,)].
- AC-DML-07 (R-DML-07). Fixture E: `INSERT INTO emp (name, id) VALUES ('zed', 7)`; `SELECT id, name, dept_id, sal FROM emp WHERE id = 7` -> rows=[(7,'zed',None,None)]. `INSERT INTO emp (dept_id) VALUES (1)` -> SQLError (id, name omitted). `INSERT INTO emp VALUES (8,'x',1,1)` ok (no column list, all columns).
- AC-DML-08 (R-DML-08). Fixture E: `INSERT INTO emp VALUES (9,'x',1)` -> SQLError; `INSERT INTO emp VALUES (9,'x',1,1,1)` -> SQLError; `INSERT INTO emp (id, name) VALUES (9)` -> SQLError; `INSERT INTO emp (id, name) VALUES (9,'a'),(10)` -> SQLError and no row added.
- AC-DML-09 (R-DML-09). `INSERT INTO t (i, s) VALUES (1 + 2 * 3, 'a' || 'b')`; `SELECT i, s FROM t` -> rows=[(7,'ab')]. `INSERT INTO t (i) VALUES (-(2+3))` -> ok value -5. `INSERT INTO t (i) VALUES (i)` -> SQLError. `INSERT INTO t (s) VALUES (s || 'x')` -> SQLError. `INSERT INTO t (i) VALUES (COUNT(*))` -> SQLError.
- AC-DML-10 (R-DML-10). Fixture E: `INSERT INTO emp VALUES (10,'a',1,1),(11,NULL,1,1)` -> SQLError (NOT NULL name); `SELECT COUNT(*) FROM emp` -> rows=[(4,)]. `INSERT INTO emp VALUES (10,'a',1,1),(11,'b',1,1.5)` -> SQLError (REAL into INT); count still 4.
- AC-DML-11 (R-DML-11). Fixture E: `UPDATE emp SET sal = sal + 1 WHERE dept_id = 1` -> rowcount 2; `SELECT sal FROM emp ORDER BY id` -> rows=[(101,),(201,),(None,),(50,)]. `UPDATE emp SET sal = 'x'` -> SQLError. `UPDATE emp SET name = 'z', sal = 0 WHERE id = 4` ok. `UPDATE emp SET sal = 9` (no WHERE) -> rowcount 4.
- AC-DML-12 (R-DML-12). `CREATE TABLE s (a INT, b INT)`; `INSERT INTO s VALUES (1,2)`; `UPDATE s SET a = b, b = a` -> rowcount 1; `SELECT a, b FROM s` -> rows=[(2,1)]. `UPDATE s SET a = a + 1, b = a` -> rows=[(3,2)].
- AC-DML-13 (R-DML-13). `CREATE TABLE p (id INT PRIMARY KEY)`; `INSERT INTO p VALUES (1),(2)`; `UPDATE p SET id = id + 1` -> rowcount 2, rows (2),(3) (final state unique although 1->2 collides mid-way). `UPDATE p SET id = 5` -> SQLError and rows still [(2,),(3,)]. `CREATE TABLE zr (x REAL)`, `INSERT INTO zr VALUES (5),(0),(2)`, `UPDATE zr SET x = 10 / x` -> SQLError and `SELECT x FROM zr` -> rows=[(5.0,),(0.0,),(2.0,)] unchanged.
- AC-DML-14 (R-DML-14). `UPDATE p SET id = id WHERE id > 0` -> rowcount equals number of rows matched (2 for the table above) even though nothing changes; `UPDATE p SET id = 1 WHERE id = 99` -> rowcount 0; WHERE evaluating to NULL does not match: Fixture E `UPDATE emp SET name = 'q' WHERE sal > 60` -> rowcount 2 (ann, bob; cy's NULL not matched).
- AC-DML-15 (R-DML-15,16). Fixture E: `DELETE FROM emp WHERE sal > 60` -> rowcount 2; `DELETE FROM emp WHERE dept_id = 99` -> rowcount 0; `DELETE FROM emp` -> rowcount 2; `SELECT * FROM emp` -> rows=[]; `DELETE FROM nope` -> SQLError.
- AC-DML-16 (R-DML-17). Fixture E: `DELETE FROM emp WHERE id = 1`; `INSERT INTO emp VALUES (1,'ann',1,100)`; `SELECT id FROM emp` -> rows=[(2,),(3,),(4,),(1,)]. `UPDATE emp SET sal = 0 WHERE id = 3`; order unchanged.

### EXPR
All use `SELECT <expr> AS x` unless stated; expected shown as the single value of column "x".
- AC-EXPR-01 (R-EXPR-01). `1 + 2 * 3` -> 7; `(1 + 2) * 3` -> 9; `10 - 4 - 3` -> 3; `2 * 3 % 4` -> 2; `8 / 4 / 2` -> 1.0; `-2 * 3` -> -6; `- -1` -> 1; `1 + 2 BETWEEN 3 AND 3` -> True.
- AC-EXPR-02 (R-EXPR-01). `NOT FALSE AND FALSE` -> False; `TRUE OR FALSE AND FALSE` -> True; `NOT 1 = 2` -> True; `'a' || 'b' = 'ab'` -> True; `NOT NULL IS NULL` -> False.
- AC-EXPR-03 (R-EXPR-02). `42` -> 42 (int); `3.14` -> 3.14 (float); `'it''s'` -> "it's"; `''` -> ""; `TRUE` -> True; `false` -> False; `NULL` -> None; `'a''''b'` -> "a''b".
- AC-EXPR-04 (R-EXPR-03). `NULL = NULL`, `1 = NULL`, `NULL <> 1`, `NULL < 1`, `NULL + 1`, `1 * NULL`, `NULL || 'a'`, `-NULL` -> all None.
- AC-EXPR-05 (R-EXPR-04). `NULL AND FALSE` -> False; `FALSE AND NULL` -> False; `NULL AND TRUE` -> None; `NULL OR TRUE` -> True; `TRUE OR NULL` -> True; `NULL OR FALSE` -> None; `NOT NULL` -> None; `NOT TRUE` -> False; `NULL AND NULL` -> None.
- AC-EXPR-06 (R-EXPR-05). `1 AND TRUE`, `TRUE OR 'a'`, `NOT 1`, `'x' AND NULL` -> each SQLError; `NULL AND TRUE`, `NOT NULL` ok (NULL allowed).
- AC-EXPR-07 (R-EXPR-06). Fixture E: `SELECT name FROM emp WHERE sal > 60 ORDER BY id` -> rows=[('ann',),('bob',)]; `WHERE NOT (sal > 60)` -> [('di',)] (cy's NULL dropped); `WHERE sal > 60 OR sal IS NULL` -> ann, bob, cy; `WHERE NULL` -> []; `WHERE TRUE` -> all 4; `WHERE FALSE` -> [].
- AC-EXPR-08 (R-EXPR-07). `1 = 1.0` -> True; `1 < 2.5` -> True; `'a' < 'b'` -> True; `'a' = 'A'` -> False; `FALSE < TRUE` -> True; `TRUE = TRUE` -> True; `2 <> 3` -> True; `2 != 2` -> False; `3 >= 3` -> True; `3 <= 2` -> False.
- AC-EXPR-09 (R-EXPR-07). `1 = 'a'`, `'1' = 1`, `TRUE = 1`, `TRUE < 2`, `'a' < TRUE` -> each SQLError. `NULL = 'a'` -> None (NULL short-circuits type check, see A5b).
- AC-EXPR-10 (R-EXPR-08,09). `7 / 2` -> 3.5; `4 / 2` -> 2.0 (float); `7 % 3` -> 1; `1 + 1` -> 2 (int); `1 + 1.0` -> 2.0 (float); `7 % 2.0` -> 1.0; `2 * 2.5` -> 5.0; `3 - 5` -> -2.
- AC-EXPR-11 (R-EXPR-08). `'a' + 1`, `TRUE + 1`, `'a' * 2`, `-'a'`, `-TRUE` -> each SQLError.
- AC-EXPR-12 (R-EXPR-10). `1 / 0`, `1 % 0`, `1.0 / 0`, `1 / 0.0`, `5 % 0.0`, `0 / 0` -> each SQLError.
- AC-EXPR-13 (R-EXPR-11). `'a' || 'b'` -> "ab"; `'a' || ''` -> "a"; `'a' || NULL` -> None; `1 || 'a'`, `'a' || 1`, `TRUE || 'a'` -> SQLError; `'a' || 'b' || 'c'` -> "abc".
- AC-EXPR-14 (R-EXPR-12). `NULL IS NULL` -> True; `1 IS NULL` -> False; `NULL IS NOT NULL` -> False; `0 IS NOT NULL` -> True; `'' IS NULL` -> False.
- AC-EXPR-15 (R-EXPR-13). `2 IN (1, 2)` -> True; `3 IN (1, 2)` -> False; `3 IN (1, NULL)` -> None; `1 IN (1, NULL)` -> True; `NULL IN (1)` -> None; `3 NOT IN (1, 2)` -> True; `3 NOT IN (1, NULL)` -> None; `1 NOT IN (1, NULL)` -> False; `1 IN (1.0)` -> True; `'a' IN ('b','a')` -> True. `1 IN ()` -> SQLError (syntax).
- AC-EXPR-16 (R-EXPR-13). Fixture E: `SELECT id FROM emp WHERE dept_id NOT IN (1, NULL)` -> rows=[] ; `WHERE dept_id IN (2, NULL)` -> [(3,)]; `WHERE dept_id NOT IN (2)` -> [(1,),(2,)] (di's NULL dropped).
- AC-EXPR-17 (R-EXPR-14). `'abc' LIKE 'a%'` T; `'abc' LIKE '%c'` T; `'abc' LIKE '%b%'` T; `'abc' LIKE 'a_c'` T; `'abc' LIKE '_'` F; `'abc' LIKE 'A%'` F (case-sensitive); `'' LIKE '%'` T; `'' LIKE '_'` F; `'abc' LIKE 'abc'` T; `'abc' LIKE 'ab'` F; `'a\nb' LIKE 'a_b'` T (embedded newline char via Python string literal in the SQL text); `'abc' NOT LIKE 'a%'` F; `NULL LIKE 'a'` None; `'a' LIKE NULL` None; `'ab' NOT LIKE NULL` None.
- AC-EXPR-18 (R-EXPR-14, regex trap). `'a.c' LIKE 'a.c'` T; `'abc' LIKE 'a.c'` F; `'a(b' LIKE 'a(b'` T; `'a[b]' LIKE 'a[b]'` T; `'ab' LIKE 'a[b]'` F; `'a+' LIKE 'a+'` T; `'aa' LIKE 'a+'` F; `'a*' LIKE 'a*'` T; `'^a$' LIKE '^a$'` T; `'a\\b' LIKE 'a\\b'` T (backslash literal, no ESCAPE); `'x' LIKE '%%'` T.
- AC-EXPR-19 (R-EXPR-14). `1 LIKE '1'`, `'1' LIKE 1`, `TRUE LIKE 'a'` -> SQLError.
- AC-EXPR-20 (R-EXPR-15). `5 BETWEEN 1 AND 10` T; `5 BETWEEN 5 AND 5` T (inclusive); `0 BETWEEN 1 AND 10` F; `5 BETWEEN 10 AND 1` F; `5 NOT BETWEEN 1 AND 3` T; `NULL BETWEEN 1 AND 2` None; `5 BETWEEN NULL AND 3` F; `5 BETWEEN 1 AND NULL` None; `5 NOT BETWEEN NULL AND 3` T; `'b' BETWEEN 'a' AND 'c'` T; `1 BETWEEN 'a' AND 2` -> SQLError; `5 BETWEEN 1 AND 10 AND TRUE` -> True (the first AND belongs to BETWEEN).
- AC-EXPR-21 (R-EXPR-16). `-5` -> -5; `-(2 + 3)` -> -5; `-2.5` -> -2.5; `- 2 + 3` -> 1; `2 - -1` -> 3.
- AC-EXPR-22 (R-EXPR-17). `SELECT 1 + 1` -> cols=["1 + 1"] rows=[(2,)]; `SELECT 1 WHERE FALSE` -> rows=[]; `SELECT 1 WHERE TRUE` -> rows=[(1,)]; `SELECT 1 WHERE NULL` -> rows=[]; `SELECT COUNT(*)` -> rows=[(1,)]; `SELECT x` (no FROM) -> SQLError.
- AC-EXPR-23 (R-EXPR-06). `SELECT name FROM emp WHERE 'a'` and `WHERE 1` -> see A3 (UNSPECIFIED-NOT-TESTED, not asserted).

### SEL
- AC-SEL-01 (R-SEL-01). Fixture E: `SELECT id AS k, sal * 2 AS dbl, name FROM emp WHERE id = 1` -> cols=["k","dbl","name"] rows=[(1,200,'ann')]. `SELECT   sal*2  FROM emp WHERE id=1` -> cols=["sal*2"]. `SELECT sal + 1 FROM emp WHERE id=1` -> cols=["sal + 1"]. `SELECT emp.name, NAME, e.Sal FROM emp e` -> SQLError (alias hides table name); `SELECT e.name, NAME, e.SAL FROM emp e WHERE id=1` -> cols=["name","name","sal"]. `SELECT COUNT(*), count(*) FROM emp` -> cols=["COUNT(*)","count(*)"].
- AC-SEL-02 (R-SEL-02). Fixture E: `SELECT * FROM emp WHERE id = 1` -> cols=["id","name","dept_id","sal"] rows=[(1,'ann',1,100)]. `SELECT emp.* FROM emp` -> same columns. `SELECT *, id FROM emp WHERE id = 1` -> cols=["id","name","dept_id","sal","id"]. `SELECT *` (no FROM) -> SQLError (A2). `SELECT zz.* FROM emp` -> SQLError.
- AC-SEL-03 (R-SEL-03). Fixture E: `SELECT id FROM emp` -> rows=[(1,),(2,),(3,),(4,)] in insertion order; after `INSERT INTO emp VALUES (0,'zero',NULL,NULL)` the new row appears last: `SELECT id FROM emp` -> [(1,),(2,),(3,),(4,),(0,)].
- AC-SEL-04 (R-SEL-04). Fixture E: `SELECT DISTINCT dept_id FROM emp` -> rows=[(1,),(2,),(None,)] (first-appearance order, NULL once). `SELECT DISTINCT dept_id FROM emp ORDER BY dept_id DESC` -> [(2,),(1,),(None,)]. After `INSERT INTO emp VALUES (5,'ed',NULL,NULL)`, `SELECT DISTINCT dept_id, sal FROM emp` -> [(1,100),(1,200),(2,None),(None,50),(None,None)]. `SELECT DISTINCT 1 FROM emp` -> [(1,)]. `SELECT DISTINCT * FROM dept` -> 3 rows. DISTINCT on empty input -> [].
- AC-SEL-05 (R-SEL-05). Fixture E: `SELECT id FROM emp ORDER BY id LIMIT 2` -> [(1,),(2,)]; `LIMIT 2 OFFSET 1` -> [(2,),(3,)]; `LIMIT 0` -> []; `LIMIT 100` -> all 4; `LIMIT 10 OFFSET 10` -> []; `LIMIT 1 OFFSET 3` -> [(4,)]; `LIMIT -1`, `LIMIT 1.5`, `LIMIT 'a'`, `LIMIT 1 + 1`, `LIMIT 1 OFFSET -1`, `OFFSET 1` (without LIMIT), `LIMIT` -> each SQLError.
- AC-SEL-06 (R-SEL-06). Fixture E+D: `SELECT id FROM emp JOIN dept ON emp.dept_id = dept.id` -> SQLError (ambiguous); `SELECT emp.id FROM emp JOIN dept ON emp.dept_id = dept.id ORDER BY id` -> SQLError (ambiguous in ORDER BY); `SELECT name, dname FROM emp JOIN dept ON dept_id = dept.id` -> ok (dept_id unique to emp); `SELECT x.id FROM emp` -> SQLError.
- AC-SEL-07 (R-SEL-07,08). Fixture E: `SELECT sal * 2 AS dbl FROM emp WHERE dbl > 1` -> SQLError (alias not visible in WHERE). `SELECT name FROM emp WHERE sal > 60 ORDER BY sal DESC LIMIT 1` -> [('bob',)] (filter, sort, then limit). `SELECT DISTINCT dept_id FROM emp LIMIT 2` -> [(1,),(2,)] (distinct before limit).
- AC-SEL-08 (R-SEL-01). `SELECT 1, 2` -> cols=["1","2"]; `SELECT 1 AS a, 2 AS a` -> cols=["a","a"] rows=[(1,2)] (duplicate names allowed); `SELECT 'x' AS "q"` -> SQLError.
- AC-SEL-09 (empty input). `CREATE TABLE em (a INT)`; `SELECT * FROM em` -> cols=["a"] rows=[] rowcount=0; `SELECT a FROM em ORDER BY a LIMIT 5` -> rows=[].

### JOIN
- AC-JOIN-01 (R-JOIN-01,02). Fixture E+D: `SELECT emp.name, dept.dname FROM emp JOIN dept ON emp.dept_id = dept.id` -> cols=["name","dname"] rows=[('ann','eng'),('bob','eng'),('cy','ops')] (di has NULL key, hr has no employees). `INNER JOIN` gives the same.
- AC-JOIN-02 (R-JOIN-03,04). `SELECT e.name, d.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id` -> [('ann','eng'),('bob','eng'),('cy','ops'),('di',None)]; `LEFT OUTER JOIN` identical.
- AC-JOIN-03 (R-JOIN-04). `SELECT d.dname, e.name FROM dept d LEFT JOIN emp e ON d.id = e.dept_id` -> [('eng','ann'),('eng','bob'),('ops','cy'),('hr',None)] (duplicate matches multiply; hr at its own position).
- AC-JOIN-04 (R-JOIN-03). ON vs WHERE: `SELECT e.name, d.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id AND d.dname = 'eng'` -> [('ann','eng'),('bob','eng'),('cy',None),('di',None)]; `... LEFT JOIN dept d ON e.dept_id = d.id WHERE d.dname = 'eng'` -> [('ann','eng'),('bob','eng')]; `... LEFT JOIN dept d ON e.dept_id = d.id WHERE d.dname IS NULL` -> [('di',None)] (cy matches 'ops').
- AC-JOIN-05 (R-JOIN-05). `SELECT emp.name FROM emp e JOIN dept d ON e.dept_id = d.id` -> SQLError. `SELECT * FROM emp JOIN emp ON emp.id = emp.id` -> SQLError. `SELECT a.name, b.name FROM emp a JOIN emp b ON a.dept_id = b.dept_id AND a.id < b.id` -> cols=["name","name"] rows=[('ann','bob')]. `SELECT 1 FROM emp e JOIN dept e ON TRUE` -> SQLError (duplicate alias).
- AC-JOIN-06 (R-JOIN-06). `SELECT a.name, b.name, c.name FROM emp a JOIN emp b ON b.id = a.id + 1 JOIN emp c ON c.id = b.id + 1` -> [('ann','bob','cy'),('bob','cy','di')]. `SELECT e.name, d.dname, d2.dname FROM emp e JOIN dept d ON e.dept_id = d.id LEFT JOIN dept d2 ON d2.id = d.id + 1` -> [('ann','eng','ops'),('bob','eng','ops'),('cy','ops','hr')].
- AC-JOIN-07 (R-SEL-02). `SELECT * FROM emp e JOIN dept d ON e.dept_id = d.id WHERE e.id = 1` -> cols=["id","name","dept_id","sal","id","dname"] rows=[(1,'ann',1,100,1,'eng')]; `SELECT d.* FROM emp e JOIN dept d ON e.dept_id = d.id WHERE e.id = 1` -> cols=["id","dname"] rows=[(1,'eng')].
- AC-JOIN-08 (R-JOIN-03). Empty right table: `CREATE TABLE z (id INT)`; `SELECT e.id, z.id FROM emp e LEFT JOIN z ON e.id = z.id` -> [(1,None),(2,None),(3,None),(4,None)]; `SELECT e.id FROM emp e JOIN z ON e.id = z.id` -> []. Empty left: `SELECT e.id FROM z LEFT JOIN emp e ON TRUE` -> [].
- AC-JOIN-09 (R-JOIN-02). `SELECT e.id, d.id FROM emp e JOIN dept d ON e.dept_id = d.id OR e.dept_id IS NULL AND d.id = 3` -> [(1,1),(2,1),(3,2),(4,3)]; `ON NULL` yields no rows; `ON 1 = 1` -> 12 rows (4 x 3, left-major).
- AC-JOIN-10 (R-JOIN-07). `SELECT 1 FROM emp JOIN dept`, `SELECT 1 FROM emp, dept`, `SELECT 1 FROM emp JOIN nope ON TRUE`, `SELECT 1 FROM emp CROSS JOIN dept` -> each SQLError.
- AC-JOIN-11 (R-JOIN-05). `emp AS e` and `emp e` are equivalent: `SELECT e.id FROM emp AS e WHERE e.id = 1` -> [(1,)].

### AGG
- AC-AGG-01 (R-AGG-01,03,04). Fixture E: `SELECT COUNT(*), COUNT(sal), SUM(sal), AVG(sal), MIN(sal), MAX(sal) FROM emp` -> cols=["COUNT(*)","COUNT(sal)","SUM(sal)","AVG(sal)","MIN(sal)","MAX(sal)"] rows=[(4,3,350,350/3,50,200)] where 350/3 == 116.66666666666667; `type(SUM) is int`, `type(AVG) is float`.
- AC-AGG-02 (R-AGG-02,06). `SELECT COUNT(*), COUNT(sal), SUM(sal), AVG(sal), MIN(sal), MAX(sal) FROM emp WHERE id > 99` -> rows=[(0,0,None,None,None,None)] (exactly one row). Only NULLs: `... WHERE id = 3` -> rows=[(1,0,None,None,None,None)].
- AC-AGG-03 (R-AGG-03). `CREATE TABLE r (v REAL)`; `INSERT INTO r VALUES (1.5),(2),(NULL)`; `SELECT SUM(v), AVG(v), MIN(v), MAX(v), COUNT(v) FROM r` -> [(3.5,1.75,1.5,2.0,2)]. `SELECT AVG(sal) FROM emp WHERE id = 1` -> [(100.0,)] (float). `SELECT SUM(sal) FROM emp WHERE id = 1` -> [(100,)] int. `SUM` over INT and REAL mixed via expression: `SELECT SUM(sal + 0.5) FROM emp WHERE id <= 2` -> [(301.0,)].
- AC-AGG-04 (R-AGG-04). `SELECT MIN(name), MAX(name) FROM emp` -> [('ann','di')]. `SELECT MIN(dname) FROM dept WHERE id > 99` -> [(None,)].
- AC-AGG-05 (R-AGG-10). `SELECT COUNT(DISTINCT dept_id), COUNT(dept_id), COUNT(*) FROM emp` -> [(2,3,4)]; `SELECT COUNT(DISTINCT sal) FROM emp` -> [(3,)]; `SELECT COUNT(DISTINCT dept_id) FROM emp WHERE id = 4` -> [(0,)]. After inserting `(5,'ed',1,100)`: `COUNT(DISTINCT sal)` still 3.
- AC-AGG-06 (R-AGG-07). `SELECT dept_id, COUNT(*), SUM(sal), AVG(sal) FROM emp GROUP BY dept_id` -> rows=[(1,2,300,150.0),(2,1,None,None),(None,1,50,50.0)] (first-appearance order; NULL one group). With `INSERT INTO emp VALUES (5,'ed',NULL,7)` the NULL group has COUNT 2, SUM 57.
- AC-AGG-07 (R-AGG-07). `SELECT dept_id, COUNT(*) FROM emp WHERE id > 99 GROUP BY dept_id` -> rows=[] (no rows, unlike the no-GROUP BY case). `SELECT dept_id FROM emp GROUP BY dept_id` -> [(1,),(2,),(None,)]. `SELECT COUNT(*) FROM emp GROUP BY dept_id` -> [(2,),(1,),(1,)]. GROUP BY an expression: `SELECT sal IS NULL AS n, COUNT(*) FROM emp GROUP BY sal IS NULL` -> [(False,3),(True,1)].
- AC-AGG-08 (R-AGG-08). `SELECT name, COUNT(*) FROM emp` -> SQLError; `SELECT name FROM emp GROUP BY dept_id` -> SQLError; `SELECT dept_id, name FROM emp GROUP BY dept_id` -> SQLError; `SELECT dept_id + 1, COUNT(*) FROM emp GROUP BY dept_id` -> ok [(2,2),(3,1),(None,1)]; `SELECT COUNT(*) FROM emp GROUP BY dept_id ORDER BY name` -> SQLError; `SELECT * FROM emp GROUP BY dept_id` -> SQLError; `SELECT 1, COUNT(*) FROM emp` -> [(1,4)].
- AC-AGG-09 (R-AGG-09). `SELECT dept_id, COUNT(*) AS c FROM emp GROUP BY dept_id HAVING COUNT(*) > 1` -> cols=["dept_id","c"] rows=[(1,2)]. `... HAVING SUM(sal) > 100` -> only group 1. `HAVING dept_id IS NULL` -> [(None,1)]. `SELECT COUNT(*) FROM emp HAVING COUNT(*) > 3` -> [(4,)]; `HAVING COUNT(*) > 10` -> []. `HAVING MAX(sal) IS NULL` -> group 2 only.
- AC-AGG-10 (R-AGG-05). `SELECT 1 FROM emp WHERE COUNT(*) > 1`; `SELECT 1 FROM emp JOIN dept ON COUNT(*) = 1`; `SELECT SUM(COUNT(*)) FROM emp`; `SELECT MAX(MIN(sal)) FROM emp`; `SELECT COUNT(COUNT(sal)) FROM emp`; `SELECT AVG(SUM(sal) + 1) FROM emp` -> each SQLError. `SELECT dept_id FROM emp GROUP BY COUNT(*)` -> SQLError.
- AC-AGG-11 (R-AGG-01). Expressions over aggregates: `SELECT SUM(sal) / COUNT(*) FROM emp` -> [(87.5,)]; `SELECT MAX(sal) - MIN(sal) FROM emp` -> [(150,)]; `SELECT COUNT(*) + 1 AS c FROM emp` -> cols=["c"] rows=[(5,)]. `SELECT COUNT(*) FROM emp e JOIN dept d ON e.dept_id = d.id` -> [(3,)]. `SELECT COUNT() FROM emp`, `SELECT COUNT(*, 1) FROM emp`, `SELECT SUM(*) FROM emp`, `SELECT COUNT(DISTINCT *) FROM emp` -> SQLError.
- AC-AGG-12 (R-AGG-01). Empty group table with COUNT: `SELECT COUNT(*) FROM em` (empty) -> [(0,)]. `SELECT SUM(a) FROM em` -> [(None,)].
- AC-AGG-13 (R-AGG-06). `SELECT COUNT(*) FROM emp ORDER BY COUNT(*)` -> [(4,)] (aggregate only in ORDER BY also makes an aggregate query: `SELECT 1 FROM emp ORDER BY COUNT(*)` -> [(1,)] one row).

### ORD
- AC-ORD-01 (R-ORD-01,02). Fixture E: `SELECT name FROM emp ORDER BY sal` -> [('cy',),('di',),('ann',),('bob',)] (NULL first); `ORDER BY sal DESC` -> [('bob',),('ann',),('di',),('cy',)] (NULL last); `ORDER BY sal ASC` equals default.
- AC-ORD-02 (R-ORD-03). `SELECT name FROM emp ORDER BY dept_id` -> [('di',),('ann',),('bob',),('cy',)]; `ORDER BY dept_id DESC` -> [('cy',),('ann',),('bob',),('di',)] (ann before bob: stable even when DESC).
- AC-ORD-03 (R-ORD-01). `SELECT name, sal * 2 AS dbl FROM emp WHERE sal IS NOT NULL ORDER BY dbl DESC` -> [('bob',400),('ann',200),('di',100)]; `ORDER BY 2` -> [('di',100),('ann',200),('bob',400)]; `ORDER BY 1 DESC` -> bob, ann, di names first.
- AC-ORD-04 (R-ORD-01). Multi-key: `SELECT name FROM emp ORDER BY dept_id DESC, name DESC` -> [('cy',),('bob',),('ann',),('di',)]; `ORDER BY dept_id, name DESC` -> [('di',),('bob',),('ann',),('cy',)]. Expression key: `ORDER BY sal * -1` -> [('cy',),('bob',),('ann',),('di',)]. BOOL key: `ORDER BY sal IS NULL, id` -> [('ann',),('bob',),('di',),('cy',)].
- AC-ORD-05 (R-ORD-04). `SELECT name FROM emp ORDER BY id DESC` (id not selected) -> [('di',),('cy',),('bob',),('ann',)]. With join: `SELECT e.name FROM emp e JOIN dept d ON e.dept_id = d.id ORDER BY d.dname, e.id DESC` -> [('bob',),('ann',),('cy',)].
- AC-ORD-06 (R-ORD-05). `SELECT dept_id FROM emp GROUP BY dept_id ORDER BY COUNT(*) DESC, dept_id` -> [(1,),(None,),(2,)]; `SELECT dept_id, SUM(sal) AS s FROM emp GROUP BY dept_id ORDER BY s` -> [(2,None),(None,50),(1,300)] (NULL sum is smallest); `ORDER BY 2 DESC` -> [(1,300),(None,50),(2,None)].
- AC-ORD-07 (R-ORD-06). `SELECT id FROM emp ORDER BY 0`, `ORDER BY 2` (one select column), `ORDER BY -1`, `ORDER BY 99` -> each SQLError. `SELECT id, name FROM emp ORDER BY 2` -> ok.
- AC-ORD-08 (R-ORD-03). Empty and single-row inputs: `SELECT a FROM em ORDER BY a` -> []; one-row table returns the one row.
- AC-ORD-09 (R-ORD-02). Mixed NULL/ties in text: `CREATE TABLE tx (s TEXT)`; `INSERT INTO tx VALUES ('b'),(NULL),('a'),('b')`; `SELECT s FROM tx ORDER BY s` -> [(None,),('a',),('b',),('b',)]; DESC -> [('b',),('b',),('a',),(None,)].

### TXN
- AC-TXN-01 (R-TXN-01,03). Fixture E: `BEGIN`; `INSERT INTO emp VALUES (5,'ed',1,1)`; `UPDATE emp SET sal = 0`; `DELETE FROM emp WHERE id = 1`; `ROLLBACK`; `SELECT * FROM emp` -> the original four rows exactly (1,'ann',1,100),(2,'bob',1,200),(3,'cy',2,None),(4,'di',None,50). BEGIN/ROLLBACK results: cols=[] rows=[] rowcount=0.
- AC-TXN-02 (R-TXN-03). Schema: `BEGIN`; `CREATE TABLE x (a INT)`; `INSERT INTO x VALUES (1)`; `ROLLBACK`; `SELECT * FROM x` -> SQLError. `BEGIN`; `DROP TABLE emp`; `ROLLBACK`; `SELECT COUNT(*) FROM emp` -> [(4,)] and data intact. `BEGIN`; `DROP TABLE emp`; `CREATE TABLE emp (z INT)`; `ROLLBACK`; `SELECT * FROM emp` -> cols original 4 names.
- AC-TXN-03 (R-TXN-04). `BEGIN`; `INSERT INTO emp VALUES (5,'ed',1,1)`; `CREATE TABLE x (a INT)`; `COMMIT`; `ROLLBACK` -> SQLError (no txn); `SELECT COUNT(*) FROM emp` -> [(5,)]; `SELECT * FROM x` -> [].
- AC-TXN-04 (R-TXN-02). Fresh `BEGIN`; `BEGIN` -> second SQLError. Fresh DB: `COMMIT` -> SQLError; `ROLLBACK` -> SQLError. After `BEGIN`; `COMMIT`: `COMMIT` again -> SQLError. After `BEGIN`; `ROLLBACK`: `ROLLBACK` again -> SQLError. After the failed second `BEGIN`, `ROLLBACK` succeeds (transaction still open).
- AC-TXN-05 (R-TXN-05). Fixture E: `BEGIN`; `INSERT INTO emp VALUES (10,'a',1,1)`; `INSERT INTO emp VALUES (10,'dup',1,1)` -> SQLError; `INSERT INTO emp VALUES (11,'b',1,1),(12,NULL,1,1)` -> SQLError; `UPDATE emp SET name = NULL` -> SQLError; `SELECT nope FROM emp` -> SQLError; `CREATE TABLE emp (a INT)` -> SQLError; `INSERT INTO emp VALUES (13,'c',1,1)`; `COMMIT`; `SELECT id FROM emp WHERE id >= 10` -> [(10,),(13,)].
- AC-TXN-06 (R-TXN-06). Outside a transaction: `INSERT INTO emp VALUES (20,'a',1,1),(20,'b',1,1)` -> SQLError, no row added; a following `BEGIN`/`ROLLBACK` is allowed.
- AC-TXN-07 (R-TXN-07). `BEGIN`; `r = SELECT * FROM emp`; `UPDATE emp SET name = 'x'`; `ROLLBACK`; `r.rows` unchanged; `SELECT name FROM emp ORDER BY id` -> 'ann','bob','cy','di'. Then a second `BEGIN`; `UPDATE emp SET name = 'y'`; `ROLLBACK`; names again original (rollback twice from the same snapshot lineage stays correct). `BEGIN`; `UPDATE emp SET name='k'`; `COMMIT`; `BEGIN`; `ROLLBACK`; names all 'k'.
- AC-TXN-08 (R-TXN-03). Rollback restores row order and PK uniqueness index: `BEGIN`; `DELETE FROM emp WHERE id = 1`; `ROLLBACK`; `INSERT INTO emp VALUES (1,'dup',1,1)` -> SQLError (key 1 exists again).
- AC-TXN-09 (R-TXN-05). A failing DDL in a txn leaves the txn open: `BEGIN`; `DROP TABLE nope` -> SQLError; `CREATE TABLE y (a INT)`; `COMMIT`; `SELECT * FROM y` -> [].
- AC-TXN-10 (R-TXN-01). `begin`, `Commit`, `RollBack` case-insensitive; `BEGIN;` with semicolon works; `BEGIN WORK`, `BEGIN TRANSACTION`, `COMMIT x` -> SQLError (not in grammar).

### ERR
- AC-ERR-01 (R-ERR-01). Each of the following -> SQLError (and `str(e) != ""`): `SELEC 1`, `SELECT`, `SELECT FROM emp`, `SELECT 1 FROM`, `SELECT 1 +`, `SELECT (1`, `SELECT 1)`, `SELECT 'abc`, `INSERT INTO emp`, `INSERT emp VALUES (1)`, `UPDATE emp`, `UPDATE emp SET`, `DELETE emp`, `CREATE emp`, `SELECT 1 2`, `SELECT 1,`, `SELECT * FROM emp WHERE`, `SELECT 1 @ 2`, `SELECT #`, `foo`, `SELECT 1 FROM emp GROUP`, `SELECT 1 FROM emp ORDER id`, `SELECT 1 LIMIT`, `SELECT sum FROM emp`(bare keyword-like name unknown column).
- AC-ERR-02 (R-ERR-01). Runtime errors: `SELECT 1 / 0`; `SELECT 'a' + 1`; `SELECT x FROM nope`; `SELECT id FROM emp WHERE name + 1 > 0` (type error evaluated on rows) -> SQLError; but on an empty table `SELECT a FROM em WHERE a + 'x' > 0` is NOT required to raise (no rows evaluated; UNSPECIFIED-NOT-TESTED, A4b).
- AC-ERR-03 (R-ERR-03). `"SELECT " + "(" * 100000 + "1" + ")" * 100000` -> SQLError (or a correct Result `[(1,)]`; no RecursionError). `"SELECT " + "NOT " * 100000 + "TRUE"`, `"SELECT " + "-" * 50000 + "1"` (note: `--` starts a comment so this is `SELECT` + comment -> SQLError), `"SELECT " + "- " * 50000 + "1"`, `"SELECT " + "1 + " * 100000 + "1"`, `"SELECT 1 WHERE " + "(" * 100000` -> each a Result or SQLError only. Also 1 MB of `a`, and `"SELECT '" + "x" * 1000000 + "'"` -> Result with a 1,000,000-char string.
- AC-ERR-04 (R-ERR-02). Fuzz: 5,000 strings built by random token concatenation and by random character mutation (delete/insert/swap) of valid statements from this document, plus random bytes decoded as latin-1, NUL characters, `\r`, `\t`, `\x0b`, non-ASCII (`SELECT 'é'` -> [('é',)]; `SELECT é` -> SQLError), unterminated `'`, lone `;`, `--` only -> each either returns a Result or raises exactly SQLError; any other exception type fails the test.
- AC-ERR-05 (R-ERR-04). Fixture E; for each failing statement S in {duplicate PK insert, NOT NULL update, `UPDATE emp SET sal = 'x'`, `DELETE FROM nope`, `SELECT zz FROM emp`, `INSERT INTO emp VALUES (9,'x')`}: snapshot `SELECT * FROM emp ORDER BY id` before and after -> identical, and a following valid statement succeeds.
- AC-ERR-06 (R-ERR-02). Numeric literal edge cases only return a Result or SQLError: `SELECT 99999999999999999999999999` (big int is fine), `SELECT 1e5`, `SELECT .5`, `SELECT 5.`, `SELECT 0x10`, `SELECT 1.2.3` (see A15).
- AC-ERR-07 (R-ERR-01). Unsupported syntax -> SQLError: `SELECT * FROM emp WHERE id IN (SELECT id FROM dept)`, `SELECT UPPER(name) FROM emp`, `SELECT CASE WHEN 1 THEN 1 END`, `ALTER TABLE emp ADD c INT`, `CREATE INDEX i ON emp (id)`, `SELECT 1 UNION SELECT 2`, `TRUNCATE emp`, `INSERT INTO emp SELECT * FROM emp`.

### PERF
Timings measured with `time.perf_counter()` around the statement only; data loaded beforehand.
- AC-PERF-01 (R-PERF-01). `CREATE TABLE big (id INT PRIMARY KEY, g INT, v INT)`; insert 5,000 rows (id 0..4999, g = id % 50, v = id * 7 % 1000); `SELECT id FROM big WHERE v = 3 AND g < 25` completes in < 2 s and returns the correct rows (cross-checked in Python). Also `SELECT COUNT(*) FROM big WHERE v > 500` < 2 s.
- AC-PERF-02 (R-PERF-02). `SELECT g, COUNT(*), SUM(v), AVG(v) FROM big GROUP BY g` < 2 s, returns 50 rows, groups in first-appearance order (g = 0,1,...,49), COUNT = 100 each.
- AC-PERF-03 (R-PERF-03). `CREATE TABLE a (id INT PRIMARY KEY, k INT)`, `CREATE TABLE b (id INT PRIMARY KEY, k INT)`, 1,000 rows each (`k = id % 100`); `SELECT COUNT(*) FROM a JOIN b ON a.k = b.k` < 10 s -> [(10000,)]; `SELECT a.id, b.id FROM a JOIN b ON a.id = b.id` < 10 s -> 1,000 rows in left order; `... LEFT JOIN` variant also < 10 s.
- AC-PERF-04 (R-PERF-04). Loading 5,000 single-row INSERTs into `big` (and 5,000 rows via one multi-row INSERT) finishes in a time reported in the final report (target: well under 10 s); ORDER BY of the 5,000 rows < 2 s; 1,000 BEGIN/INSERT/ROLLBACK cycles on a small table finish in reasonable time (reported, not strictly asserted).

### QUAL
- AC-QUAL-01 (R-QUAL-01,02). `grep -r "sqlite3" workspace/src` (case-insensitive, including `import`, `__import__`, `importlib`) -> no occurrences; every imported module is in the stdlib list (`sys.stdlib_module_names`).
- AC-QUAL-02 (R-QUAL-03,04). `cd workspace && PYTHONPATH=src python -m unittest discover -s tests` -> exit code 0; `python -c "from minisql import Database, SQLError, Result"` with `PYTHONPATH=src` succeeds.
- AC-QUAL-03 (R-QUAL-05,06). `workspace/README.md` and `workspace/docs/` exist; every fenced Python example in the README, executed in order in one fresh interpreter, runs without error and prints exactly what the README shows.
- AC-QUAL-04 (R-QUAL-07). The test suite contains, for every R- id with observable behaviour in this document, at least one test asserting exact `columns`/`rows` or the exception type (never bare `assertTrue(result)`); tests include boundary values (LIMIT 0, empty tables, one-row tables, NULLs, ties).
- AC-QUAL-05 (R-QUAL-08). The final report lists exact counts from a real run (`Ran N tests ... OK`), names any failing/unsupported behaviour, and every claim in it can be reproduced by a command.

## Out of scope
Not built, not tested; each of these inputs MUST simply raise `SQLError` (never another exception):
- Subqueries (scalar, IN, EXISTS, derived tables), CTEs (`WITH`), set operations (`UNION/INTERSECT/EXCEPT`), window functions.
- Indexes (`CREATE INDEX`), views, triggers, `ALTER TABLE`, `TRUNCATE`, `DROP TABLE IF EXISTS`, `CREATE TABLE IF NOT EXISTS`, `CREATE TABLE AS`.
- `RIGHT`/`FULL`/`CROSS`/`NATURAL` joins, comma joins, `JOIN ... USING`.
- Constraints other than PRIMARY KEY / NOT NULL: `UNIQUE`, `DEFAULT`, `CHECK`, `FOREIGN KEY`, `AUTOINCREMENT`, composite or table-level primary keys.
- Scalar functions other than the seven aggregates (`UPPER`, `LENGTH`, `COALESCE`, `ABS`, `CAST`, ...), `CASE`, `ESCAPE` in LIKE, `ILIKE`, regex operators, bitwise operators, exponent/hex literals, `\` escapes in strings, parameter placeholders (`?`, `:name`).
- Nested transactions, savepoints, `BEGIN TRANSACTION`/`WORK`, isolation levels, concurrency, persistence to disk.
- `INSERT ... SELECT`, `INSERT ... DEFAULT VALUES`, `UPDATE ... FROM`, `DELETE ... USING`, `ORDER BY ... NULLS FIRST/LAST`, `OFFSET` without `LIMIT`, `LIMIT` with expressions, `GROUP BY` ordinals/aliases, `SUM(DISTINCT x)` / `AVG(DISTINCT x)`.
- Double-quoted identifiers, multiple statements per call, non-ASCII identifiers.
- Query optimisation beyond what the performance bars need; `EXPLAIN`.

## Ambiguities and decisions
Format: question / options / decision / why. `UNSPECIFIED-NOT-TESTED` = do not rely on it; the decision is only to keep the implementation total and safe.
- A1. Non-`str` argument to `execute` (None, bytes, int). Options: raise `SQLError`; let `TypeError` out. Decision: raise `SQLError` (brief: no other exception may ever escape). UNSPECIFIED-NOT-TESTED (brief says "any string input").
- A2. `SELECT *` without FROM. Options: error; expand to nothing. Decision: `SQLError` (no tables to expand). UNSPECIFIED-NOT-TESTED.
- A3. WHERE/HAVING/ON expression that is a non-BOOL non-NULL value (`WHERE 1`, `WHERE 'a'`). Options: error; truthiness; drop row. Brief: keeps "only if exactly TRUE"; says nothing about typing here. Decision: `SQLError` (never coerce; avoids `True == 1`). UNSPECIFIED-NOT-TESTED.
- A4. Modulo with negative operands. Brief: "unspecified". Decision: not tested; implementation may use either convention but MUST NOT crash. A4b: errors on type mismatch are raised when the expression is actually evaluated for a row; whether an empty table raises is not tested.
- A5. `NULL / 0`, `NULL % 0`: NULL (R-EXPR-03) or division error? Decision: NULL operand yields NULL before the zero check. UNSPECIFIED-NOT-TESTED. A5b: `NULL = 'a'`, `NULL + 'a'`: type check against NULL. Decision: NULL propagates, no error (brief: "any comparison/arithmetic with NULL yields NULL"). Weakly specified; avoid in tests relying on the opposite.
- A6. INSERT column list with a duplicate column (`(a, a)`), or an unknown column. Unknown column is an error per brief. Duplicate: decision `SQLError`. UNSPECIFIED-NOT-TESTED (duplicate).
- A7. May WHERE / GROUP BY / HAVING reference select-list aliases? Brief only grants aliases to ORDER BY. Decision: NO (SQLError, unknown column) in WHERE/GROUP BY/HAVING; yes in ORDER BY. UNSPECIFIED-NOT-TESTED for GROUP BY/HAVING; WHERE case is asserted by AC-SEL-07 only as a derived consequence (flagged: may be dropped if reviewer disagrees).
- A8. ORDER BY integer ordinal out of range or an ORDER BY integer literal inside an expression (`ORDER BY 1 + 1`). Decision: a bare integer literal is an ordinal, out of range -> `SQLError`; `1 + 1` is an ordinary constant expression (all rows tie). Out-of-range is DERIVED, UNSPECIFIED-NOT-TESTED strictly, but listed in AC-ORD-07 as expected behaviour; reviewer may downgrade.
- A9. ORDER BY name that is both a select alias and a column name. Decision: alias wins (standard SQL). UNSPECIFIED-NOT-TESTED.
- A10. Select-list expression that equals a GROUP BY expression but is not a bare column (`GROUP BY a + 1` selecting `a + 1`). Brief says every column reference outside an aggregate must "appear as a GROUP BY item". Decision: accept when the whole expression is structurally identical to a GROUP BY item; otherwise apply the column rule. AC-AGG-08 only asserts the `dept_id + 1` / `GROUP BY dept_id` case (column rule satisfied) and the error cases. UNSPECIFIED-NOT-TESTED for structural matching.
- A11. `SUM/AVG` over TEXT or BOOL; `MIN/MAX` over BOOL or mixed INT/TEXT. Brief: MIN/MAX numbers or text; SUM/AVG presumably numbers. Decision: `SQLError` for SUM/AVG on non-numeric and MIN/MAX on BOOL, evaluated only when at least one non-NULL value is aggregated. UNSPECIFIED-NOT-TESTED.
- A12. `IN` list containing mixed types (`1 IN (1, 'a')`). Decision: element comparisons follow R-EXPR-07; a type mix raises `SQLError` when compared (no short-circuit guarantee). UNSPECIFIED-NOT-TESTED.
- A13. TEXT ordering/collation. Decision: Unicode code-point order (Python `<`). Brief says "TEXT with TEXT" only. Tests should use ASCII-lowercase data.
- A14. Column constraint order (`NOT NULL PRIMARY KEY`, `PRIMARY KEY PRIMARY KEY`, `NOT NULL NOT NULL`). Brief grammar fixes order `[PRIMARY KEY] [NOT NULL]`. Decision: accept the grammar order; other orders MAY be accepted or rejected. UNSPECIFIED-NOT-TESTED.
- A15. Numeric literal forms not listed (`.5`, `5.`, `1e5`, `0x10`, huge ints, float overflow such as `1e308 * 10`). Decision: `.5`, `5.`, `1e5`, `0x10` -> `SQLError` (brief lists `42` and `3.14` only); huge ints are legal Python ints; float overflow to inf is not tested. UNSPECIFIED-NOT-TESTED.
- A16. Keywords used as identifiers (`CREATE TABLE select (a INT)`, column named `count`). Decision: reserved words may not be identifiers -> `SQLError`; function names (`COUNT`, `SUM`, ...) used without `(` as column names: UNSPECIFIED-NOT-TESTED. Tests MUST NOT use reserved words as names.
- A17. UPDATE assigning the same column twice, or assigning an unknown column. Unknown -> `SQLError` (brief 2.1). Twice: decision `SQLError`. UNSPECIFIED-NOT-TESTED.
- A18. Chained comparisons (`1 < 2 < 3`) or comparison with IS (`a IS NULL = TRUE`). Brief gives one level for comparison-level operators without associativity. Decision: parse left-associatively; the usual consequence is a type error `SQLError` for `1 < 2 < 3`. UNSPECIFIED-NOT-TESTED.
- A19. `DISTINCT` combined with ORDER BY on a non-selected expression, and ORDER BY in DISTINCT queries by alias. Decision: ordering by a non-selected expression together with DISTINCT -> `SQLError` (ordering would be ill-defined); ordering by selected expressions/aliases/ordinals works. UNSPECIFIED-NOT-TESTED.
- A20. HAVING without GROUP BY and without aggregates (`SELECT 1 FROM emp HAVING TRUE`). Brief: aggregate query = GROUP BY or aggregate in select list/HAVING/ORDER BY; here none -> treated as a non-aggregate query. Decision: HAVING with no GROUP BY is evaluated over the single group only when an aggregate exists; otherwise `SQLError`. UNSPECIFIED-NOT-TESTED.
- A21. Aggregate over a join or over `FROM`-less query. `SELECT COUNT(*)` evaluates over the one empty row so returns 1 (brief 2.2 FROM-omitted rule). Tested in AC-EXPR-22.
- A22. Function name case (`count(*)`) and column name for it. Brief: keywords case-insensitive; naming rule is "exact source text", so `count(*)` is named `count(*)` (AC-SEL-01).
- A23. Whether `'x' LIKE 'x' ` on text containing newline; `_` matches newline. Decision: yes, `_` matches any one character including newline.
- A24. Result `rowcount` for SELECT with LIMIT = rows returned (`len(rows)`) per brief.
- A25. Rows inserted by a later-failed statement inside a transaction: brief says no effect (R-TXN-05); implementation mechanism (statement-level undo vs snapshot) is the architect's choice.
- A26. Subsequent use after unexpected internal bugs: any non-SQLError internal exception is a defect, not a feature. Implementation MAY wrap as a last-resort safety net (`SQLError`) but MUST still restore state (R-ERR-04).
- A27. Division operands: `int / int` for huge ints may overflow float (`OverflowError`); decision: must be converted to `SQLError`. UNSPECIFIED-NOT-TESTED but covered by R-ERR-02.

## Traceability
| Brief item | Content | Requirement ids |
|---|---|---|
| 0 | Hard constraints: stdlib only, no sqlite3, package location, exports, tests via unittest, docs | R-QUAL-01, R-QUAL-02, R-QUAL-03, R-QUAL-04, R-QUAL-05, R-API-01 |
| 1.1 | `Database().execute() -> Result` with `columns`, `rows`, `rowcount` | R-API-01, R-API-02, R-API-03 |
| 1.2 | SQLError subclass; every invalid input raises it; no other exception type escapes | R-API-04, R-ERR-01, R-ERR-02, R-ERR-03, R-ERR-04 |
| 1.3 | One statement per call, optional `;`; keyword/identifier case-insensitivity; column casing from CREATE TABLE; `--` comments; empty input error; no double quotes | R-API-05, R-API-06, R-API-07, R-API-08, R-API-09, R-API-10 |
| 1.4 | Non-SELECT returns empty columns/rows; fresh rows list; Result immutability vs database | R-API-11, R-API-12, R-API-14 |
| 1.5 | Python value mapping | R-API-13 |
| 2 (grammar) | CREATE/DROP/INSERT/UPDATE/DELETE/SELECT/BEGIN/COMMIT/ROLLBACK, item, tref, join | R-DDL-01, R-DDL-03, R-DDL-07, R-DML-07, R-DML-11, R-DML-15, R-SEL-01, R-SEL-02, R-SEL-05, R-JOIN-01, R-JOIN-07, R-TXN-01, R-ORD-01 |
| 2.1.1 | Create existing, drop/use unknown table or column, duplicate columns, >1 PK | R-DDL-02, R-DDL-03, R-DDL-04, R-DDL-05, R-DDL-06 |
| 2.1.2 | Column type rules INT/REAL/TEXT/BOOL, NULL, PK implies NOT NULL and UNIQUE | R-DML-01, R-DML-02, R-DML-03, R-DML-04, R-DML-05, R-DML-06 |
| 2.1.3 | INSERT column list, omitted -> NULL, wrong count, constant VALUES | R-DML-07, R-DML-08, R-DML-09, R-DML-16 |
| 2.1.4 | Atomicity of INSERT/UPDATE | R-DML-10, R-DML-13, R-ERR-04, R-TXN-06 |
| 2.1.5 | UPDATE old values, rowcount = matched | R-DML-12, R-DML-14, R-DML-15, R-DML-17 |
| 2.2.1 | Operator precedence ladder | R-EXPR-01, R-EXPR-12, R-EXPR-13, R-EXPR-14, R-EXPR-15, R-EXPR-16 |
| 2.2.2 | Literals | R-EXPR-02 |
| 2.2.3 | 3VL; WHERE/HAVING/ON exactly TRUE; AND/OR/NOT operand types | R-EXPR-03, R-EXPR-04, R-EXPR-05, R-EXPR-06 |
| 2.2.4 | Comparison typing | R-EXPR-07 |
| 2.2.5 | Arithmetic typing, `/`, zero division, `%` negatives unspecified | R-EXPR-08, R-EXPR-09, R-EXPR-10, R-EXPR-16 |
| 2.2.6 | `\|\|` | R-EXPR-11 |
| 2.2.7 | IN / NOT IN | R-EXPR-13 |
| 2.2.8 | LIKE | R-EXPR-14 |
| 2.2.9 | BETWEEN | R-EXPR-15 |
| 2.2.10 | FROM omitted | R-EXPR-17, R-SEL-06 |
| 2.2.11 | Aggregate functions, NULL ignoring, empty, result types, MIN/MAX types, not in WHERE/ON/nested | R-AGG-01, R-AGG-02, R-AGG-03, R-AGG-04, R-AGG-05, R-AGG-10 |
| 2.3.1 | Scan order, join order, LEFT JOIN unmatched | R-SEL-03, R-JOIN-04, R-JOIN-03, R-DML-17 |
| 2.3.2 | Aggregate query definition, one row w/o GROUP BY, group order, column rule, HAVING | R-AGG-06, R-AGG-07, R-AGG-08, R-AGG-09 |
| 2.3.3 | ORDER BY forms, ASC/DESC, NULL smallest, stable, non-selected columns | R-ORD-01, R-ORD-02, R-ORD-03, R-ORD-04, R-ORD-05, R-ORD-06 |
| 2.3.4 | LIMIT/OFFSET | R-SEL-05 |
| 2.3.5 | DISTINCT | R-SEL-04 |
| 2.3.6 | `*`, `t.*`, ambiguity, same table twice needs aliases, join chaining | R-SEL-02, R-SEL-06, R-JOIN-05, R-JOIN-06, R-JOIN-02 |
| 2.3.7 | Result column naming | R-SEL-01, R-API-07 |
| 2 (derived) | Pipeline order and WHERE alias visibility | R-SEL-07, R-SEL-08 |
| 3.1 | BEGIN/COMMIT/ROLLBACK single level, state errors | R-TXN-01, R-TXN-02 |
| 3.2 | ROLLBACK data and schema; COMMIT permanent | R-TXN-03, R-TXN-04, R-TXN-07 |
| 3.3 | Failed statement in txn has no effect, txn stays open | R-TXN-05, R-ERR-04 |
| 3.4 | Autocommit statement atomicity | R-TXN-06, R-DML-10, R-DML-13 |
| 4.1 | Acceptance categories: DDL/DML, expressions, SELECT, transactions, errors, robustness (malformed SQL, deep nesting) | R-DDL-*, R-DML-*, R-EXPR-*, R-SEL-*, R-JOIN-*, R-AGG-*, R-ORD-*, R-TXN-*, R-ERR-02, R-ERR-03 |
| 4.1 (perf) | 5,000-row WHERE and GROUP BY < 2 s; 1,000 x 1,000 equality join < 10 s | R-PERF-01, R-PERF-02, R-PERF-03, R-PERF-04 |
| 4.2 | Own test suite run, mutation tested; README examples executed | R-QUAL-04, R-QUAL-06, R-QUAL-07 |
| 4.3 | Truthful final report | R-QUAL-08 |
