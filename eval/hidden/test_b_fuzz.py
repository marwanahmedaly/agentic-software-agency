import random, re, unittest
from _h import new_db, sqlerror

BASE = [
 "SELECT * FROM t", "SELECT a, b FROM t WHERE a > 1 AND b IS NOT NULL ORDER BY a DESC LIMIT 2 OFFSET 1",
 "SELECT b, COUNT(*) AS n, SUM(a) FROM t GROUP BY b HAVING COUNT(*) > 0 ORDER BY n",
 "SELECT t.a, u.c FROM t LEFT JOIN u ON t.a = u.a WHERE u.c LIKE 'x%' OR t.a IN (1, 2, NULL)",
 "SELECT DISTINCT a + 1 * 2 AS z, 'q' || 'r' FROM t WHERE a BETWEEN 1 AND 3 AND NOT b = 'k'",
 "INSERT INTO t (a, b) VALUES (5, 'z'), (6, NULL)", "UPDATE t SET a = a + 1, b = 'w' WHERE a <> 2",
 "DELETE FROM t WHERE a = 1 OR b IS NULL", "CREATE TABLE zz (p INT PRIMARY KEY NOT NULL, q TEXT, r REAL, s BOOL)",
 "SELECT COUNT(DISTINCT b), MIN(a), MAX(b), AVG(a) FROM t", "SELECT (1 + 2) * (3 - -4) / 2 % 3",
 "BEGIN", "COMMIT", "ROLLBACK", "DROP TABLE u", "SELECT 'it''s' -- c",
]
TOK = re.compile(r"\w+|'[^']*'|[^\s\w]")
KEYWORDS = ["SELECT", "FROM", "WHERE", "AND", "OR", "NOT", "NULL", "(", ")", ",", "'", "--", "*", "JOIN", "ON", "GROUP", "BY", "ORDER", "LIMIT", ";", "=", "IN", "LIKE", "IS", "AS", "VALUES"]

def fresh():
    db = new_db()
    db.execute("CREATE TABLE t (a INT, b TEXT)"); db.execute("INSERT INTO t VALUES (1,'k'),(2,'l'),(3,NULL)")
    db.execute("CREATE TABLE u (a INT, c TEXT)"); db.execute("INSERT INTO u VALUES (1,'xa'),(2,'yb')")
    return db

class Fuzz(unittest.TestCase):
    def run_cases(self, cases):
        E = sqlerror(); bad = []
        for sql in cases:
            db = fresh()
            try:
                db.execute(sql)
            except E:
                pass
            except BaseException as ex:                           # noqa
                bad.append("%s on %r" % (type(ex).__name__, sql[:80]))
            else:
                pass
            try:    # the engine must still be usable after any input
                r = db.execute("SELECT COUNT(*) AS n FROM t")
                if not isinstance(r.rows, list): bad.append("engine unusable after %r" % sql[:60])
            except sqlerror():
                pass
            except BaseException as ex:                           # noqa
                bad.append("post-state %s after %r" % (type(ex).__name__, sql[:60]))
        self.assertEqual(bad[:5], [], "%d bad cases of %d" % (len(bad), len(cases)))

    def test_fuzz_token_deletion(self):
        rng = random.Random(1); cases = []
        for _ in range(250):
            toks = TOK.findall(rng.choice(BASE))
            if toks: del toks[rng.randrange(len(toks))]
            cases.append(" ".join(toks))
        self.run_cases(cases)

    def test_fuzz_token_duplication_and_insertion(self):
        rng = random.Random(2); cases = []
        for _ in range(250):
            toks = TOK.findall(rng.choice(BASE)); i = rng.randrange(len(toks) + 1)
            toks.insert(i, rng.choice(toks) if rng.random() < .5 else rng.choice(KEYWORDS))
            cases.append(" ".join(toks))
        self.run_cases(cases)

    def test_fuzz_token_swap(self):
        rng = random.Random(3); cases = []
        for _ in range(250):
            toks = TOK.findall(rng.choice(BASE))
            if len(toks) > 1:
                i, j = rng.randrange(len(toks)), rng.randrange(len(toks)); toks[i], toks[j] = toks[j], toks[i]
            cases.append(" ".join(toks))
        self.run_cases(cases)

    def test_fuzz_character_flips(self):
        rng = random.Random(4); cases = []
        for _ in range(250):
            s = list(rng.choice(BASE))
            for _ in range(rng.randint(1, 3)):
                s[rng.randrange(len(s))] = rng.choice("()',;*=<>!|%_-+.\"\\\x00 \t\n09aZé中")
            cases.append("".join(s))
        self.run_cases(cases)

    def test_fuzz_every_prefix_of_valid_statements(self):
        cases = [q[:i] for q in BASE for i in range(len(q))]
        self.run_cases(cases)

    def test_fuzz_random_garbage(self):
        rng = random.Random(5); alphabet = "abcXYZ019 \t\n()',;*=<>!|%_-+./\\\"\x00é中\U0001F600"
        cases = ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 90))) for _ in range(300)]
        cases += ["SELECT " + "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 40))) for _ in range(150)]
        self.run_cases(cases)

    def test_fuzz_extreme_nesting_and_length(self):
        cases = ["SELECT " + "(" * n + "1" + ")" * n for n in (50, 300, 1000, 5000)]
        cases += ["SELECT " + "(" * 400, "SELECT " + ")" * 400, "SELECT " + "-" * 3000 + "1", "SELECT " + "NOT " * 2000 + "TRUE",
                  "SELECT " + "1+" * 5000 + "1", "SELECT TRUE" + " OR TRUE" * 3000,
                  "SELECT 1 WHERE 1 IN (" + ",".join(["1"] * 5000) + ")", "SELECT '" + "x" * 200000 + "'", "SELECT " + "9" * 5000,
                  "SELECT * FROM t WHERE " + " AND ".join(["a > 0"] * 2000), "INSERT INTO t VALUES " + ",".join(["(1,'x')"] * 3000),
                  "SELECT " + "COUNT(" * 500 + "a" + ")" * 500 + " FROM t", "SELECT " + "a" * 100000 + " FROM t"]
        self.run_cases(cases)

    def test_fuzz_unicode_identifiers_and_strings(self):
        cases = ["SELECT 'é中\U0001F600' AS x", "SELECT é FROM t", "CREATE TABLE 中 (a INT)", "SELECT 'a\x00b'",
                 "SELECT a FROM t WHERE b = 'é'", "INSERT INTO t VALUES (1, '\U0001F600')", "SELECT 1   + 2", "SELECT  1", "﻿SELECT 1"]
        self.run_cases(cases)

if __name__ == "__main__":
    unittest.main()
