class SQLError(Exception):
    """The only exception type that may escape Database.execute."""
    def __init__(self, message: str = "SQL error") -> None:
        super().__init__(message or "SQL error")   # message is never empty (R-ERR-01)
