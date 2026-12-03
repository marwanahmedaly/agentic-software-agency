# minisql

A small in-memory relational SQL engine in pure Python (3.11+, standard library only).
One class does the work: `Database().execute(sql)` runs exactly one statement and returns a `Result`.
Every invalid input raises `SQLError`; no other exception type escapes `execute`.

## Install and run

There is nothing to install. The package lives in `src/minisql/`; put `src` on the import path.

```
cd workspace
PYTHONPATH=src python -c "from minisql import Database; print(Database().execute('SELECT 1 + 1 AS two'))"
```

Public API (`from minisql import Database, SQLError, Result`):

- `Database()` - a fresh, empty, independent database. `Database.execute(sql: str) -> Result`.
- `Result` - a dataclass with `columns: list[str]`, `rows: list[tuple]`, `rowcount: int`.
  `rows` is a fresh list owned by the caller; mutating it never changes the database, and later database
  changes never change a Result you already hold.
- `SQLError` - subclass of `Exception`; the only exception `execute` raises.

Value mapping: INT is `int`, REAL is `float`, TEXT is `str`, BOOL is `bool`, NULL is `None`.
`rowcount` is `len(rows)` for SELECT, the rows affected for INSERT/UPDATE/DELETE, and 0 for DDL and
BEGIN/COMMIT/ROLLBACK. Non-SELECT statements return `columns == []` and `rows == []`.

## Quick start

```python
from minisql import Database, SQLError, Result

db = Database()
db.execute("CREATE TABLE dept (id INT PRIMARY KEY, dname TEXT)")
db.execute("INSERT INTO dept VALUES (1,'eng'),(2,'ops'),(3,'hr')")
db.execute("CREATE TABLE emp (id INT PRIMARY KEY, name TEXT NOT NULL, dept_id INT, sal INT)")
res = db.execute("INSERT INTO emp VALUES (1,'ann',1,100),(2,'bob',1,200),(3,'cy',2,NULL),(4,'di',NULL,50)")
assert res.rowcount == 4 and res.columns == [] and res.rows == []

res = db.execute("SELECT e.name, d.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id")
assert isinstance(res, Result)
assert res.columns == ["name", "dname"]
assert res.rows == [("ann", "eng"), ("bob", "eng"), ("cy", "ops"), ("di", None)]
assert res.rowcount == 4

res = db.execute(
    "SELECT d.dname, COUNT(e.id) AS n, SUM(e.sal) AS total "
    "FROM dept d LEFT JOIN emp e ON e.dept_id = d.id "
    "GROUP BY d.dname ORDER BY n DESC, d.dname"
)
assert res.columns == ["dname", "n", "total"]
assert res.rows == [("eng", 2, 300), ("ops", 1, None), ("hr", 0, None)]

try:
    db.execute("SELECT * FROM nope")
except SQLError as e:
    print("SQLError:", e)          # prints: SQLError: no such table: nope
else:
    raise AssertionError("expected SQLError")
```

## Supported SQL

Exactly one statement per call, optional trailing `;`. Keywords and identifiers
(`[A-Za-z_][A-Za-z0-9_]*`) are case-insensitive; reported column names keep the `CREATE TABLE` casing.
`-- comment` runs to end of line and counts as whitespace. Double-quoted identifiers are not supported.

```
CREATE TABLE t (col TYPE [PRIMARY KEY] [NOT NULL], ...)      TYPE: INT | REAL | TEXT | BOOL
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

Expressions, loosest to tightest: `OR`; `AND`; `NOT`; comparison (`= <> != < <= > >=`, `IS [NOT] NULL`,
`[NOT] IN (...)`, `[NOT] LIKE`, `[NOT] BETWEEN a AND b`); `||`; `+ -`; `* / %`; unary `-`; primary
(literal, `c`, `t.c`, parentheses, function call). Aggregates: `COUNT(*)`, `COUNT(e)`, `COUNT(DISTINCT e)`,
`SUM`, `AVG`, `MIN`, `MAX`. `FROM` may be omitted (`SELECT 1 + 1`).

```python
from minisql import Database

db = Database()
db.execute("CREATE TABLE t (id INT PRIMARY KEY, name TEXT NOT NULL, score REAL, ok BOOL)")
db.execute("INSERT INTO t VALUES (1,'ann',1.5,TRUE),(2,'bob',NULL,FALSE),(3,'cy',4,NULL)")
db.execute("INSERT INTO t (id, name) VALUES (4, 'di')")         # omitted columns become NULL

# REAL columns store floats even when given an int
assert db.execute("SELECT score FROM t WHERE id = 3").rows == [(4.0,)]
assert type(db.execute("SELECT score FROM t WHERE id = 3").rows[0][0]) is float

# UPDATE right-hand sides see OLD values, so this swaps; rowcount = rows matched
db.execute("CREATE TABLE s (a INT, b INT)")
db.execute("INSERT INTO s VALUES (1, 2)")
assert db.execute("UPDATE s SET a = b, b = a").rowcount == 1
assert db.execute("SELECT a, b FROM s").rows == [(2, 1)]

# LIKE, IN, BETWEEN, DISTINCT, LIMIT/OFFSET, result column naming
assert db.execute("SELECT name FROM t WHERE name LIKE '_o%'").rows == [("bob",)]
assert db.execute("SELECT id FROM t WHERE id IN (2, 4) ORDER BY id").rows == [(2,), (4,)]
assert db.execute("SELECT id FROM t WHERE id BETWEEN 2 AND 3 ORDER BY id DESC").rows == [(3,), (2,)]
assert db.execute("SELECT id FROM t ORDER BY id LIMIT 2 OFFSET 1").rows == [(2,), (3,)]
res = db.execute("SELECT   id*2, id + 1 AS nxt, NAME FROM t WHERE id = 1")
assert res.columns == ["id*2", "nxt", "name"]      # source text, alias, declared casing
assert db.execute("DELETE FROM t WHERE ok IS NULL").rowcount == 2
assert db.execute("DROP TABLE s").rowcount == 0
```

## Semantics worth knowing

- **NULL and three-valued logic.** Any comparison or arithmetic with NULL gives NULL (`NULL = NULL` is NULL).
  `NULL AND FALSE` is FALSE, `NULL OR TRUE` is TRUE, `NOT NULL` is NULL. WHERE, HAVING and ON keep a row only
  when the condition is exactly TRUE. `x IN (...)` yields NULL if there is no match and x or any element is
  NULL; `NOT IN` negates that, so `3 NOT IN (1, NULL)` is NULL and filters the row out.
  Operands of AND/OR/NOT must be BOOL or NULL, otherwise `SQLError`.
- **`/` is always float.** `7 / 2` is `3.5` and `4 / 2` is `2.0`. `+ - * %` on two INTs stay INT; with a REAL
  operand the result is REAL. Division or modulo by zero raises `SQLError`.
- **Types are strict.** INT columns accept only ints (not floats, bools or text); REAL accepts ints and floats;
  TEXT only text; BOOL only TRUE/FALSE. Comparing mismatched types (`1 = 'a'`) is an `SQLError`, except that
  a NULL operand short-circuits to NULL. `||` needs TEXT operands.
- **NULL ordering.** NULL sorts as the smallest value: first in `ASC`, last in `DESC`. The sort is stable.
  ORDER BY accepts expressions, select-list aliases and 1-based ordinals.
- **Aggregates.** They ignore NULLs. `COUNT` of nothing is 0; `SUM/AVG/MIN/MAX` of nothing is NULL.
  An aggregate query without GROUP BY always returns exactly one row. With GROUP BY, groups appear in order
  of first appearance and NULL keys form one group. Non-aggregated columns must appear in GROUP BY.
- **Atomicity.** A failing statement changes nothing: a multi-row INSERT with one bad row inserts no rows; an
  UPDATE that violates a constraint (or divides by zero) on any row updates no rows. UPDATE uniqueness is judged
  on the final state, so `UPDATE p SET id = id + 1` works on keys 1, 2.
- **Transactions.** Single level. `BEGIN` inside a transaction, or `COMMIT`/`ROLLBACK` outside one, raises
  `SQLError`. `ROLLBACK` restores data and schema (created and dropped tables included). A statement that raises
  inside a transaction has no effect and the transaction stays open. Outside a transaction each statement is
  its own atomic unit.
- **Scan order.** Without ORDER BY rows come back in insertion order; joins give left-table order with
  right-table order inside it, and an unmatched LEFT JOIN row sits at its left position.

```python
from minisql import Database, SQLError

db = Database()
db.execute("CREATE TABLE emp (id INT PRIMARY KEY, name TEXT NOT NULL, dept_id INT, sal INT)")
db.execute("INSERT INTO emp VALUES (1,'ann',1,100),(2,'bob',1,200),(3,'cy',2,NULL),(4,'di',NULL,50)")

# three-valued logic and float division
res = db.execute("SELECT 7 / 2, 4 / 2, NULL AND FALSE, NULL = NULL, 3 NOT IN (1, NULL)")
assert res.rows == [(3.5, 2.0, False, None, None)]
assert db.execute("SELECT id FROM emp WHERE dept_id NOT IN (1, NULL)").rows == []

# NULL ordering: smallest value
assert db.execute("SELECT sal FROM emp ORDER BY sal").rows == [(None,), (50,), (100,), (200,)]
assert db.execute("SELECT sal FROM emp ORDER BY sal DESC").rows == [(200,), (100,), (50,), (None,)]

# aggregate over empty input still yields one row
assert db.execute("SELECT COUNT(*), SUM(sal) FROM emp WHERE id > 99").rows == [(0, None)]

# atomicity: second row duplicates a primary key, so nothing is inserted
try:
    db.execute("INSERT INTO emp VALUES (9,'x',1,1),(1,'dup',1,1)")
    raise AssertionError("expected SQLError")
except SQLError:
    pass
assert db.execute("SELECT COUNT(*) FROM emp").rows == [(4,)]

# transactions: rollback undoes data and schema; an error keeps the transaction open
db.execute("BEGIN")
db.execute("DELETE FROM emp")
db.execute("CREATE TABLE tmp (a INT)")
try:
    db.execute("SELECT 1 / 0")
except SQLError:
    pass
assert db.execute("SELECT COUNT(*) FROM emp").rows == [(0,)]   # still inside the transaction
db.execute("ROLLBACK")
assert db.execute("SELECT COUNT(*) FROM emp").rows == [(4,)]
try:
    db.execute("SELECT * FROM tmp")
    raise AssertionError("expected SQLError")
except SQLError:
    pass

# commit makes changes permanent
db.execute("BEGIN")
db.execute("UPDATE emp SET sal = 0 WHERE id = 4")
db.execute("COMMIT")
assert db.execute("SELECT sal FROM emp WHERE id = 4").rows == [(0,)]
```

## Errors

`SQLError` (a plain `Exception` subclass with a non-empty message) is raised for syntax errors, unknown
tables/columns/qualifiers, ambiguous columns, type errors, constraint violations (NOT NULL, PRIMARY KEY,
type rules), division by zero, bad transaction state, aggregate misuse, an empty statement, more than one
statement, a non-`str` argument, and over-deep nesting. After any `SQLError` the database is exactly as it was
before the statement and remains usable. As a last-resort safety net, an unexpected internal exception is
converted to `SQLError("internal error: ...")` instead of escaping; seeing that message means a bug.

```python
from minisql import Database, SQLError

db = Database()
db.execute("CREATE TABLE t (a INT PRIMARY KEY, b TEXT NOT NULL)")
bad = [
    "",                                         # empty input
    "SELECT 1; SELECT 2",                       # two statements
    "SELECT 1 +",                               # syntax error
    "SELECT zzz FROM t",                        # unknown column
    "INSERT INTO t VALUES (1.5, 'x')",          # REAL into INT
    "INSERT INTO t VALUES (1, NULL)",           # NOT NULL
    "SELECT 1 = 'a'",                           # type mismatch
    "SELECT 1 / 0",                             # division by zero
    "COMMIT",                                   # no transaction
    'SELECT "a"',                               # double-quoted identifiers unsupported
]
for sql in bad:
    try:
        db.execute(sql)
    except SQLError as e:
        assert str(e)
    else:
        raise AssertionError("no SQLError for " + repr(sql))

# deep nesting is rejected cleanly rather than overflowing the stack
try:
    db.execute("SELECT " + "(" * 10000 + "1" + ")" * 10000)
    raise AssertionError("expected SQLError")
except SQLError as e:
    print("SQLError:", e)       # prints: SQLError: expression nested too deeply
assert db.execute("SELECT COUNT(*) FROM t").rows == [(0,)]
```

## Running the tests

```
cd workspace
PYTHONPATH=src python -m unittest discover -s tests
```

`python run_tests.py` and `make test` run the same suite (see `run_tests.py` and `Makefile`). The README python
blocks above were extracted and executed with `PYTHONPATH=src` from `workspace/`.

## Known limitations

- **Nesting limits.** An expression with more than 400 open parentheses (`(NOT ` chains count double, so about 200
  deep) raises `SQLError("expression nested too deeply")`. An expression tree deeper than 1100
  levels, for example a chain of more than about 1100 `+` terms, raises `SQLError`. Valid SQL beyond these
  caps is rejected, by design, to guarantee no `RecursionError`.
- **Non-equality joins are O(n*m).** Only equality conditions are hash-joined; non-equi joins
  (`ON a.id < b.id`) and expression keys loop over all row pairs, and WHERE is applied after the join.
  Equality joins and 5,000-row scans/GROUP BY are fast; a 5,000 x 5,000 non-equi join takes tens of seconds.
- **Join types.** Only `[INNER] JOIN` and `LEFT [OUTER] JOIN`, both with `ON`. `RIGHT`, `FULL`, `CROSS` and
  `NATURAL` joins, `USING` and comma joins raise `SQLError`.
- **Long OR chains** over large tables are slow (each term is evaluated per row; there is no index or planner).
- **Join type errors are lazy on the hash path.** In a hash-joined equality join, the residual part of ON is
  only evaluated for key-matching pairs, so `ON a.id = b.id AND a.s > 5` (TEXT vs INT) can return rows or an empty
  result where the same condition written as a non-hash join raises `SQLError`.
- **Identifier/keyword scope.** Keywords are reserved and cannot be identifiers. Input is ASCII-oriented.
- **Naming of expressions.** A parenthesised plain column, `SELECT (id)`, is named `id` (the parser drops the
  parentheses). A select expression spanning a `--` comment keeps the comment text in its column name.
- Behaviour the brief leaves unspecified (for example `%` on negative numbers, `WHERE 1`, `ORDER BY` ordinals
  out of range) follows the implementation; see `docs/01_requirements.md` for the choices made.
- Tested on Python 3.13 only.
