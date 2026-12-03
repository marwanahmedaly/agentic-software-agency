# minisql usage guide

Companion to `workspace/README.md`. All snippets run with `PYTHONPATH=src` from `workspace/`; the outputs
shown were produced by running them against the implementation.

## 1. The API in one page

```python
from minisql import Database, SQLError, Result
db = Database()
res = db.execute("SELECT 1 + 1 AS two")
print(res)
```

Output:

```
Result(columns=['two'], rows=[(2,)], rowcount=1)
```

- One statement per call, optional trailing `;`. Two statements, an empty string, or a comment-only string raise `SQLError`.
- `Result.rows` is a new list of tuples every call; modify it freely.
- `Database` instances share nothing.

## 2. Worked session

```python
from minisql import Database, SQLError

db = Database()
for s in [
    "CREATE TABLE dept (id INT PRIMARY KEY, dname TEXT)",
    "INSERT INTO dept VALUES (1,'eng'),(2,'ops'),(3,'hr')",
    "CREATE TABLE emp (id INT PRIMARY KEY, name TEXT NOT NULL, dept_id INT, sal INT)",
    "INSERT INTO emp VALUES (1,'ann',1,100),(2,'bob',1,200),(3,'cy',2,NULL),(4,'di',NULL,50)",
]:
    print(db.execute(s))
for s in [
    "SELECT e.name, d.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id",
    "SELECT d.dname, COUNT(e.id) AS n, SUM(e.sal) AS total FROM dept d "
    "LEFT JOIN emp e ON e.dept_id = d.id GROUP BY d.dname HAVING COUNT(e.id) >= 0 ORDER BY n DESC, d.dname",
    "SELECT name, sal FROM emp ORDER BY sal",
    "SELECT name, sal FROM emp ORDER BY sal DESC",
    "SELECT 7 / 2, 4 / 2, NULL AND FALSE, NULL = NULL, 3 NOT IN (1, NULL)",
    "SELECT 1/0",
    "SELECT * FROM nope",
    "SELECT 1 +",
    "INSERT INTO emp VALUES (9,'x',1,1),(1,'dup',1,1)",
    "SELECT COUNT(*) FROM emp",
]:
    try:
        print(db.execute(s))
    except SQLError as e:
        print("SQLError:", e)
```

Output:

```
Result(columns=[], rows=[], rowcount=0)
Result(columns=[], rows=[], rowcount=3)
Result(columns=[], rows=[], rowcount=0)
Result(columns=[], rows=[], rowcount=4)
Result(columns=['name', 'dname'], rows=[('ann', 'eng'), ('bob', 'eng'), ('cy', 'ops'), ('di', None)], rowcount=4)
Result(columns=['dname', 'n', 'total'], rows=[('eng', 2, 300), ('ops', 1, None), ('hr', 0, None)], rowcount=3)
Result(columns=['name', 'sal'], rows=[('cy', None), ('di', 50), ('ann', 100), ('bob', 200)], rowcount=4)
Result(columns=['name', 'sal'], rows=[('bob', 200), ('ann', 100), ('di', 50), ('cy', None)], rowcount=4)
Result(columns=['7 / 2', '4 / 2', 'NULL AND FALSE', 'NULL = NULL', '3 NOT IN (1, NULL)'], rows=[(3.5, 2.0, False, None, None)], rowcount=1)
SQLError: division by zero
SQLError: no such table: nope
SQLError: syntax error: expected an expression, found end of input
SQLError: duplicate PRIMARY KEY value
Result(columns=['COUNT(*)'], rows=[(4,)], rowcount=1)
```

Note the last line: the failed multi-row INSERT left the table at 4 rows. Error message texts are informational,
not a stable contract; test for the exception type.

## 3. Result column names

Alias if given; plain column reference gives the declared name (unqualified, `CREATE TABLE` casing); any other
expression gives its source text trimmed (`COUNT(*)`, `a+1` stays `a+1`). `*` expands to all FROM tables in order,
`t.*` to one table. A table given an alias must be referred to by the alias.

## 4. Error model checklist

Raises `SQLError`: syntax errors; unknown table/column/qualifier; ambiguous unqualified column in a join;
duplicate table or column in DDL; more than one PRIMARY KEY; type-rule violations; NOT NULL / PRIMARY KEY
violations; wrong value count; column references in VALUES; non-BOOL operand to AND/OR/NOT; comparing or
doing arithmetic on incompatible types; division or modulo by zero; aggregates in WHERE/ON or nested; a
non-grouped column in an aggregate query; bad LIMIT/OFFSET; bad transaction state; non-`str` input; excessive nesting.

## 5. Transactions

`BEGIN` / `COMMIT` / `ROLLBACK`, single level. Rollback restores data and schema. A failing statement inside a
transaction is undone alone and the transaction stays open. Examples are in README "Semantics worth knowing".

## 6. Performance notes

Equality joins use a hash join; WHERE scans and GROUP BY on 5,000 rows are well within the brief's 2 s bar
(the code review measured about 0.01 s for the join and GROUP BY on 5,000 rows). Non-equality joins and
expression-keyed joins are nested loops: O(n*m).

## 7. Limits and unsupported features

- Nesting: more than 400 open parentheses, or an expression tree deeper than 1100 levels (for example more
  than about 1100 chained `+` terms), raises `SQLError`. Limit boundaries verified: 400 parentheses and a
  1100-term `+` chain run; 401 parentheses and a 1200-term chain raise `SQLError`.
- Joins: only `[INNER] JOIN ... ON` and `LEFT [OUTER] JOIN ... ON`. `RIGHT`, `FULL`, `CROSS`, `NATURAL` raise
  `SQLError("unsupported join type ...")`; `USING` and comma joins raise a syntax-error `SQLError`.
- Non-equi joins are O(n*m); very long OR chains over big tables are slow.
- Not supported: double-quoted identifiers, ALTER, CREATE INDEX, subqueries, UNION, ESCAPE in LIKE, nested
  transactions, unary plus.
- See README "Known limitations" for the remaining notes.
