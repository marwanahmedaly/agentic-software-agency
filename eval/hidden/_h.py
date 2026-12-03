"""Helpers shared by the hidden acceptance tests. minisql is imported lazily so a broken delivery
turns into per-test errors rather than an unloadable module."""
import os, sys
SRC = os.environ.get("MINISQL_SRC")
if SRC and SRC not in sys.path:
    sys.path.insert(0, SRC)

def new_db():
    from minisql import Database
    return Database()

def sqlerror():
    from minisql import SQLError
    return SQLError
