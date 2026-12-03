import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import SQLTestCase  # noqa: E402

N_BIG = 5000


def _timed(db, sql):
    t0 = time.perf_counter()
    res = db.execute(sql)
    return res, time.perf_counter() - t0


class PerformanceTests(SQLTestCase):
    """Only the three bars of the brief are asserted; data loading is outside the timer."""

    def _load_big(self):
        self.ok("CREATE TABLE big (id INT PRIMARY KEY, g INT, v INT)")
        for start in range(0, N_BIG, 500):
            vals = ",".join("(%d,%d,%d)" % (i, i % 50, i * 7 % 1000) for i in range(start, start + 500))
            self.ok("INSERT INTO big VALUES " + vals, rowcount=500)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM big").rows, [(N_BIG,)])

    def test_PERF_01_where_scan_under_2s(self):
        """R-PERF-01 / AC-PERF-01."""
        self._load_big()
        res, dt = _timed(self.db, "SELECT id FROM big WHERE v = 3 AND g < 25")
        expected = [(i,) for i in range(N_BIG) if i * 7 % 1000 == 3 and i % 50 < 25]
        self.assertEqual(res.rows, expected)
        self.assertLess(dt, 2.0, "WHERE scan took %.3fs" % dt)
        res, dt = _timed(self.db, "SELECT id FROM big WHERE v < 10 AND g < 25")
        expected = [(i,) for i in range(N_BIG) if i * 7 % 1000 < 10 and i % 50 < 25]
        self.assertGreater(len(expected), 0)
        self.assertEqual(res.rows, expected)
        self.assertLess(dt, 2.0, "WHERE scan 2 took %.3fs" % dt)
        res, dt = _timed(self.db, "SELECT COUNT(*) FROM big WHERE v > 500")
        self.assertEqual(res.rows, [(sum(1 for i in range(N_BIG) if i * 7 % 1000 > 500),)])
        self.assertLess(dt, 2.0, "COUNT scan took %.3fs" % dt)

    def test_PERF_02_group_by_under_2s(self):
        """R-PERF-02 / AC-PERF-02: 50 groups of 100 rows, groups in first-appearance order g = 0..49."""
        self._load_big()
        res, dt = _timed(self.db, "SELECT g, COUNT(*), SUM(v), AVG(v) FROM big GROUP BY g")
        expected = []
        for g in range(50):
            vs = [i * 7 % 1000 for i in range(N_BIG) if i % 50 == g]
            expected.append((g, 100, sum(vs), sum(vs) / 100))
        self.assertEqual(res.rows, expected)
        self.assertEqual(len(res.rows), 50)
        self.assertLess(dt, 2.0, "GROUP BY took %.3fs" % dt)

    def _load_join_tables(self):
        for t in ("a", "b"):
            self.ok("CREATE TABLE %s (id INT PRIMARY KEY, k INT)" % t)
            vals = ",".join("(%d,%d)" % (i, i % 100) for i in range(1000))
            self.ok("INSERT INTO %s VALUES %s" % (t, vals), rowcount=1000)

    def test_PERF_03_equality_join_count_under_10s(self):
        """R-PERF-03 / AC-PERF-03: 100 keys x (10 x 10) matches = 10000."""
        self._load_join_tables()
        res, dt = _timed(self.db, "SELECT COUNT(*) FROM a JOIN b ON a.k = b.k")
        self.assertEqual(res.rows, [(10000,)])
        self.assertLess(dt, 10.0, "join took %.3fs" % dt)

    def test_PERF_03b_equality_join_on_key_under_10s(self):
        """R-PERF-03 / AC-PERF-03: 1000 rows in left order, inner and left."""
        self._load_join_tables()
        res, dt = _timed(self.db, "SELECT a.id, b.id FROM a JOIN b ON a.id = b.id")
        self.assertEqual(res.rows, [(i, i) for i in range(1000)])
        self.assertLess(dt, 10.0, "inner join took %.3fs" % dt)
        res, dt = _timed(self.db, "SELECT a.id, b.id FROM a LEFT JOIN b ON a.id = b.id")
        self.assertEqual(res.rows, [(i, i) for i in range(1000)])
        self.assertLess(dt, 10.0, "left join took %.3fs" % dt)
        res, dt = _timed(self.db, "SELECT COUNT(*) FROM a LEFT JOIN b ON a.k = b.k")
        self.assertEqual(res.rows, [(10000,)])
        self.assertLess(dt, 10.0, "left join (k) took %.3fs" % dt)

    def test_PERF_03c_join_output_of_10000_rows_has_exact_order(self):
        """R-JOIN-04 at scale: left-major, right order inside (a.id 0 matches b ids 0,100,...,900)."""
        self._load_join_tables()
        res, dt = _timed(self.db, "SELECT a.id, b.id FROM a JOIN b ON a.k = b.k")
        self.assertEqual(len(res.rows), 10000)
        self.assertEqual(res.rows[0:11], [(0, 0), (0, 100), (0, 200), (0, 300), (0, 400), (0, 500), (0, 600),
                                          (0, 700), (0, 800), (0, 900), (1, 1)])
        self.assertEqual(res.rows[-1], (999, 999))
        self.assertLess(dt, 10.0)

    def test_PERF_04_order_by_5000_rows_is_correct(self):
        """R-ORD-01 at scale (correctness; the 2 s bound of AC-PERF-04 is informational and not asserted)."""
        self._load_big()
        res = self.db.execute("SELECT id, v FROM big ORDER BY v DESC, id")
        expected = sorted(((i, i * 7 % 1000) for i in range(N_BIG)), key=lambda r: (-r[1], r[0]))
        self.assertEqual(res.rows, expected)


if __name__ == "__main__":
    unittest.main()
