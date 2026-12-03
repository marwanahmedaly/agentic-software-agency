# 05 Code review - minisql

Reviewer: code-reviewer. Python 3.13.1, Windows/Git Bash. All reproductions below were run by me with `cd /f/agency/workspace && PYTHONPATH=src python ...`; outputs are copied from real runs.

**Summary: BLOCKER 0 | MAJOR 1 | MINOR 3 (engine/parser) + 3 (test suite) | SUSPICION 2**

Suite state: `PYTHONPATH=src python -m unittest discover -s tests` -> `Ran 315 tests in 6.318s` / `OK` (matches ci_report.md: 315 run, 0 failures). The CI claim is true. The CI report does not contain mutation or README checks (it says so itself).

---

## Findings

### F1 - MAJOR - valid expressions rejected by the nesting/length caps (parser.py:20-21, 90-103)
Owner: parser-engineer (design owner: architect for the numbers).

The brief only requires that deep input raise `SQLError`; it does not allow rejecting *valid* SQL at modest sizes. The parser rejects valid statements at 41 parenthesis levels and at 201 operator terms.

```
PYTHONPATH=src python -c "
from minisql import Database, SQLError
db=Database()
def r(s):
    try: return db.execute(s).rows
    except SQLError as e: return 'SQLError: '+str(e)
for n in (40,41,50,100): print('paren',n, r('SELECT '+'('*n+'1'+')'*n))
for n in (200,201,300,1000): print('plus',n, r('SELECT '+'+'.join(['1']*n)))
print('AND x300', r('SELECT '+' AND '.join(['TRUE']*300)))
print('-( x39', r('SELECT '+'-('*39+'1'+')'*39))
print('NOT-paren x21', r('SELECT '+'(NOT '*21+'TRUE'+')'*21))
"
```
Observed:
```
paren 40 [(1,)]
paren 41 SQLError: expression nested too deeply
paren 50 SQLError: expression nested too deeply
paren 100 SQLError: expression nested too deeply
plus 200 [(200,)]
plus 201 SQLError: expression too deeply nested
plus 300 SQLError: expression too long or deeply nested
plus 1000 SQLError: expression too long or deeply nested
AND x300 SQLError: expression too long or deeply nested
-( x39 SQLError: expression nested too deeply
NOT-paren x21 SQLError: expression nested too deeply
```
Expected: `SELECT ((((1))))` at 50/100 levels and a 300-term `1+1+...` are syntactically valid and should return a Result. Realistic trigger: generated `WHERE id = 1 OR id = 2 OR ...` with 300 terms. `-(`/`(NOT ` each cost 2 nest units, so those nest only about 20 deep.
Positive: 10,000 and 100,000 levels give a clean `SQLError` ("expression nested too deeply"), never `internal error:`; also verified `SELECT ((((1))))` x35 inside 500 Python frames -> ok, at 900+ frames -> `SQLError: statement too deeply nested` (no raw RecursionError).
Suggested fix: make `compile_expr`/`node_key`/the parser iterative (or at least raise the chain cap to what compile_expr's recursion can take, about 2 frames per level, ~400, and the paren cap to ~80 with ~9 frames per paren level), and count `-(` as one level. Failing that, document the limits in 06_usage.md.

### F2 - MINOR - hash-join path swallows type errors that the nested-loop path raises (query.py:106-124)
Owner: engine-engineer.
```
PYTHONPATH=src python -c "
from minisql import Database, SQLError
d=Database()
for s in ['CREATE TABLE a (id INT, s TEXT)','CREATE TABLE b (id INT, s TEXT)',
          \"INSERT INTO a VALUES (1,'x'),(2,'y')\",\"INSERT INTO b VALUES (7,'z')\"]: d.execute(s)
for q in ['SELECT * FROM a JOIN b ON a.id = b.id AND a.s > 5',
          'SELECT * FROM a JOIN b ON a.id + 0 = b.id AND a.s > 5']:
    try: print(q, d.execute(q).rows)
    except SQLError as e: print(q, 'SQLError', e)
"
```
Observed: first -> `[]`; second -> `SQLError cannot compare text with num`. Same logical ON clause, different outcome, depending on whether an equality happens to be hash-eligible: the residual is evaluated only for key-matching pairs. The same holds for `LEFT JOIN` (rows come back null-extended instead of erroring). Brief: type mismatch in a comparison is an `SQLError`. Low likelihood in a hidden suite, but it is a semantic fork in the implementation. Fix: evaluate the residual type-check eagerly (e.g. dry-run on first pair) or document it.

### F3 - MINOR - words outside the brief's grammar are reserved and cannot be identifiers (lexer.py:9-14)
Owner: parser-engineer.
```
PYTHONPATH=src python -c "
from minisql import Database, SQLError
for n in ('full','right','using','cross','natural'):
    try: Database().execute('CREATE TABLE t (%s INT)'%n); print(n,'ok')
    except SQLError as e: print(n, e)
"
```
Observed: `syntax error: expected identifier, found 'full'` (same for right/using/cross; `natural` as a table name also fails). Brief: identifiers are `[A-Za-z_][A-Za-z0-9_]*`; only the listed keywords are in the grammar. `CROSS RIGHT FULL NATURAL USING` are not in the grammar, so reserving them only breaks plausible column names (`full`, `right`). Fix: drop those five from KEYWORDS (the unsupported joins then fail with a syntax error anyway).

### F4 - MINOR - non-equi / expression-key joins are O(n*m) Python loops (query.py:94-105)
Owner: engine-engineer. Only the brief's equality join bar is binding, so this is a quality note.
```
PYTHONPATH=src python -c "
from minisql import Database
import time
d=Database(); d.execute('CREATE TABLE p (id INT PRIMARY KEY, g INT)')
d.execute('INSERT INTO p VALUES '+','.join('(%d,%d)'%(i,i%50) for i in range(5000)))
t=time.time(); d.execute('SELECT * FROM p x JOIN p y ON x.id < y.id WHERE y.id < 600 AND x.id<600'); print(round(time.time()-t,1))
"
```
Observed: 44.5 s (5000x5000 pairs; WHERE is applied after the join). Also `ON p.id = q.id + 0` on 1,000x1,000 took 1.5 s and `ON p.id = q.id OR p.id = 0` took 2.0 s (both under the 10 s bar). Equality joins on 5,000 rows: 0.013 s; GROUP BY 5,000 rows 0.003 s; ORDER BY 0.009 s. Fix (optional): no pushdown is required by the brief; just note it.

### S1 - SUSPICION - parenthesised column reference gets the declared name (parser.py:450-476, query.py:183)
Owner: parser-engineer / architect decision.
`SELECT (id), ((id)) FROM a` -> columns `['id', 'id']`. Brief: a *plain* column reference -> declared name; any other expression -> exact source text, which could mean `(id)`. The parser drops parentheses, so the text rule never sees them. Ambiguous brief; tests/README lists this as untested. Not proven wrong.

### S2 - SUSPICION - column-name source text includes comments/newlines (parser.py:285-289)
`SELECT 1 -- c\n + 1` -> column name `'1 -- c\n + 1'`. "Comment is whitespace" and "exact source text" collide; unlikely to be tested.

---

## Test-suite findings (owner: qa-engineer)
Method: I applied 55 hand-made mutants to a scratch copy of `src` (in the scratchpad dir, not the workspace) and ran the suite. Almost all were killed (comparison operators, NULL ordering, 3VL, INT/bool/float coercion, `/` floor, AVG/COUNT/SUM NULL rules, LIKE case, LEFT JOIN, LIMIT/OFFSET, DISTINCT, multi-key ORDER BY, swap semantics, dup PK in one INSERT, UPDATE PK uniqueness, rowcounts, rollback, shallow snapshot/clone aliasing, ambiguity, name casing/whitespace). The ones that survived the **full** 315-test suite:

### T1 - MINOR - NULL join keys in the hash-join path are untested
Mutants: remove `if None in vals: continue` (query.py:110) / replace `if None not in vals:` by `if True:` (query.py:116) -> full suite still `OK`. A `NULL = NULL` join match (a 3VL MUST) in an equality join would go undetected. Fix: add a test with NULL keys on both sides for INNER and LEFT equality joins.

### T2 - MINOR - nesting/length limits are effectively untested
Setting `MAX_NEST = 4000` or `MAX_EXPR_DEPTH = 2000` -> suite `OK` (nothing checks a rejection); and nothing asserts that 41..300 parentheses or 201..1000 terms are accepted (F1 is invisible). ROB_07/08/09 accept "Result or SQLError" for every large case, only ROB_09b (30 terms) and 10 levels assert success. Lowering to 4 / 20 is caught (errors=2 / errors=1). Fix: add an assertion that a decent depth (e.g. 30 parens, 150-term chain) works, and keep the "Result-or-SQLError" check for the huge cases.

### T3 - MINOR - tests assert behaviour the brief does not specify
They are labelled DERIVED in tests/README.md, so honest, but each would fail a conforming implementation that chose differently: `ORDER BY 0`/`2`/`-1` must be errors (ordering ORD_07); unary plus rejected (ERR_01b/04); `UPDATE ... SET x = COUNT(*)` is an error (AGG_10); `SELECT b FROM em GROUP BY a` on an empty table is an error (AGG_08b); `CROSS JOIN`/`RIGHT JOIN`/`USING` raise SQLError (JOIN_10) - this one is defensible. Also test README line 145-146 still says the suite "has not been run by its author", which is stale (315 pass).

Survivors that are not gaps: `hash_key` returning `v` (bool/int collision) cannot be reached because a column/expression never mixes bool and int; `modulo by zero` explicit check removed (Python `ZeroDivisionError` is caught and mapped, equivalent); the 4,000-digit lexer cap (Python raises `ValueError`, also mapped); `HAVING` without aggregates and `WHERE 1` raising (both unspecified by the brief).

---

## Brief requirements that the suite would NOT catch if broken
- NULL equality-join keys (T1).
- Acceptance of moderately deep parentheses / long chains (T2); any tightening of the caps below 30 levels is caught only by ROB_09b/10-level tests.
- Anything in tests not exercised by the 12,000 fuzz inputs is assumed fine; fuzz only checks "no non-SQLError".

## Checked and found OK (each with a run)
- Depth: 10,000 and 100,000 nested `(`, 10,000 `NOT `, `SELECT 1 WHERE ((((...` -> `SQLError`, none start with `internal error:`; deep Python stack handled.
- Result names: `v  *  2` keeps spacing; `COUNT(*)`, `count ( * )`, `sum(id)` keep source text; plain column uses declared casing (`Id`, `Name`), qualified `t.ID` -> `Id`; `AS ID` keeps alias casing; `*` uses declared names.
- Transactions: ROLLBACK undoes CREATE+DROP+INSERT; failed statements inside a txn leave it open (COMMIT afterwards succeeds); BEGIN inside txn / COMMIT or ROLLBACK outside -> SQLError; rolled-back state not aliased (re-INSERT of same PK works).
- Atomicity: duplicate PK inside one multi-row INSERT -> error, 0 rows added; bad second row -> 0 added; UPDATE swap `SET a=b, b=a` -> (2,1); `UPDATE t SET id=id+1` allowed (final-state uniqueness); `SET id=1` collision -> error, table unchanged; mid-update error -> unchanged.
- Types: `4/2`=2.0, `7/2`=3.5, INT column rejects 1.5/TRUE/'x'; REAL stores float (1 -> 1.0); non-str input (None, 5, bytes, list) -> `SQLError`; `1 + 'a'`, `1 < 'a'`, `1 = TRUE`, `'a' || 1`, `1 AND 1` -> SQLError; `1 % 0`, `1/0.0` -> SQLError.
- 3VL, IN/NOT IN with NULL (`1 NOT IN (2,NULL)`=NULL), LIKE case-sensitivity and metacharacters (`'a.c' LIKE 'a.c'` T, `'abc' LIKE 'a.c'` F, `[`), BETWEEN incl. NULL bounds, NULL ordering ASC/DESC, stable sort, multi-key sort, DISTINCT with NULLs, GROUP BY NULL group, empty-input aggregates (one row, COUNT=0, rest NULL), aggregates rejected in WHERE/ON/nested/GROUP BY/UPDATE/INSERT, non-grouped column error, `ORDER BY` alias/ordinal/aggregate, LEFT JOIN ON-vs-WHERE, duplicate matches, ambiguity, self-join with aliases, original name invalid after alias, LIMIT/OFFSET.
- Result isolation: mutating returned `rows`/`columns` does not change a later SELECT; deleting rows after SELECT does not change the held Result.
- Hash join equals nested loop on 1,000x1,000 (1000 vs 1000 rows, same counts, 1999 for the OR case).
- Random token-soup fuzz, 30,000 inputs against a table: 0 escaped exceptions, 0 `internal error:` messages.
- `sqlite3`: 0 hits in `workspace/src` and `workspace/tests` (case-insensitive grep). It appears in docs (brief, 01, 02, ci_report) as prose only.

## Not checked
- README examples (no `workspace/README.md` exists yet at review time: directory listing shows only docs, Makefile, pyproject.toml, run_tests.py, src, tests) and `docs/06_usage.md`.
- Full mutation testing (only my 55 hand mutants, robustness/performance test files excluded from the first 28 of them).
- LIKE worst-case backtracking time, very long IN lists, `-W error`/`-X dev`, Python 3.11/3.12 (ran only 3.13.1), thread safety.
- Contents of test_ast_contract.py beyond skimming (it pins the design's AST shapes).
