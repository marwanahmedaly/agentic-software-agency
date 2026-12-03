"""Value model: type classes, three-valued logic, comparison, arithmetic, LIKE.

NULL is ``None``.  INT is ``int`` (never ``bool``), REAL ``float``, TEXT ``str``,
BOOL ``bool``.  Every operator short-circuits a NULL operand to NULL *before*
type checking; type errors need two non-NULL operands.
"""

from __future__ import annotations

import math

from .errors import SQLError


def type_class(v: object) -> str:
    """Return "null", "bool", "num" or "text" (bool is tested before int)."""
    if v is None:
        return "null"
    if type(v) is bool:
        return "bool"
    if type(v) in (int, float):
        return "num"
    if type(v) is str:
        return "text"
    raise SQLError("unsupported value type")


def compare(op: str, a: object, b: object) -> bool | None:
    """Compare with ``= <> < <= > >=``; NULL gives None; type mix is an error."""
    if a is None or b is None:
        return None
    ca = type_class(a)
    if ca != type_class(b):
        raise SQLError(f"cannot compare {ca} with {type_class(b)}")
    if op == "=":
        return a == b
    if op == "<>":
        return a != b
    if op == "<":
        return a < b  # type: ignore[operator]
    if op == "<=":
        return a <= b  # type: ignore[operator]
    if op == ">":
        return a > b  # type: ignore[operator]
    if op == ">=":
        return a >= b  # type: ignore[operator]
    raise SQLError(f"unknown comparison operator {op}")


def check_bool(v: object) -> bool | None:
    """Return ``v`` if it is a BOOL or NULL, else raise SQLError."""
    if v is None or type(v) is bool:
        return v  # type: ignore[return-value]
    raise SQLError("operand of AND/OR/NOT must be BOOL or NULL")


def and3(a: bool | None, b: bool | None) -> bool | None:
    """SQL AND (operands already checked)."""
    if a is False or b is False:
        return False
    if a is None or b is None:
        return None
    return True


def or3(a: bool | None, b: bool | None) -> bool | None:
    """SQL OR (operands already checked)."""
    if a is True or b is True:
        return True
    if a is None or b is None:
        return None
    return False


def not3(a: bool | None) -> bool | None:
    """SQL NOT (operand already checked)."""
    if a is None:
        return None
    return not a


def _finite(v: int | float) -> int | float:
    if type(v) is float and not math.isfinite(v):
        raise SQLError("numeric overflow")
    return v


def arith(op: str, a: object, b: object) -> int | float | None:
    """Arithmetic ``+ - * / %`` on INT/REAL; ``/`` is always REAL."""
    if a is None or b is None:
        return None
    if type_class(a) != "num" or type_class(b) != "num":
        raise SQLError("arithmetic requires numeric operands")
    try:
        if op == "+":
            return _finite(a + b)  # type: ignore[operator]
        if op == "-":
            return _finite(a - b)  # type: ignore[operator]
        if op == "*":
            return _finite(a * b)  # type: ignore[operator]
        if op == "/":
            if b == 0:
                raise SQLError("division by zero")
            return _finite(a / b)  # type: ignore[operator]
        if op == "%":
            if b == 0:
                raise SQLError("modulo by zero")
            return _finite(a % b)  # type: ignore[operator]
    except (OverflowError, ValueError, ZeroDivisionError):
        raise SQLError("numeric overflow or invalid operation") from None
    raise SQLError(f"unknown arithmetic operator {op}")


def negate(a: object) -> int | float | None:
    """Unary minus on INT/REAL; NULL gives NULL."""
    if a is None:
        return None
    if type_class(a) != "num":
        raise SQLError("unary minus requires a numeric operand")
    return -a  # type: ignore[operator]


def concat(a: object, b: object) -> str | None:
    """``||`` on two TEXT values."""
    if a is None or b is None:
        return None
    if type(a) is not str or type(b) is not str:
        raise SQLError("|| requires TEXT operands")
    return a + b


def like_match(text: str, pattern: str) -> bool:
    """Iterative LIKE matcher: ``%`` any run, ``_`` one char, all else literal."""
    t = p = 0
    star = -1
    mark = 0
    n, m = len(text), len(pattern)
    while t < n:
        if p < m and pattern[p] == "%":
            star = p
            mark = t
            p += 1
        elif p < m and (pattern[p] == "_" or pattern[p] == text[t]):
            p += 1
            t += 1
        elif star >= 0:
            mark += 1
            t = mark
            p = star + 1
        else:
            return False
    while p < m and pattern[p] == "%":
        p += 1
    return p == m


def like(value: object, pattern: object) -> bool | None:
    """SQL LIKE; both operands TEXT or NULL."""
    if value is None or pattern is None:
        return None
    if type(value) is not str or type(pattern) is not str:
        raise SQLError("LIKE requires TEXT operands")
    return like_match(value, pattern)


def hash_key(v: object) -> object:
    """Key for grouping/DISTINCT/joins: bools never collide with ints."""
    if type(v) is bool:
        return ("bool", v)
    return v


def sort_key(v: object) -> tuple:
    """Sort key with NULL smallest."""
    return (v is not None, v)
