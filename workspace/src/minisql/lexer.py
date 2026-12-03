"""Hand-written, single-pass, non-recursive SQL lexer (ASCII only)."""

from __future__ import annotations

from dataclasses import dataclass

from .errors import SQLError

KEYWORDS: frozenset[str] = frozenset(
    """SELECT DISTINCT FROM WHERE GROUP BY HAVING ORDER ASC DESC LIMIT OFFSET JOIN INNER
    LEFT OUTER ON AS AND OR NOT IS NULL IN LIKE BETWEEN
    TRUE FALSE CREATE TABLE DROP INSERT INTO VALUES UPDATE SET DELETE BEGIN COMMIT
    ROLLBACK""".split()
)

MAX_DIGITS = 4000
_WHITESPACE = " \t\n\r\x0b\x0c"
_IDENT_START = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_")
_DIGITS = frozenset("0123456789")
_IDENT_PART = _IDENT_START | _DIGITS
_SINGLE_OPS = frozenset("(),;.*+-/%=<>")
_TWO_OPS = frozenset(["<>", "!=", "<=", ">=", "||"])


@dataclass(frozen=True, slots=True)
class Token:
    """kind: KW | IDENT | INT | REAL | STRING | OP | EOF."""
    kind: str
    value: str | int | float | None
    pos: int
    end: int


def _show(ch: str) -> str:
    return repr(ch) if ch.isprintable() and ord(ch) < 128 else f"U+{ord(ch):04X}"


def tokenize(sql: str) -> list[Token]:
    """Convert SQL text to tokens, always ending with one EOF token.

    Raises SQLError for unterminated strings, illegal characters and
    malformed or oversized numbers.
    """
    if not isinstance(sql, str):
        raise SQLError("sql must be a string")
    tokens: list[Token] = []
    append = tokens.append
    n = len(sql)
    i = 0
    while i < n:
        c = sql[i]
        if c in _WHITESPACE:
            i += 1
        elif c == "-" and sql.startswith("--", i):
            j = sql.find("\n", i)
            i = n if j < 0 else j
        elif c in _IDENT_START:
            j = i + 1
            while j < n and sql[j] in _IDENT_PART:
                j += 1
            word = sql[i:j]
            upper = word.upper()
            if upper in KEYWORDS:
                append(Token("KW", upper, i, j))
            else:
                append(Token("IDENT", word, i, j))
            i = j
        elif c in _DIGITS:
            j = i + 1
            while j < n and sql[j] in _DIGITS:
                j += 1
            if j - i > MAX_DIGITS:
                raise SQLError("integer literal too long")
            if j + 1 < n and sql[j] == "." and sql[j + 1] in _DIGITS:
                k = j + 2
                while k < n and sql[k] in _DIGITS:
                    k += 1
                if k - i > MAX_DIGITS:
                    raise SQLError("numeric literal too long")
                try:
                    fval = float(sql[i:k])
                except ValueError:
                    raise SQLError("malformed number") from None
                if fval != fval or fval in (float("inf"), float("-inf")):
                    raise SQLError("numeric literal out of range")
                append(Token("REAL", fval, i, k))
                i = k
            else:
                try:
                    ival = int(sql[i:j])
                except ValueError:
                    raise SQLError("malformed number") from None
                append(Token("INT", ival, i, j))
                i = j
        elif c == "'":
            parts: list[str] = []
            j = i + 1
            while True:
                q = sql.find("'", j)
                if q < 0:
                    raise SQLError("unterminated string literal")
                parts.append(sql[j:q])
                if q + 1 < n and sql[q + 1] == "'":
                    parts.append("'")
                    j = q + 2
                else:
                    j = q + 1
                    break
            append(Token("STRING", "".join(parts), i, j))
            i = j
        else:
            two = sql[i:i + 2]
            if two in _TWO_OPS:
                append(Token("OP", two, i, i + 2))
                i += 2
            elif c in _SINGLE_OPS:
                append(Token("OP", c, i, i + 1))
                i += 1
            else:
                raise SQLError(f"unexpected character {_show(c)} at position {i}")
    append(Token("EOF", None, n, n))
    return tokens
