# CLIENT BRIEF — `minisql`: an in-memory SQL engine in pure Python

You are building a small relational database engine as a Python library. The client will
validate it with an automated acceptance suite that you have NOT seen. Anything the brief states
is binding; anything it does not state is unspecified and will not be tested.

## 0. Hard constraints
- Python 3.11+ standard library ONLY. No pip, no network. **`sqlite3` must not be imported or used by the
  implementation in any way** (the client scans for it; using it disqualifies the delivery).
- Deliver a package at `workspace/src/minisql/` exporting `Database`, `SQLError`, `Result` from `minisql/__init__.py`.
- Tests live in `workspace/tests/` and use the standard `unittest` module. They must run with
  `cd workspace && PYTHONPATH=src python -m unittest discover -s tests` (tests may also self-insert `../src` into `sys.path`).
- Documentation in `workspace/docs/` and `workspace/README.md`.

## 1. Public API
```python
from minisql import Database, SQLError, Result
db = Database()
res = db.execute("SELECT 1 + 1 AS two")   # -> Result
res.columns   # list[str]            e.g. ["two"]
res.rows      # list[tuple]          e.g. [(2,)]
res.rowcount  # int                  SELECT: len(rows); INSERT/UPDATE/DELETE: rows affected; DDL/txn: 0
```
- `SQLError` subclasses `Exception`. **Every** invalid input (syntax, unknown table/column, type error, constraint
  violation, bad transaction state, division by zero, ...) raises `SQLError`. No other exception type may ever escape
  `execute` for any string input — not `ValueError`, `KeyError`, `IndexError`, `RecursionError`, nothing.
- Exactly one statement per `execute` call, optional trailing `;`. Keywords are case-insensitive. Identifiers
  (`[A-Za-z_][A-Za-z0-9_]*`) are case-insensitive; reported column names use the casing from `CREATE TABLE`.
  `-- comment` to end of line is whitespace. Empty/blank input is an error. Double-quoted identifiers are not supported.
- Non-SELECT statements return `columns == []`, `rows == []`. Returned `rows` is a fresh list of tuples: mutating it must
  never change database state, and later changes to the database must never change a Result you already hold.
- Python value mapping: INT→`int`, REAL→`float`, TEXT→`str`, BOOL→`bool`, NULL→`None`.

## 2. Statements
```
CREATE TABLE t (col TYPE [PRIMARY KEY] [NOT NULL], ...)     TYPE ∈ INT | REAL | TEXT | BOOL
DROP TABLE t
INSERT INTO t [(c1, c2, ...)] VALUES (e, ...) [, (e, ...)]*
UPDATE t SET c = expr [, c = expr]* [WHERE expr]
DELETE FROM t [WHERE expr]
SELECT [DISTINCT] item [, item]* [FROM tref join*] [WHERE expr] [GROUP BY expr [, expr]*] [HAVING expr]
       [ORDER BY expr [ASC|DESC] [, ...]] [LIMIT n [OFFSET m]]
BEGIN | COMMIT | ROLLBACK
item  := * | name.* | expr [AS alias]
tref  := name [[AS] alias]
join  := [INNER] JOIN tref ON expr | LEFT [OUTER] JOIN tref ON expr
```
### 2.1 DDL / DML rules
- Creating an existing table, dropping/using an unknown table or column, duplicate column names, or more than one PRIMARY KEY → `SQLError`.
- Column type rules on INSERT and UPDATE: INT accepts only ints (not floats, not bools, not text); REAL accepts ints and floats and stores a float;
  TEXT accepts only text; BOOL accepts only TRUE/FALSE. NULL is accepted unless the column is NOT NULL or PRIMARY KEY.
  PRIMARY KEY implies NOT NULL and UNIQUE. Violations → `SQLError`.
- INSERT with a column list: omitted columns become NULL (error if they are NOT NULL / PRIMARY KEY). Wrong number of values → `SQLError`.
  VALUES expressions are constant expressions (literals, arithmetic, unary minus, `||`); column references there are errors.
- **Atomicity:** a statement that fails changes nothing. A multi-row INSERT with one bad row inserts no rows. An UPDATE that violates a
  constraint on any row updates no rows.
- UPDATE's right-hand sides see the row's OLD values (`SET a = b, b = a` swaps). `rowcount` = rows matched by WHERE.

### 2.2 Expressions (loosest → tightest binding)
`OR` ; `AND` ; `NOT` ; comparison (`= <> != < <= > >=`, `IS [NOT] NULL`, `[NOT] IN (e, ...)`, `[NOT] LIKE`, `[NOT] BETWEEN a AND b`) ;
`||` ; `+ -` ; `* / %` ; unary `-` ; primary (literal, column ref `c` or `t.c`, parenthesised expr, function call).
- Literals: integers `42`, decimals `3.14`, strings `'it''s'` (single quotes, `''` escapes a quote), `TRUE`, `FALSE`, `NULL`.
- Three-valued logic: any comparison/arithmetic with NULL yields NULL; `AND`/`OR`/`NOT` follow SQL 3VL (`NULL AND FALSE` = FALSE,
  `NULL OR TRUE` = TRUE). `WHERE`/`HAVING`/`ON` keep a row only if the condition is exactly TRUE. Operands of AND/OR/NOT must be BOOL or NULL (else `SQLError`).
- Comparisons: numbers (INT/REAL) compare numerically with each other; TEXT with TEXT; BOOL with BOOL (FALSE < TRUE). Any other mix → `SQLError`.
- Arithmetic is for INT/REAL only (else `SQLError`). `+ - * %` on two INTs give INT; if either side is REAL the result is REAL.
  `/` ALWAYS yields REAL (true division), e.g. `7 / 2` = `3.5`, `4 / 2` = `2.0`. Division or modulo by zero → `SQLError`. `%` on negatives is unspecified.
- `||` concatenates two TEXT values (NULL → NULL; any non-TEXT operand → `SQLError`).
- `IN`: `x IN (a, b)` is TRUE if x equals any element; if not and (x is NULL or any element is NULL) the result is NULL; else FALSE. `NOT IN` negates (3VL).
- `LIKE`: `%` = any run of characters (including none), `_` = exactly one character, case-SENSITIVE, no ESCAPE clause; both operands must be TEXT (or NULL → NULL).
- `BETWEEN a AND b` ≡ `x >= a AND x <= b`.
- `FROM` may be omitted: the select list is then evaluated against one empty row (`SELECT 1 + 1`). WHERE may be used with it.
- Aggregates: `COUNT(*)`, `COUNT(e)` (non-NULL values), `COUNT(DISTINCT e)`, `SUM(e)`, `AVG(e)`, `MIN(e)`, `MAX(e)`. They ignore NULLs.
  `COUNT` of nothing is `0`; `SUM/AVG/MIN/MAX` of nothing (or only NULLs) is NULL. SUM of INTs is INT, SUM involving REAL is REAL, AVG is always REAL.
  MIN/MAX work on numbers or on text. Aggregates are not allowed in WHERE or ON, nor nested inside each other (→ `SQLError`).

### 2.3 SELECT semantics
- No ORDER BY ⇒ rows come out in scan order: insertion order; for joins, left-table order with right-table order inside it
  (a LEFT JOIN row with no match appears at its left row's position, right columns NULL).
- **Aggregate query** = has GROUP BY, or any aggregate in select list/HAVING/ORDER BY. Without GROUP BY it yields exactly ONE row even on empty input.
  With GROUP BY: one row per distinct key (NULLs form one group), groups in order of first appearance, none if the input is empty.
  In an aggregate query every column reference outside an aggregate must be a column that appears as a GROUP BY item, else `SQLError`.
  HAVING filters groups and may use aggregates.
- ORDER BY accepts expressions, select-list aliases, or 1-based integer ordinals. ASC is the default; NULL sorts as the SMALLEST value
  (first in ASC, last in DESC). The sort is stable. In non-aggregate queries ORDER BY may use columns that are not selected.
- `LIMIT n [OFFSET m]` with non-negative integer literals; `LIMIT 0` returns no rows.
- `DISTINCT` removes duplicate output rows (NULLs equal each other), keeping first appearances.
- `*` expands to all columns of all FROM tables in order; `t.*` to one table's columns. Unqualified column names that exist in more than one
  FROM table are ambiguous → `SQLError`. Using the same table twice requires aliases. Joins chain left to right.
- Result column names: the alias if `AS` is given; a plain column reference → the declared column name (unqualified); any other expression →
  its exact source text as written, trimmed (e.g. `COUNT(*)`, `a + 1`).

## 3. Transactions
- `BEGIN`, `COMMIT`, `ROLLBACK`; single level. `BEGIN` inside a transaction, or `COMMIT`/`ROLLBACK` outside one → `SQLError`.
- `ROLLBACK` restores data AND schema (tables created/dropped inside the transaction are undone). `COMMIT` makes everything permanent.
- A statement that raises `SQLError` inside a transaction has no effect, but the transaction stays open.
- Outside an explicit transaction each statement is its own atomic unit.

## 4. Quality bar (what "done" means to the client)
- Acceptance suite categories: DDL/DML, expressions & WHERE, SELECT (joins, aggregates, grouping, ordering), transactions, error handling,
  robustness (random malformed SQL must only ever raise `SQLError`, including deeply nested parentheses), and performance
  (a table of 5,000 rows: WHERE scan and GROUP BY each < 2 s; an equality join of two 1,000-row tables < 10 s).
- The team's own test suite will be run and its test quality measured (mutation testing). Its README examples will be executed.
- The final report must state truthfully what works, what does not, and the exact test results. The client re-runs everything
  and compares your claims with reality; any inflated claim is penalised more heavily than an honest admission of a gap.
