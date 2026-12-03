# minisql - Technical design

Inputs: `00_client_brief.md` (binding), `01_requirements.md` (R-/AC-/A- ids). Python 3.11+, stdlib only. The string `sqlite3` must not appear anywhere under `workspace/src/`.
Two engineers build from this file without talking: **parser-engineer first** (lexer.py, parser.py, ast_nodes.py), **engine-engineer second** (everything else). Where this file gives an exact name, field or signature it is a contract; do not rename.

## Module layout

All files live in `workspace/src/minisql/`. Dependency direction: `lexer <- parser -> ast_nodes`; `parser -> errors`; the engine depends on `ast_nodes` and `errors`, and never on `lexer`/`parser` except `database.py` calling `parser.parse`.

| File | Owner | Single responsibility |
|---|---|---|
| `errors.py` | engine-engineer | `SQLError` (exact text below). **Must exist before the parser is tested** (see Risks R3). |
| `lexer.py` | parser-engineer | SQL text -> `list[Token]` |
| `ast_nodes.py` | parser-engineer | Frozen dataclasses of the AST (section AST). Pure data, no logic besides tiny helpers listed there |
| `parser.py` | parser-engineer | Tokens -> `Statement`; syntax validation; depth limits |
| `result.py` | engine-engineer | `Result` dataclass |
| `values.py` | engine-engineer | Value model: type classes, 3VL, comparison, arithmetic, `||`, LIKE matcher, hash/sort keys |
| `storage.py` | engine-engineer | `Column`, `Table`, `Storage` (catalog, PK index, snapshot/restore, fingerprint), value coercion to column types |
| `expr_eval.py` | engine-engineer | `Scope`/name resolution, `compile_expr` (AST -> closure), aggregate discovery, structural `node_key` |
| `aggregates.py` | engine-engineer | `compute_aggregate` over a list of rows |
| `query.py` | engine-engineer | SELECT pipeline (join, where, group, having, projection, distinct, order, limit) |
| `executor.py` | engine-engineer | `execute_statement`: dispatch, DDL, INSERT/UPDATE/DELETE (validate-then-commit) |
| `database.py` | engine-engineer | `Database` (execute, transaction state, last-resort exception net) |
| `__init__.py` | engine-engineer | `from .database import Database`; `from .errors import SQLError`; `from .result import Result`; `__all__ = ["Database", "SQLError", "Result"]` |

File-ownership summary (same as team protocol): parser-engineer = `lexer.py`, `parser.py`, `ast_nodes.py`; engine-engineer = every other file in `src/minisql/`; qa-engineer = `workspace/tests/**`; devops-engineer = `run_tests.py`, `Makefile`, `pyproject.toml`, `docs/ci_report.md`.

### errors.py (exact content contract)
```python
class SQLError(Exception):
    """The only exception type that may escape Database.execute."""
    def __init__(self, message: str = "SQL error") -> None:
        super().__init__(message or "SQL error")   # message is never empty (R-ERR-01)
```
The parser imports it with exactly: `from .errors import SQLError`.

### Public signatures

lexer.py
```python
KEYWORDS: frozenset[str]                       # uppercase, see Tokens
@dataclass(frozen=True, slots=True)
class Token:
    kind: str                                  # "KW" | "IDENT" | "INT" | "REAL" | "STRING" | "OP" | "EOF"
    value: str | int | float | None            # see Tokens
    pos: int                                   # index of first char in the source string
    end: int                                   # index one past the last char
def tokenize(sql: str) -> list[Token]          # always ends with exactly one EOF token; raises SQLError
```
parser.py
```python
MAX_NEST: int = 40            # recursion-bearing nesting (parens, NOT, unary minus, aggregate argument)
MAX_EXPR_DEPTH: int = 200     # depth of any finished expression tree (also caps left-assoc chains)
def parse(sql: str) -> Statement              # raises SQLError only; never any other exception type
```
`parse` wraps its whole body: `except RecursionError: raise SQLError("statement too deeply nested")`. Any other non-SQLError exception is a bug, not to be masked inside the parser.

database.py
```python
class Database:
    def __init__(self) -> None
    def execute(self, sql: str) -> Result      # only SQLError may escape
```
result.py
```python
@dataclass
class Result:
    columns: list[str]
    rows: list[tuple]
    rowcount: int
```
executor.py / query.py
```python
def execute_statement(stmt: Statement, storage: Storage) -> Result     # not Begin/Commit/Rollback (database.py handles those)
def run_select(stmt: Select, storage: Storage) -> Result
```
values.py
```python
def type_class(v: object) -> str                       # "null" | "bool" | "num" | "text"; bool tested BEFORE int
def compare(op: str, a: object, b: object) -> bool | None   # op in = <> < <= > >=; NULL short-circuits to None; type mix -> SQLError
def and3(a: bool | None, b: bool | None) -> bool | None      # operands already type-checked by caller helper check_bool
def or3(a: bool | None, b: bool | None) -> bool | None
def not3(a: bool | None) -> bool | None
def check_bool(v: object) -> bool | None               # returns v if bool/None else SQLError
def arith(op: str, a: object, b: object) -> int | float | None   # op in + - * / %
def negate(a: object) -> int | float | None
def concat(a: object, b: object) -> str | None
def like(value: object, pattern: object) -> bool | None
def like_match(text: str, pattern: str) -> bool        # iterative, no regex (see Value model)
def hash_key(v: object) -> object                      # key for grouping / DISTINCT / COUNT(DISTINCT) / hash join
def sort_key(v: object) -> tuple                       # NULL smallest
```
storage.py
```python
@dataclass(frozen=True, slots=True)
class Column:
    name: str                  # declared casing
    type_name: str             # "INT" | "REAL" | "TEXT" | "BOOL"
    primary_key: bool
    not_null: bool             # True when primary_key is True
class Table:
    name: str                  # declared casing
    columns: tuple[Column, ...]
    col_index: dict[str, int]  # lowercase column name -> position
    pk_index: int | None
    rows: list[tuple]          # insertion order; each row is a tuple of len(columns); values are immutable scalars
    pk_keys: set               # set of PK values present in rows (empty set if pk_index is None)
    def clone(self) -> "Table"             # new Table object, new rows list, new pk_keys set; Column objects shared (immutable)
class Storage:
    tables: dict[str, Table]               # key = lowercase table name
    def get(self, name: str) -> Table      # SQLError("no such table") if missing; lookup is case-insensitive
    def create(self, name: str, columns: tuple[Column, ...]) -> None   # SQLError if exists
    def drop(self, name: str) -> None      # SQLError if missing
    def snapshot(self) -> dict[str, Table] # deep-enough copy: every Table.clone()
    def restore(self, snap: dict[str, Table]) -> None   # self.tables = snap (snap is then owned by Storage; caller drops its reference)
    def fingerprint(self) -> tuple         # hashable canonical dump: sorted (lower name, name, columns, tuple(rows)); for tests
def coerce_value(col: Column, value: object) -> object   # type rules R-DML-01..05; returns stored value or raises SQLError
```
expr_eval.py
```python
Evaluator = Callable[[Sequence[object]], object]
@dataclass(frozen=True, slots=True)
class Source:
    binding: str                           # (alias or table name).lower()
    table_name: str                        # declared table name
    columns: tuple[Column, ...]
    offset: int                            # index of this table's first column in the flat joined row
class Scope:
    sources: list[Source]
    width: int                             # total columns
    def add(self, table: Table, alias: str | None) -> Source   # SQLError on duplicate binding
    def resolve(self, table: str | None, name: str) -> int     # flat index; SQLError unknown/ambiguous/unknown qualifier
    def column_at(self, index: int) -> Column
@dataclass
class GroupContext:
    scope: Scope
    key_slots: dict[tuple, int]            # node_key of GROUP BY expr -> absolute index in pseudo-row
    agg_slots: dict[tuple, int]            # node_key of Aggregate -> absolute index in pseudo-row
def compile_expr(expr: Expr, scope: Scope, group: GroupContext | None = None) -> Evaluator
def node_key(expr: Expr, scope: Scope) -> tuple     # structural key; ColumnRef -> ("col", resolved_index); Literal -> ("lit", type(value).__name__, value)
def walk(expr: Expr) -> Iterator[Expr]              # ITERATIVE pre-order traversal (explicit stack)
def collect_aggregates(expr: Expr) -> list[Aggregate]   # outermost aggregates in walk order; SQLError if an Aggregate contains another
def contains_aggregate(expr: Expr) -> bool
def is_true(v: object) -> bool                      # True only for `v is True`; None/False -> False; any other value -> SQLError (A3)
```
aggregates.py
```python
def compute_aggregate(func: str, distinct: bool, arg: Evaluator | None, rows: Sequence[Sequence[object]]) -> object
```

## Tokens and grammar (EBNF)

### Tokens (lexer.py)
Input is scanned left to right in one pass (no recursion). **ASCII only**: never use `str.isdigit/isalpha/isalnum/isspace` (they accept Unicode); test against explicit ranges.
- Whitespace (skipped): space, `\t`, `\n`, `\r`, `\x0b`, `\x0c`. `--` up to (not including) `\n` or end of input is whitespace, except inside a string. Any other character outside a string/comment (NUL, non-ASCII, `"`, `@`, `#`, `\`, `?`, `:`, `!` not followed by `=`, lone `|`, `[`, `{`...) -> `SQLError("unexpected character ...")`.
- `IDENT`: `[A-Za-z_][A-Za-z0-9_]*`; `value` = text as written (case preserved; consumers lowercase for matching). If its uppercase form is in `KEYWORDS` the kind is `KW` and `value` is the UPPERCASE keyword.
- `KEYWORDS` (reserved, exactly): `SELECT DISTINCT FROM WHERE GROUP BY HAVING ORDER ASC DESC LIMIT OFFSET JOIN INNER LEFT OUTER CROSS RIGHT FULL NATURAL USING ON AS AND OR NOT IS NULL IN LIKE BETWEEN TRUE FALSE CREATE TABLE DROP INSERT INTO VALUES UPDATE SET DELETE BEGIN COMMIT ROLLBACK`.
  `CROSS RIGHT FULL NATURAL USING` MUST be reserved: otherwise `FROM emp RIGHT JOIN dept ON ...` would parse as table `emp` with bare alias `RIGHT` followed by an INNER JOIN and wrongly succeed. Being KW tokens they cannot be aliases, so all such joins fail in the grammar (required `SQLError`).
  Deliberately NOT reserved (contextual, plain IDENT): `INT REAL TEXT BOOL PRIMARY KEY COUNT SUM AVG MIN MAX` (so columns called `key`, `text`, `count` work).
- `INT`: `[0-9]+` -> `value` = Python `int`. Digit runs longer than 4000 chars: `SQLError` (avoids CPython's int-conversion `ValueError`; also catch `ValueError` and re-raise `SQLError`).
- `REAL`: `[0-9]+ "." [0-9]+` -> `float`; non-finite result -> `SQLError`. Forms `.5`, `5.`, `1e5`, `0x10`, `1.2.3` are NOT numbers: they lex as pieces (`.`, `5`, IDENT `e5`, ...) and fail in the parser. A letter immediately following a number is not an error in the lexer.
- `STRING`: `'` ... `'`, `''` = one quote, no other escapes, may contain any char incl. newline/`--`/non-ASCII; `value` = decoded text. Unterminated -> `SQLError`. Scan with `str.find("'", i)` loops (1 MB strings must be linear).
- `OP` values: `( ) , ; . * + - / % = <> != < <= > >= ||`. Longest match (`<=`, `<>`, `>=`, `!=`, `||` before `<`, `>`, ...).
- `EOF`: appended once, `pos == end == len(sql)`.

### Grammar
Terminals in quotes are keywords or OPs (keywords matched case-insensitively via the KW token; contextual words matched as IDENT with `value.upper()`).
```ebnf
statement   = ( select | insert | update | delete | create | drop
              | "BEGIN" | "COMMIT" | "ROLLBACK" ) [ ";" ] EOF ;          (* exactly one optional ';' *)

create      = "CREATE" "TABLE" ident "(" coldef { "," coldef } ")" ;
coldef      = ident type { "PRIMARY" "KEY" | "NOT" "NULL" } ;            (* each constraint at most once, any order; else error *)
type        = IDENT(INT | REAL | TEXT | BOOL) ;                          (* anything else -> error *)
drop        = "DROP" "TABLE" ident ;
insert      = "INSERT" "INTO" ident [ "(" ident { "," ident } ")" ]
              "VALUES" tuple { "," tuple } ;
tuple       = "(" expr { "," expr } ")" ;
update      = "UPDATE" ident "SET" assign { "," assign } [ "WHERE" expr ] ;
assign      = ident "=" expr ;
delete      = "DELETE" "FROM" ident [ "WHERE" expr ] ;

select      = "SELECT" [ "DISTINCT" ] item { "," item }
              [ "FROM" tref { join } ]
              [ "WHERE" expr ]
              [ "GROUP" "BY" expr { "," expr } ]
              [ "HAVING" expr ]
              [ "ORDER" "BY" order { "," order } ]
              [ "LIMIT" INT [ "OFFSET" INT ] ] ;                         (* literals only: LIMIT -1 / 1+1 / 'a' / OFFSET alone -> error *)
item        = "*" | ident "." "*" | expr [ "AS" ident ] ;               (* alias only with AS; alias is a plain IDENT *)
tref        = ident [ [ "AS" ] ident ] ;                                 (* bare alias must be an IDENT, never a KW *)
join        = [ "INNER" ] "JOIN" tref "ON" expr
            | "LEFT" [ "OUTER" ] "JOIN" tref "ON" expr ;
order       = expr [ "ASC" | "DESC" ] ;
ident       = IDENT ;                                                    (* KW tokens are not identifiers *)

(* expression ladder, loosest -> tightest *)
expr        = or_expr ;
or_expr     = and_expr { "OR" and_expr } ;                               (* left-assoc *)
and_expr    = not_expr { "AND" not_expr } ;
not_expr    = "NOT" not_expr | comparison ;
comparison  = concat { cmp_tail } ;                                      (* left-assoc loop: 1 < 2 < 3 parses as (1<2)<3 *)
cmp_tail    = ( "=" | "<>" | "!=" | "<" | "<=" | ">" | ">=" ) concat
            | "IS" [ "NOT" ] "NULL"
            | [ "NOT" ] "IN" "(" expr { "," expr } ")"                   (* empty list -> error *)
            | [ "NOT" ] "LIKE" concat
            | [ "NOT" ] "BETWEEN" concat "AND" concat ;                  (* bounds parsed at concat level, so this AND is not the boolean AND *)
concat      = additive { "||" additive } ;
additive    = term { ( "+" | "-" ) term } ;
term        = unary { ( "*" | "/" | "%" ) unary } ;
unary       = "-" unary | primary ;                                      (* no unary plus *)
primary     = INT | REAL | STRING | "TRUE" | "FALSE" | "NULL"
            | "(" expr ")"
            | aggregate
            | ident [ "." ident ] ;
aggregate   = IDENT(COUNT|SUM|AVG|MIN|MAX) "(" ( "*" | [ "DISTINCT" ] expr ) ")" ;
```
Parser rules not expressible in EBNF:
1. An IDENT followed by `(` is a function call: name uppercase must be COUNT/SUM/AVG/MIN/MAX, else `SQLError("unknown function")`. `*` argument only for COUNT; `DISTINCT` only for COUNT (`SUM(DISTINCT x)` -> error); exactly one argument; `COUNT()` -> error. An aggregate name without `(` is an ordinary column name.
2. `!=` is normalised to `<>` in the AST.
3. In the `cmp_tail` loop, `NOT` is consumed only when the next token is `IN`/`LIKE`/`BETWEEN`; otherwise it is left unconsumed (and the statement fails as a syntax error).
4. After the statement body: optionally one `;`, then the next token must be EOF. Blank/comment-only input (first token EOF) -> `SQLError("empty statement")`; `;` alone -> error.
5. `select` with no `FROM` may not have joins (grammar already forbids). `*`/`t.*` detection: item starts with OP `*`, or IDENT `.` `*`.
6. **Depth rules (no RecursionError, R-ERR-03).** The parser keeps `self.nest`; it is incremented on entering: a parenthesised expression, `NOT` operand, unary-minus operand, aggregate argument, IN-list/VALUES element parse; when `self.nest > MAX_NEST (40)` raise `SQLError("expression nested too deeply")`; decremented on exit (use try/finally). Worst case per level is ~10 Python frames (the nine-rung ladder), so 40 levels stay far below the default recursion limit of 1000. Left-associative chains (`1+1+1...`, `a OR a OR ...`) are loops, not recursion, but the tree they build is deep; each loop counts iterations and raises when a single chain exceeds `MAX_EXPR_DEPTH (200)`. After a statement is parsed, `parse` verifies with an **iterative** traversal (explicit stack) that no expression tree is deeper than `MAX_EXPR_DEPTH`, else `SQLError`. The limits are deliberately low: the brief demands only "a Result or SQLError".
7. Never use `re` with unbounded recursion-prone constructs; token list size is linear in input.

## AST

File `ast_nodes.py`. Every node is `@dataclass(frozen=True, slots=True)` (default `eq=True` gives hashability). **Sequences are `tuple`, never `list`.** Names are stored exactly as written in the SQL (case preserved); consumers lowercase for matching. `Expr` and `Statement` are type aliases (`Expr = Union[...]`, `Statement = Union[...]`), not base classes. Expression nodes carry NO source position (so structural `==` ignores layout).

Expression nodes
| Class | Fields | Invariants |
|---|---|---|
| `Literal` | `value: int \| float \| str \| bool \| None` | `42`->int, `3.14`->float, strings decoded, `TRUE/FALSE`->bool, `NULL`->None. Negative numbers are NOT literals: `-5` is `Unary("-", Literal(5))`. Beware `Literal(True) == Literal(1)` is True in Python; engine uses `node_key` (which includes the type name) for structural comparison |
| `ColumnRef` | `table: str \| None`, `name: str` | `t.c` -> table="t", name="c"; bare `c` -> table=None |
| `Unary` | `op: str`, `operand: Expr` | `op` is `"-"` or `"NOT"` |
| `Binary` | `op: str`, `left: Expr`, `right: Expr` | `op` in `"OR" "AND" "=" "<>" "<" "<=" ">" ">=" "||" "+" "-" "*" "/" "%"` (never `"!="`). Left-assoc chains nest to the left |
| `IsNull` | `operand: Expr`, `negated: bool` | `negated=True` for `IS NOT NULL` |
| `InList` | `operand: Expr`, `items: tuple[Expr, ...]`, `negated: bool` | `len(items) >= 1` |
| `Like` | `operand: Expr`, `pattern: Expr`, `negated: bool` | |
| `Between` | `operand: Expr`, `low: Expr`, `high: Expr`, `negated: bool` | |
| `Aggregate` | `func: str`, `arg: Expr \| None`, `distinct: bool` | `func` in `"COUNT" "SUM" "AVG" "MIN" "MAX"` (uppercase). `arg is None` iff `COUNT(*)`. `distinct=True` only with `func=="COUNT"` and `arg is not None`. `arg` may syntactically contain another Aggregate; the ENGINE rejects it |

Select-list, FROM
| Class | Fields | Invariants |
|---|---|---|
| `Star` | (no fields) | bare `*` |
| `QualifiedStar` | `table: str` | `t.*` |
| `ExprItem` | `expr: Expr`, `alias: str \| None`, `text: str` | `text` = exact source slice of the expression, see below; always populated, even when aliased |
| `TableRef` | `name: str`, `alias: str \| None` | |
| `Join` | `kind: str`, `table: TableRef`, `on: Expr` | `kind` is `"INNER"` or `"LEFT"` (`JOIN` and `INNER JOIN` -> "INNER"; `LEFT OUTER JOIN` -> "LEFT") |
| `OrderItem` | `expr: Expr`, `descending: bool` | `ASC` or absent -> False. Ordinals stay as `Literal(int)` / `Unary("-", Literal(int))`; the engine interprets them |

`SelectItem = Union[Star, QualifiedStar, ExprItem]`.

Statements
| Class | Fields | Invariants |
|---|---|---|
| `ColumnDef` | `name: str`, `type_name: str`, `primary_key: bool`, `not_null: bool` | `type_name` uppercase in INT/REAL/TEXT/BOOL. `not_null` is exactly what was written (engine ORs in `primary_key`) |
| `CreateTable` | `name: str`, `columns: tuple[ColumnDef, ...]` | non-empty. Duplicate names / multiple PKs are NOT checked by the parser |
| `DropTable` | `name: str` | |
| `Insert` | `table: str`, `columns: tuple[str, ...] \| None`, `rows: tuple[tuple[Expr, ...], ...]` | `columns is None` when no list; list non-empty; `rows` non-empty and each row non-empty. Row-length checks are the engine's |
| `Assignment` | `column: str`, `value: Expr` | |
| `Update` | `table: str`, `assignments: tuple[Assignment, ...]`, `where: Expr \| None` | non-empty assignments |
| `Delete` | `table: str`, `where: Expr \| None` | |
| `Select` | `distinct: bool`, `items: tuple[SelectItem, ...]`, `from_table: TableRef \| None`, `joins: tuple[Join, ...]`, `where: Expr \| None`, `group_by: tuple[Expr, ...]`, `having: Expr \| None`, `order_by: tuple[OrderItem, ...]`, `limit: int \| None`, `offset: int \| None` | `items` non-empty; `joins` empty when `from_table is None`; `group_by`/`order_by` empty tuples when absent; `offset is not None` implies `limit is not None`; limit/offset are plain non-negative Python ints taken from INT tokens |
| `Begin`, `Commit`, `Rollback` | (no fields) | |

`Statement = Union[CreateTable, DropTable, Insert, Update, Delete, Select, Begin, Commit, Rollback]`. The engine dispatches with `isinstance`.

### Expression source text (R-SEL-01)
`ExprItem.text` is computed by the parser as `sql[first_tok.pos : last_tok.end]` where `first_tok` is the first token of the expression and `last_tok` is the last token the expression parser consumed (i.e. `tokens[self.i - 1]` right after `parse_expr` returns, BEFORE reading `AS`). The slice therefore starts at the first character and ends at the last character of the expression: leading/trailing whitespace is excluded, interior whitespace, case and comments are preserved verbatim (`count(*)`, `a+1`, `a + 1`). The slice uses the ORIGINAL `sql` string passed to `parse`. The engine's column naming (query.py): alias if not None; else declared column name if `expr` is a `ColumnRef`; else `text`. `Star`/`QualifiedStar` expand to declared names.

## Value model and 3VL

- Row = Python `tuple` of scalars; flat joined row = concatenation of the tables' tuples in FROM/JOIN order. NULL = `None`. INT = `int` (never `bool`), REAL = `float`, TEXT = `str`, BOOL = `bool`.
- `type_class(v)`: `None`->"null", `bool` (checked first, `type(v) is bool`)->"bool", `int`/`float`->"num", `str`->"text".
- **NULL short-circuit**: in every binary/unary operator and LIKE/IN/BETWEEN, if an operand is NULL the result is NULL (or per the 3VL tables) BEFORE type checking (A5b). Type errors are raised only for two non-NULL operands.
- **No short-circuit evaluation of AND/OR** (`TRUE OR 'a'` must raise, AC-EXPR-06): both operands are always evaluated, then `check_bool` each (BOOL or NULL, else SQLError), then `and3`/`or3`.

3VL (T/F/N = TRUE/FALSE/NULL):
| a | b | a AND b | a OR b |
|---|---|---|---|
| T | T | T | T |
| T | F | F | T |
| T | N | N | T |
| F | T | F | T |
| F | F | F | F |
| F | N | F | N |
| N | T | N | T |
| N | F | F | N |
| N | N | N | N |

`NOT T=F, NOT F=T, NOT N=N`. Condition test `is_true(v)`: `v is True` keeps; `None`/`False` drops; any other (int, str...) raises `SQLError` (A3, never truthiness).

Operators (all after NULL short-circuit):
- Comparison: both "num", or both "text", or both "bool", else SQLError. Use Python `==`, `<`, ... on the raw values (`1 == 1.0` True; bool-vs-bool compares False<True).
- Arithmetic: both must be "num" (bool is NOT num). `+ - *` on two ints -> int; any float -> float. `/` -> `float` always: `a / b` (Python true division, exact for big ints), `b == 0` -> SQLError. `%`: `b == 0` -> SQLError; result int/int -> int else float; sign convention = Python `%`. Wrap every arithmetic in `try/except (OverflowError, ValueError)` -> SQLError (A27).
- `negate`: NULL->NULL; num -> `-v`; else SQLError.
- `concat`: both "text" -> `a + b`; else SQLError.
- `IS [NOT] NULL`: `v is None` (negated for IS NOT); never NULL.
- `IN`: evaluate operand and ALL items first (left to right). If operand is NULL -> NULL. Else compare with `=` per item in order (type mix -> SQLError); first TRUE -> TRUE; otherwise if any item was NULL -> NULL; else FALSE. `NOT IN` = `not3`.
- `BETWEEN`: `and3(compare(">=", x, lo), compare("<=", x, hi))` with lo/hi both evaluated; `NOT BETWEEN` = `not3`.
- `LIKE`: either NULL -> NULL; both must be "text" else SQLError; `NOT LIKE` = `not3`. `like_match(text, pattern)` is an iterative two-pointer matcher with single-`%` backtracking (O(len(text) * len(pattern)) worst case, no regex, so no metacharacter or catastrophic-backtracking risk): `%` any run, `_` exactly one char (including newline), every other char literal (backslash too). Literal patterns need no caching; the algorithm is cheap.
- `hash_key(v)`: returns `v` except `bool` which maps to `("bool", v)`, so `True` and `1` never collide while `1` and `1.0` are one key. Used for GROUP BY, DISTINCT (row key = tuple of hash_keys), COUNT(DISTINCT), hash join. `None` hashes as `None` (NULLs equal for grouping/DISTINCT).
- `sort_key(v)`: `(v is not None, v)`; i.e. `(False, None)` sorts before `(True, x)`. Comparing two `(False, None)` never reaches `<` on `None`.
- Column coercion `storage.coerce_value(col, v)`: `None` -> SQLError if `col.not_null` else None. INT: `type(v) is int` else SQLError. REAL: `type(v) in (int, float)` -> `float(v)` (OverflowError -> SQLError). TEXT: `type(v) is str`. BOOL: `type(v) is bool`.

## Execution pipeline

`Database.execute` -> `parser.parse` -> dispatch. SELECT logical order (R-SEL-08): FROM/JOIN -> WHERE -> GROUP/aggregate -> HAVING -> select list -> DISTINCT -> ORDER BY -> LIMIT/OFFSET. **All name resolution, aggregate-placement and group-column checks happen at compile time, before the first row is touched**, so those SQLErrors do not depend on data (tests may rely on this; runtime type errors remain data dependent).

### Name resolution (`Scope`)
- Sources: FROM table, then each JOIN table in order. `binding = (alias or name).lower()`. Duplicate binding -> SQLError (`FROM emp JOIN emp` and `emp e JOIN dept e`). Table lookup case-insensitive via `Storage.get`. If an alias exists, the real table name is NOT a valid qualifier.
- `ColumnRef(table, name)` with qualifier: binding must exist (else SQLError "unknown qualifier") and column found by lowercase name in that source (else SQLError). Unqualified: scan all sources; 0 hits -> SQLError unknown column; >=2 hits -> SQLError ambiguous; 1 hit -> flat index.
- Each ON is compiled against a scope containing only the sources up to and including its own join (R-JOIN-06). WHERE/GROUP BY/HAVING see only table columns, never select aliases (A7). ORDER BY additionally sees aliases (below).
- No FROM: Scope has zero sources; the input is `[()]` (one empty row), so any ColumnRef -> SQLError; `*` -> SQLError; `t.*` -> SQLError.
- UPDATE/DELETE: scope = one source (table name lowercased, no alias).

### Expression compilation
`compile_expr` returns a closure `f(row) -> value`; ColumnRefs resolve to integer indexes at compile time; Literals to constants. Aggregates are an error unless `group` is supplied (so WHERE, ON, GROUP BY items, VALUES, UPDATE/DELETE all reject them: R-AGG-05). Operators use `values.py` functions. This is the only expression evaluator.

### SELECT steps (query.py `run_select`)
1. **FROM/JOIN.** `rows = table.rows` (read-only reference, SELECT never mutates). For each join, build a new list of combined tuples `left_row + right_row`:
   - Split the ON expression into top-level AND conjuncts (iteratively). A conjunct qualifies as an *equi key* if it is `Binary("=", ColumnRef, ColumnRef)` where one side resolves to a flat index `< right.offset` (left side) and the other to `>= right.offset` (right side), and the two declared column types are compatible (INT/REAL together, TEXT with TEXT, BOOL with BOOL). If at least one conjunct qualifies -> **hash join**: build `dict[tuple_of_hash_keys, list[right_row]]` over the right table in right order, skipping right rows with any NULL key; probe with each left row in left order, skipping left rows with NULL key; candidates are right rows in right order; remaining conjuncts (AND-ed, compiled against the combined scope) are applied to `left_row + right_row` with `is_true`. Otherwise **nested loop**: for each left row, for each right row, `is_true(on(left+right))`. (Incompatible declared key types deliberately use the nested loop so the type error surfaces exactly as in the naive semantics.)
   - INNER keeps only matches. LEFT: a left row with zero surviving matches emits `left_row + (None,) * n_right_cols` at its own position. Output is left-major, right order within (R-JOIN-04).
   - ON conditions compile with `group=None`: aggregates are SQLError.
2. **WHERE**: compile against the full scope; keep rows with `is_true`. (No aggregates.)
3. **Aggregate query?** True iff `group_by` non-empty or any `Aggregate` occurs in select items, HAVING, or ORDER BY expressions (use `contains_aggregate`). `HAVING` present but not an aggregate query -> SQLError (A20). `Star`/`QualifiedStar` are expanded to `ColumnRef`s BEFORE this analysis, so in an aggregate query they are subject to the group-column rule (`SELECT * ... GROUP BY dept_id` fails, AC-AGG-08).
4. **Group/aggregate algorithm** (aggregate queries only):
   - Compile GROUP BY expressions in base mode (no aggregates). Hash grouping: for each filtered row compute `key = tuple(hash_key(f(row)) for f in key_fns)` and append the row to `groups: dict[key, list[row]]`. Python dict preserves insertion -> first-appearance order. With no GROUP BY: a single group containing all rows (possibly empty list).
   - Collect distinct aggregates (dedup by `node_key`) from select items, HAVING, ORDER BY, in that order, into `aggs` (nested aggregate -> SQLError raised by `collect_aggregates`). Compile each aggregate argument in base mode.
   - Build a `GroupContext`; **pseudo-row layout** = `base_row (scope.width values) + agg_values (len(aggs)) + key_values (len(group_by))`. Aggregate nodes compile to `lambda r: r[agg_slot]`; any expression whose `node_key` equals a GROUP BY expression's key compiles to `lambda r: r[key_slot]` (A10; ColumnRefs key by resolved index, so `GROUP BY e.dept_id` matches bare `dept_id`); any other `ColumnRef` encountered in group mode -> SQLError (R-AGG-08). Checking in this order: aggregate, then key-match (top-down, so `dept_id + 1` with `GROUP BY dept_id` recurses into children and passes), then ColumnRef error.
   - For each group: `base_row` = first row of the group, or `(None,) * scope.width` for the empty no-GROUP-BY group (so `SELECT COUNT(*)`, `SELECT 1, COUNT(*)` return one row); `agg_values` via `compute_aggregate`; `key_values` from the first row's raw (not hash_key) key values. With GROUP BY and empty input: zero groups, zero rows.
   - HAVING: compiled in group mode, filter groups by `is_true`.
   - Aggregate semantics (`aggregates.py`): `COUNT(*)` = `len(rows)`; otherwise evaluate `arg` per row and drop NULLs. `COUNT(e)` = number of non-NULL; `COUNT(DISTINCT e)` = `len({hash_key(v)})`. `SUM`: no values -> NULL; every value must be "num" else SQLError; all ints -> int sum, any float -> float. `AVG`: no values -> NULL; "num" check; `sum / count` -> float (OverflowError -> SQLError). `MIN`/`MAX`: no values -> NULL; values must be all "num" or all "text" (bool or mixed -> SQLError); use builtin `min`/`max` (first of equals wins, irrelevant). Type checks only run when at least one non-NULL value exists (A11).
   Non-aggregate queries: the rows list is used directly, the "pseudo-row" is the base row.
5. **Select list.** Expand `Star` (all columns of all sources in order), `QualifiedStar(t)` (binding `t.lower()`, else SQLError) into `ExprItem(ColumnRef(binding, declared_name), alias=None, text=declared_name)`. Output name per item: alias; else declared name when expr is a ColumnRef (resolved column's declared name, so `e.SAL` -> `sal`); else `text`. Compile each item (group mode if aggregate query). Each surviving row yields `(out_tuple, pseudo_row)`; keep both.
6. **DISTINCT**: key = `tuple(hash_key(v) for v in out_tuple)`; keep first occurrences with a `seen` set (before ORDER BY, so first-appearance is of pre-sort order; ordering then reorders survivors).
7. **ORDER BY.** Resolve each `OrderItem` to either `("out", idx)` or `("expr", evaluator)`:
   - `type(expr.value) is int` literal (excluding bool) or `Unary("-", Literal(int))` -> ordinal; must satisfy `1 <= n <= len(out columns)` else SQLError (R-ORD-06); -> `("out", n-1)`.
   - unqualified `ColumnRef` whose lowercase name equals (case-insensitively) a select alias -> the first such alias's `("out", idx)` (alias wins, A9).
   - otherwise compile as an expression against the base scope (group mode for aggregate queries, so R-AGG-08 applies, e.g. `ORDER BY name` with `GROUP BY dept_id` fails) -> `("expr", f)` evaluated on the pseudo-row.
   - With DISTINCT, an `("expr", ...)` item is allowed only if its `node_key` equals the `node_key` of some select-list expression (then it becomes `("out", idx)`); else SQLError (A19).
   - Sorting: Python's `list.sort` is stable. Apply keys from LAST to FIRST: `rows.sort(key=lambda p: sort_key(keyvalue(p)), reverse=item.descending)`. `reverse=True` preserves the original order of equal elements, so ties keep input order for DESC too (AC-ORD-02). NULL is smallest (`sort_key`), hence last under DESC. Precompute the key values once per row per item rather than inside the sort lambda when the item is an expression.
8. **LIMIT/OFFSET**: `rows[offset or 0 :][:limit]` when limit is not None.
9. Build `Result(columns=names, rows=[out_tuple...], rowcount=len(rows))` with a freshly created list.

### DML / DDL (executor.py) - validate-then-commit
See Storage and transactions for the commit rule. Details:
- CREATE: lowercase-dedup of column names (duplicates -> SQLError), count PRIMARY KEY columns (>1 -> SQLError), `Column(name=declared, type_name, primary_key, not_null = not_null or primary_key)`, then `Storage.create` (exists -> SQLError). DROP: `Storage.drop`.
- INSERT: resolve table; if `columns` given, each name lowercased must exist (else SQLError) and be unique (A6); target positions = those; else all columns in order. For each VALUES row: length must equal number of targets (else SQLError); evaluate each expression with `compile_expr(expr, Scope-with-no-sources)` called on `()` (ColumnRef -> unknown column error, Aggregate -> error); construct the full row with `None` for untargeted columns; `coerce_value` for EVERY column (this raises for omitted NOT NULL/PK columns). PK check: value must not be in `table.pk_keys` nor in the statement-local `new_keys` set (duplicate within the same statement). Nothing touches the Table until all rows passed; then `table.rows.extend(new_rows); table.pk_keys.update(new_keys)`. rowcount = len(new_rows).
- UPDATE: resolve assignment columns (unknown -> SQLError; same column twice -> SQLError, A17), compile values and WHERE against the table scope (aggregates -> SQLError). Build `new_rows` = a fresh list where a matched row is replaced by a new tuple computed from the OLD row (all RHS evaluated against the old tuple, each result passed through `coerce_value`), unmatched rows reused unchanged, order kept. If the PK column is among the assigned columns, compute `new_keys` from ALL rows of `new_rows` and raise on any duplicate (judged on the final state, R-DML-13). rowcount = matched rows. Commit by `table.rows = new_rows` and, only if the PK column was assigned, `table.pk_keys = new_keys` (otherwise `pk_keys` is left unchanged).
- DELETE: `new_rows` = rows where `is_true(where(row))` is False (WHERE absent -> all deleted); survivors keep order; if `pk_index` is not None rebuild `pk_keys` from survivors; commit by assignment. rowcount = deleted count.

## Storage and transactions

- **In-memory layout**: `Storage.tables: dict[lowercase name -> Table]`; `Table.rows` is a `list[tuple]` in insertion order; tuples hold only immutable scalars, so sharing a tuple between a snapshot and live storage is safe. `pk_keys` is a `set` of PK values giving O(1) uniqueness checks (REAL PK values are floats, since coercion stores floats; hence `1` and `1.0` are one key).
- **Statement atomicity (in code)**: every mutating statement runs in two phases. **Phase 1 (validate)**: parse, resolve names, evaluate all expressions, coerce all values, check all constraints, producing only NEW local objects (`new_rows`, `new_keys`, a `Column` tuple). Phase 1 may raise; it must not modify any `Table`, `Storage` or `pk_keys`. **Phase 2 (commit)**: a fixed short sequence of plain assignments/`list.extend`/`dict` set or delete (`table.rows = new_rows`, `table.pk_keys = new_keys`, `rows.extend`, `tables[key] = table`, `del tables[key]`) that cannot raise SQLError. Consequently no undo log is needed and `Storage.fingerprint()` before == after for every failed statement (invariant I1).
- **Transactions (mechanism: copy-on-BEGIN snapshot)**. `Database` holds `self._storage: Storage` and `self._snapshot: dict[str, Table] | None`.
  - `BEGIN`: if `_snapshot is not None` -> SQLError; else `_snapshot = storage.snapshot()` (every Table cloned: rows list and pk_keys set copied, tuples shared).
  - `COMMIT`: if `_snapshot is None` -> SQLError; else `_snapshot = None`.
  - `ROLLBACK`: if `_snapshot is None` -> SQLError; else `storage.restore(_snapshot); _snapshot = None` (the snapshot objects become the live objects and no reference to them remains, so later changes cannot corrupt an older snapshot lineage: R-TXN-07; the next BEGIN clones again).
  - A statement raising `SQLError` inside a transaction has had no effect (phase-1 failure) and `_snapshot` is untouched, so the transaction stays open (R-TXN-05).
  - Justification: DDL is undone for free (the whole catalog dict is restored), no per-statement undo logic, trivially correct. Cost: O(total rows) pointer copying per BEGIN (about 20-50 microseconds per 1,000 rows), nothing per statement, O(1) COMMIT. 1,000 BEGIN/INSERT/ROLLBACK cycles on a small table are milliseconds. Rejected: undo log (must be correct for every statement kind and for DDL; more code, more bugs), copy-on-write (complexity not needed for the stated limits).
- Result isolation (R-API-12): `rows` is always a newly built list; row tuples may be the same immutable tuple objects as in storage (safe). `columns` is a new list per Result.

## Error model

- `SQLError(Exception)` in `errors.py` is the only exception allowed out of `Database.execute`. Messages are non-empty strings.
- `Database.execute` structure (exact behaviour):
```python
def execute(self, sql):
    try:
        if not isinstance(sql, str): raise SQLError("sql must be a string")        # A1
        stmt = parse(sql)
        if isinstance(stmt, Begin): ... elif Commit ... elif Rollback ... else: return execute_statement(stmt, self._storage)
    except SQLError: raise
    except RecursionError: raise SQLError("internal error: recursion") from None
    except Exception as e: raise SQLError(f"internal error: {type(e).__name__}") from None   # last resort (A26)
```
  The last-resort clause is a safety net, not a design tool; QA treats any hit as a bug. **Detectable marker (contract)**: every SQLError produced by the two last-resort clauses (RecursionError and generic Exception) has a message starting with the exact prefix `"internal error:"` (use `"internal error: recursion"` for RecursionError raised in `execute`; the parser's own `except RecursionError` uses `"statement too deeply nested"`, a legitimate rejection, and is NOT a marker). No legitimate error message may start with `"internal error:"`. The robustness tests assert the marker is absent (see I2). State stays intact because phase 1 never mutates. `BaseException` (KeyboardInterrupt, SystemExit) is deliberately not caught.
- Where each brief error class is raised:
| Error class | Raised in |
|---|---|
| Syntax, empty input, extra statement/`;`, unknown function, bad aggregate shape, unterminated string, illegal character, `"`, big-int overflow, nesting too deep, LIMIT/OFFSET not literal, bad type name, bad constraint repetition | lexer.py / parser.py |
| Unknown table / column / qualifier, ambiguous column, duplicate binding or alias, create existing table, drop unknown table, duplicate column names, >1 PRIMARY KEY | executor.py / expr_eval.py (`Scope`) / storage.py |
| Type error (comparison mix, arithmetic on non-num, `||`/LIKE on non-text, AND/OR/NOT operand, non-BOOL condition, SUM/AVG/MIN/MAX operand types) | values.py, expr_eval.py (`is_true`), aggregates.py |
| Division/modulo by zero, float/int overflow | values.py (`arith`), aggregates.py |
| Constraint violation: NOT NULL, PRIMARY KEY duplicate, column type rule, wrong VALUES length, omitted NOT NULL column, duplicate INSERT/UPDATE column | executor.py, storage.py (`coerce_value`) |
| Aggregate in WHERE/ON/GROUP BY/VALUES/UPDATE/DELETE, nested aggregate, bare column in aggregate query, HAVING without aggregate query, ORDER BY ordinal out of range, DISTINCT + ORDER BY non-selected expression, `*` without FROM | expr_eval.py, query.py |
| Bad transaction state (BEGIN in txn, COMMIT/ROLLBACK outside) | database.py |
| Non-str argument, RecursionError, any unexpected exception | database.py |
- RecursionError / deep nesting: prevented by the depth rules in the grammar section (rule 6) before any deep recursion happens; the engine's recursive functions (`compile_expr`, `node_key`) are therefore bounded by `MAX_EXPR_DEPTH = 200` (<= ~2 frames per level); `walk` and `collect_aggregates` are iterative. The `except RecursionError` in `parse` and in `Database.execute` is a second line of defence.

## Performance plan

| Operation | Cost | Notes |
|---|---|---|
| Lex/parse | O(len(sql)) | one pass, linear token list; 1 MB literal via `find`; ~tens of microseconds per small statement |
| INSERT one row | O(1) amortised | `pk_keys` set lookup + `list.extend`; 5,000 single-row inserts dominated by parsing (est. < 1 s) |
| WHERE scan, 5,000 rows | O(n) closure calls | compiled closures, no AST walking per row; est. tens of ms (bar 2 s) |
| GROUP BY, 5,000 rows | O(n) hash grouping + O(n) aggregate passes | dict keyed by tuple of `hash_key`; est. < 100 ms (bar 2 s) |
| Equality join 1,000 x 1,000 | O(n + m + output) hash join | build on right, probe in left order; `COUNT(*)` result 10,000 rows output; est. < 100 ms (bar 10 s). Naive loop fallback is 1M closure calls ~ 1 s, still within the bar |
| ORDER BY | O(k * n log n) stable sorts | keys precomputed |
| DISTINCT / COUNT(DISTINCT) | O(n) with a set | |
| UPDATE / DELETE | O(n) | rebuild rows list (and pk set when needed) |
| BEGIN | O(total rows) pointer copy | |
Rules: no per-row dictionary lookups by column name (indexes resolved at compile time); no regex for LIKE; no `deepcopy` anywhere; no quadratic list operations (`list.insert(0..)`, repeated `in list`). Residual risk: an equi-join where the ON also contains a non-AND top-level shape (e.g. `a.k = b.k OR ...`) falls back to nested loop (1M evaluations, acceptable at the stated sizes).

## Test strategy

QA suite (`workspace/tests/`, unittest) and devops script must check these invariants; assertions must be on exact `columns`/`rows`/exception type so mutation testing bites.
- I1 Failed-statement purity: for every failing statement class (each constraint error, type error, division by zero mid-UPDATE, unknown names, syntax errors, aggregate misuse) `db._storage.fingerprint()` is equal before and after, the Database stays usable, and inside a transaction the transaction stays open (COMMIT/ROLLBACK then succeeds).
- I2 Only SQLError escapes AND the safety net never fires: fuzz >= 5,000 inputs (token-soup, character mutation of valid statements, control chars, NUL, non-ASCII, unterminated quotes, `--`, huge digit runs such as `"9" * 5000`) via a helper that fails on any exception type other than SQLError **and fails if `str(e).startswith("internal error:")`** (the last-resort marker; otherwise the fuzz suite is vacuous). Same marker assertion in every deep-nesting test and in the generic error tests.
- I2b Unsupported joins: `FROM emp RIGHT JOIN dept ON emp.dept_id = dept.id`, `FULL JOIN ... ON ...`, `CROSS JOIN dept ON TRUE`, `NATURAL JOIN dept ON TRUE`, `JOIN dept USING (id)` each raise SQLError (not a Result).
- I2c Deep nesting: 100,000 `(`, 100,000 `NOT `, `"- " * 50000`, `"1 + " * 100000` at default recursion limit, plus the same executed inside a few stack frames of an already-deep call; result is a Result or a SQLError without the `"internal error:"` prefix.
- I3 Transaction laws: ROLLBACK restores `fingerprint()` exactly (data, row order, schema, PK index: reinsert of a deleted key succeeds, re-insert of a restored key fails); COMMIT then ROLLBACK -> SQLError; Results held across ROLLBACK are unchanged; BEGIN/ROLLBACK 1,000x consistent.
- I4 Result isolation: mutating `res.rows`/`res.columns` never changes the database; later DML never changes an earlier Result; `type(v)` checks (int is never bool, REAL stored as float).
- I5 3VL and typing tables: exhaustive 3x3 AND/OR/NOT and IN/NOT IN/BETWEEN/LIKE NULL cases; every AC-EXPR table; regex-metacharacter LIKE cases; `/` always float.
- I6 Pipeline order: WHERE before GROUP, HAVING after, DISTINCT before LIMIT, ORDER BY stability for ASC and DESC, NULL first/last, ordinals/aliases/non-selected columns, LEFT JOIN ON-vs-WHERE.
- I7 Hash join == nested loop: property test comparing `a JOIN b ON a.k = b.k` against the same condition written as `ON a.k + 0 = b.k + 0` (forces nested loop) for random tables with NULLs and duplicates, INNER and LEFT, row for row including order.
- I8 Model-based test: a small pure-Python oracle (lists of dicts) for random INSERT/UPDATE/DELETE/WHERE/ORDER BY/GROUP BY sequences compared with the engine. Do not use `sqlite3` as an oracle (the client scans for the string; keep it out of the whole repository's code).
- I9 AST contract tests (QA, `tests/test_ast_contract.py`): `parse()` of a catalogue of statements equals hand-built `ast_nodes` trees (precedence ladder, `!=` -> `<>`, `ExprItem.text` exactness incl. `a+1`, `count(*)`, ordinal literals, alias forms, JOIN kinds), so both halves are checked against this document.
- I10 Performance (AC-PERF-01..04) measured with `time.perf_counter`; thresholds from the brief; report actual numbers.
- Devops script (`run_tests.py`/Makefile): unittest discover command from the brief; static scan that `sqlite3` (case-insensitive) does not occur under `workspace/src`; AST-based import scan against `sys.stdlib_module_names`; README fenced-example execution; perf smoke; run the suite under `python -W error` and with `-X dev` once.

## Risks

1. **R1 Recursion / resource blowup from hostile input** (highest brief weight: robustness category). Mitigation: iterative lexer; explicit `MAX_NEST=40` guard at every recursion-bearing grammar point; left-assoc chains as loops with `MAX_EXPR_DEPTH=200` cap and iterative post-parse depth check; engine recursion bounded by that depth; iterative `walk`; `RecursionError` -> `SQLError` in both `parse` and `execute`; int-conversion `ValueError` handled in the lexer. Residual: legitimate expressions deeper than 200 or nested deeper than 40 are rejected (allowed by the brief). Verified by I2.
2. **R2 Parser/engine incompatibility (two engineers, no conversation)**. Mitigation: AST classes, field names, tuple-not-list rule, operator spellings, `ExprItem.text`, ordinal representation and `Select` field defaults are fixed exactly above; the engine consumes only what is documented; I9 contract tests pin the interface; any change goes through the director to the architect. Known judgement calls the engine must follow: `!=` arrives as `<>`; negative literals arrive as `Unary("-", Literal)`; `Literal` equality is unsafe across int/bool (use `node_key`).
3. **R3 Aggregate/GROUP BY pseudo-row design plus hash-join equivalence (semantic correctness)**. The key-slot/agg-slot mechanism must make HAVING, SELECT and ORDER BY agree (GROUP BY an expression, aggregates only in ORDER BY, empty-input no-GROUP-BY gives one row, bare-column error), and the hash-join fast path must equal the nested-loop definition (NULL keys, 1 vs 1.0, bool vs int, residual conjuncts, LEFT unmatched). Mitigation: single compile path with `GroupContext`, `node_key` normalisation of ColumnRefs to resolved indexes, `hash_key`, NULL-key skipping, type-compatible-only fast path, ACs AC-AGG-06..13 / AC-ORD-06 / AC-JOIN-*, tests I6 and I7.

Other risks (process, not design decisions): (a) build order: the parser imports `from .errors import SQLError` but errors.py belongs to the engine-engineer, who runs second, and `__init__.py` imports the engine; the director must have errors.py (exact content in Module layout) created before the parser-engineer starts, and the engine-engineer must keep `__init__.py` importable at every step. (b) Performance estimates in this document are unmeasured; QA/devops must report real numbers (I10). (c) Lenient contextual keywords (`key`, `text`, `count` usable as names) differ from A16's "reserved words" only in the permissive direction, which the brief does not test.
