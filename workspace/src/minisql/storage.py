"""Catalog and row storage, snapshots and column value coercion."""

from __future__ import annotations

from dataclasses import dataclass

from .errors import SQLError


@dataclass(frozen=True, slots=True)
class Column:
    """Column definition; ``not_null`` is True whenever ``primary_key`` is."""
    name: str
    type_name: str
    primary_key: bool
    not_null: bool


class Table:
    """A table: schema plus rows (tuples of immutable scalars, insertion order)."""

    def __init__(self, name: str, columns: tuple[Column, ...]) -> None:
        self.name = name
        self.columns = columns
        self.col_index: dict[str, int] = {c.name.lower(): i for i, c in enumerate(columns)}
        self.pk_index: int | None = next((i for i, c in enumerate(columns) if c.primary_key), None)
        self.rows: list[tuple] = []
        self.pk_keys: set = set()

    def clone(self) -> "Table":
        """Independent copy (new rows list and key set; immutable parts shared)."""
        t = Table(self.name, self.columns)
        t.rows = list(self.rows)
        t.pk_keys = set(self.pk_keys)
        return t


class Storage:
    """The catalog: lowercase table name -> Table."""

    def __init__(self) -> None:
        self.tables: dict[str, Table] = {}

    def get(self, name: str) -> Table:
        """Case-insensitive lookup; SQLError if missing."""
        t = self.tables.get(name.lower())
        if t is None:
            raise SQLError(f"no such table: {name}")
        return t

    def create(self, name: str, columns: tuple[Column, ...]) -> None:
        """Add an empty table; SQLError if the name exists."""
        key = name.lower()
        if key in self.tables:
            raise SQLError(f"table already exists: {name}")
        self.tables[key] = Table(name, columns)

    def drop(self, name: str) -> None:
        """Remove a table; SQLError if missing."""
        key = name.lower()
        if key not in self.tables:
            raise SQLError(f"no such table: {name}")
        del self.tables[key]

    def snapshot(self) -> dict[str, Table]:
        """Copy of the whole catalog sharing nothing mutable with live storage."""
        return {k: t.clone() for k, t in self.tables.items()}

    def restore(self, snap: dict[str, Table]) -> None:
        """Adopt ``snap`` as the live catalog (the caller must drop its reference)."""
        self.tables = snap

    def fingerprint(self) -> tuple:
        """Hashable canonical dump of schema and data."""
        return tuple(sorted(
            (k, t.name, t.columns, tuple(t.rows)) for k, t in self.tables.items()))


def coerce_value(col: Column, value: object) -> object:
    """Validate/convert ``value`` for storing in ``col`` or raise SQLError."""
    if value is None:
        if col.not_null:
            raise SQLError(f"column {col.name} may not be NULL")
        return None
    kind = col.type_name
    t = type(value)
    if kind == "INT":
        if t is int:
            return value
    elif kind == "REAL":
        if t is int or t is float:
            try:
                return float(value)  # type: ignore[arg-type]
            except OverflowError:
                raise SQLError(f"value out of range for column {col.name}") from None
    elif kind == "TEXT":
        if t is str:
            return value
    elif kind == "BOOL":
        if t is bool:
            return value
    raise SQLError(f"type mismatch for column {col.name} ({kind})")
