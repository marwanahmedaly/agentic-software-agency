"""minisql: a small in-memory SQL engine in pure Python."""

from .database import Database
from .errors import SQLError
from .result import Result

__all__ = ["Database", "SQLError", "Result"]
