import time, unittest
from _h import new_db

def make_p(db, n=5000):
    db.execute("CREATE TABLE p (id INT PRIMARY KEY, grp INT, v INT, s TEXT)")
    db.execute("INSERT INTO p VALUES " + ",".join("(%d,%d,%d,'s%d')" % (i, i % 50, i % 1000, i) for i in range(n)))

class Perf(unittest.TestCase):
    def test_perf_bulk_insert_5000_rows(self):
        db = new_db(); t = time.perf_counter(); make_p(db); dt = time.perf_counter() - t
        self.assertEqual(db.execute("SELECT COUNT(*) AS n FROM p").rows, [(5000,)])
        self.assertLess(dt, 10.0, "bulk insert took %.2fs" % dt)

    def test_perf_individual_inserts_with_primary_key(self):
        db = new_db(); db.execute("CREATE TABLE p (id INT PRIMARY KEY, v INT)")
        t = time.perf_counter()
        for i in range(5000): db.execute("INSERT INTO p VALUES (%d, %d)" % (i, i))
        dt = time.perf_counter() - t
        self.assertEqual(db.execute("SELECT COUNT(*) AS n FROM p").rows, [(5000,)])
        self.assertLess(dt, 30.0, "5000 single inserts took %.2fs" % dt)

    def test_perf_where_scan_under_2s(self):
        db = new_db(); make_p(db)
        t = time.perf_counter(); r = db.execute("SELECT id FROM p WHERE v > 500 AND grp <> 7 AND s LIKE 's1%'"); dt = time.perf_counter() - t
        exp = [(i,) for i in range(5000) if i % 1000 > 500 and i % 50 != 7 and ("s%d" % i).startswith("s1")]
        self.assertEqual(r.rows, exp)
        self.assertLess(dt, 2.0, "WHERE scan took %.2fs" % dt)

    def test_perf_group_by_under_2s(self):
        db = new_db(); make_p(db)
        t = time.perf_counter(); r = db.execute("SELECT grp, COUNT(*) AS n, SUM(v) AS s, AVG(v) AS a FROM p GROUP BY grp ORDER BY grp"); dt = time.perf_counter() - t
        self.assertEqual(len(r.rows), 50)
        self.assertEqual(r.rows[0], (0, 100, sum(i % 1000 for i in range(0, 5000, 50)), sum(i % 1000 for i in range(0, 5000, 50)) / 100))
        self.assertLess(dt, 2.0, "GROUP BY took %.2fs" % dt)

    def test_perf_equality_join_1000x1000_under_10s(self):
        db = new_db(); db.execute("CREATE TABLE a (k INT, x INT)"); db.execute("CREATE TABLE b (k INT, y INT)")
        db.execute("INSERT INTO a VALUES " + ",".join("(%d,%d)" % (i, i * 2) for i in range(1000)))
        db.execute("INSERT INTO b VALUES " + ",".join("(%d,%d)" % (999 - i, i * 3) for i in range(1000)))
        t = time.perf_counter(); r = db.execute("SELECT a.k, a.x, b.y FROM a JOIN b ON a.k = b.k ORDER BY a.k"); dt = time.perf_counter() - t
        self.assertEqual(len(r.rows), 1000)
        self.assertEqual(r.rows[0], (0, 0, 999 * 3)); self.assertEqual(r.rows[999], (999, 1998, 0))
        self.assertLess(dt, 10.0, "join took %.2fs" % dt)

if __name__ == "__main__":
    unittest.main()
