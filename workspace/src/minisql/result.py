"""The value returned by ``Database.execute``."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Result:
    """Outcome of one statement.

    ``rows`` is always a freshly built list of tuples owned by the caller;
    non-SELECT statements have empty ``columns`` and ``rows``.
    """
    columns: list[str]
    rows: list[tuple]
    rowcount: int
