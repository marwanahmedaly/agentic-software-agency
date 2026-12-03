---
name: sql-semantics
description: Checklist of classic SQL-engine pitfalls (NULLs, 3VL, grouping, joins, ordering, atomicity). Use when specifying, implementing, testing or reviewing query behaviour.
---
# SQL semantics pitfalls checklist
- **3VL truth tables.** AND: F beats NULL (NULL AND F = F, NULL AND T = NULL). OR: T beats NULL. NOT NULL = NULL. Only TRUE passes WHERE/HAVING/ON.
- **NULL in comparisons:** `NULL = NULL` is NULL (not TRUE). Use IS NULL. `x NOT IN (1, NULL)` is never TRUE. `x IN (...)` with no match and a NULL element is NULL.
- **Aggregates:** ignore NULLs; `COUNT(*)` counts rows, `COUNT(x)` non-NULL x; empty-set `SUM/AVG/MIN/MAX` = NULL but `COUNT` = 0; no-GROUP-BY aggregate over empty input still returns ONE row.
  AVG is total/count of non-NULL values. `COUNT(DISTINCT x)` ignores NULL.
- **GROUP BY:** NULLs form one group; bare non-grouped columns are errors; HAVING runs after grouping and may use aggregates; ORDER BY may reference aggregates and aliases.
- **LEFT JOIN:** unmatched left rows survive with NULL right side; the ON condition decides matching, WHERE filters afterwards (a WHERE on right columns can turn a LEFT JOIN into an inner join).
  Duplicate matches multiply rows. Table aliases shadow table names.
- **ORDER BY:** stable; NULL is smallest; DESC reverses that; ordinals and aliases are legal; ties keep input order.
- **DISTINCT:** NULLs are equal to each other; keeps first appearance order.
- **LIKE:** `%`/`_` wildcards, regex metacharacters in the pattern are literal - never build a regex without escaping.
- **Types:** `True == 1` in Python, so `INT` columns must reject bools; INT/REAL mix compares numerically; `/` is always float here; division by zero is an error, not NULL/inf.
- **Atomicity:** multi-row INSERT / UPDATE / DELETE either fully apply or not at all; constraint checks must consider rows inserted earlier in the SAME statement
  (duplicate PRIMARY KEY within one multi-row INSERT).
- **UPDATE:** right-hand sides read OLD row values (`SET a=b, b=a` swaps); uniqueness is checked against the final state, not row by row mid-update.
- **Transactions:** rollback undoes DDL too; a failed statement inside a transaction does not poison it; snapshots/copies must not alias live storage.
- **Name resolution:** case-insensitive; ambiguous unqualified columns are errors; qualified names use alias if one was given (the original table name is then NOT valid).
