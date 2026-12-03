"""Aggregate function evaluation over a group of rows."""

from __future__ import annotations

import math
from collections.abc import Sequence

from .errors import SQLError
from .expr_eval import Evaluator
from .values import hash_key, type_class


def compute_aggregate(func: str, distinct: bool, arg: Evaluator | None,
                      rows: Sequence[Sequence[object]]) -> object:
    """Compute COUNT/SUM/AVG/MIN/MAX of ``arg`` over ``rows`` (NULLs ignored).

    ``arg is None`` means COUNT(*).  Empty/all-NULL input gives 0 for COUNT and
    NULL otherwise.  Type checks only run when a non-NULL value exists.
    """
    if arg is None:
        return len(rows)
    values = [v for v in map(arg, rows) if v is not None]
    if func == "COUNT":
        if distinct:
            return len({hash_key(v) for v in values})
        return len(values)
    if not values:
        return None
    if func in ("SUM", "AVG"):
        if any(type_class(v) != "num" for v in values):
            raise SQLError(f"{func} requires numeric values")
        try:
            total = sum(values)  # type: ignore[arg-type]
            if func == "SUM":
                result = total
            else:
                result = total / len(values)
        except OverflowError:
            raise SQLError("numeric overflow") from None
        if type(result) is float and not math.isfinite(result):
            raise SQLError("numeric overflow")
        return result
    if func in ("MIN", "MAX"):
        classes = {type_class(v) for v in values}
        if len(classes) != 1 or not classes <= {"num", "text"}:
            raise SQLError(f"{func} requires numbers or text")
        return min(values) if func == "MIN" else max(values)  # type: ignore[type-var]
    raise SQLError(f"unknown aggregate {func}")
