import unittest
from _h import new_db, sqlerror

BAD = [
 "SELECT", "SELECT FROM t", "SELECT * FROM", "SELECT 1 +", "SELECT (1", "SELECT 1)", "SELECT 'abc", "SELECT * FROM t WHERE",
 "SELECT * FROM t ORDER", "SELECT * FROM t ORDER BY", "SELECT * FROM t GROUP", "SELECT * FROM t LIMIT", "SELECT * FROM t LIMIT -1",
 "SELECT * FROM t LIMIT 1.5", "SELECT * FROM t LIMIT x", "SELECT * FROM t OFFSET 1", "SELECT * FROM t JOIN", "SELECT * FROM t JOIN t",
 "SELECT a,, a FROM t", "SELECT a a a FROM t", "SELECT 1 2", "SELECT * FROM t t t2 t3", "SELECT * FROM t WHERE a = = 1",
 "SELECT * FROM t WHERE a BETWEEN 1", "SELECT * FROM t WHERE a IN ()", "SELECT * FROM t WHERE a IN 1", "SELECT * FROM t WHERE a LIKE",
 "SELECT * FROM t WHERE a IS", "SELECT * FROM t WHERE a IS 5", "SELECT COUNT( FROM t", "SELECT a FROM t HAVING", "SELECT \"a\" FROM t",
 "INSERT INTO", "INSERT INTO t", "INSERT INTO t VALUES", "INSERT INTO t VALUES ()", "INSERT INTO t VALUES (1,)", "INSERT INTO t (a VALUES (1)",
 "INSERT t VALUES (1)", "INSERT INTO t VALUES (1) (2)", "INSERT INTO t VALUES (1),", "INSERT INTO t () VALUES ()",
 "CREATE", "CREATE TABLE", "CREATE TABLE x", "CREATE TABLE x ()", "CREATE TABLE x (a)", "CREATE TABLE x (a BLOB)", "CREATE TABLE x (a INT,)",
 "CREATE TABLE x (a INT PRIMARY)", "CREATE TABLE x (a INT NOT)", "CREATE INDEX i ON t (a)", "CREATE TABLE 1x (a INT)", "CREATE TABLE x (1a INT)",
 "DROP", "DROP t", "DROP TABLE", "UPDATE", "UPDATE t", "UPDATE t SET", "UPDATE t SET a", "UPDATE t SET a = ", "UPDATE t SET a = 1,", "UPDATE SET a = 1",
 "DELETE", "DELETE t", "DELETE FROM", "DELETE FROM t WHERE", "BEGIN TRANSACTION NOW", "COMMIT WORK PLEASE", "ROLLBACK TO x",
 "FOO", "FOO BAR", "SELECT 1 @ 2", "SELECT #", "SELECT 1 ~ 2", "SELECT $1", "SELECT ?", "SELECT 1 FROM t;;", "SELECT 1; DROP TABLE t",
 "SELECT 'a' 'b'", "SELECT 1..2", "SELECT 1.2.3", "SELECT * FROM t WHERE a = 1 AND", "SELECT * FROM t WHERE (a = 1", "SELECT * FROM t WHERE a = 1)",
 "SELECT * FROM (SELECT 1)", "SELECT (SELECT 1)", "SELECT * FROM t WHERE a IN (SELECT 1)", "SELECT * FROM t UNION SELECT * FROM t",
 "\x00", "SELECT \x00", "SELECT 1 /* c */", "SELECT * FROM t ORDER BY 0", "SELECT * FROM t ORDER BY 99", "SELECT a FROM t GROUP BY 1 HAVING",
]

class Errors(unittest.TestCase):
    def setUp(self):
        self.db = new_db(); self.E = sqlerror()
        self.db.execute("CREATE TABLE t (a INT)")
        self.db.execute("INSERT INTO t VALUES (1), (2)")

def _make(sql):
    def t(self):
        try:
            self.db.execute(sql)
        except self.E:
            pass
        except BaseException as ex:                      # noqa
            self.fail("%r raised %s instead of SQLError: %s" % (sql, type(ex).__name__, ex))
        else:
            self.fail("%r should have raised SQLError but succeeded" % sql)
        self.assertEqual(self.db.execute("SELECT a FROM t").rows, [(1,), (2,)], "state changed by failed statement")
    t.__doc__ = repr(sql)
    return t

for _i, _s in enumerate(BAD):
    setattr(Errors, "test_error_%03d" % _i, _make(_s))

if __name__ == "__main__":
    unittest.main()
