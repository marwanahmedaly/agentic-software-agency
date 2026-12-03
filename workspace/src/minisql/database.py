"""The public ``Database`` facade with transaction state."""

from __future__ import annotations

from .ast_nodes import Begin, Commit, Rollback
from .errors import SQLError
from .executor import execute_statement
from .parser import parse
from .result import Result
from .storage import Storage, Table


class Database:
    """An in-memory SQL database; ``execute`` raises only ``SQLError``."""

    def __init__(self) -> None:
        self._storage = Storage()
        self._snapshot: dict[str, Table] | None = None

    def execute(self, sql: str) -> Result:
        """Parse and run exactly one statement."""
        try:
            if not isinstance(sql, str):
                raise SQLError("sql must be a string")
            stmt = parse(sql)
            if isinstance(stmt, Begin):
                if self._snapshot is not None:
                    raise SQLError("transaction already in progress")
                self._snapshot = self._storage.snapshot()
                return Result([], [], 0)
            if isinstance(stmt, Commit):
                if self._snapshot is None:
                    raise SQLError("no transaction in progress")
                self._snapshot = None
                return Result([], [], 0)
            if isinstance(stmt, Rollback):
                if self._snapshot is None:
                    raise SQLError("no transaction in progress")
                self._storage.restore(self._snapshot)
                self._snapshot = None
                return Result([], [], 0)
            return execute_statement(stmt, self._storage)
        except SQLError:
            raise
        except RecursionError:
            raise SQLError("internal error: recursion") from None
        except Exception as e:  # last-resort safety net; QA treats a hit as a bug
            raise SQLError(f"internal error: {type(e).__name__}") from None
