import unittest
from _h import new_db, sqlerror

class SelectMisc(unittest.TestCase):
    def setUp(self):
        self.db = new_db(); self.E = sqlerror()
        ex = self.db.execute
        ex("CREATE TABLE s (id INT, g TEXT, v INT)")
        ex("INSERT INTO s VALUES (1,'b',10),(2,'a',20),(3,'b',30),(4,NULL,40),(5,'a',NULL),(6,NULL,60),(7,'c',20)")
    def rows(self, sql): return self.db.execute(sql).rows
    def bad(self, sql):
        with self.assertRaises(self.E, msg=sql): self.db.execute(sql)

    def test_scan_order_is_insertion_order(self):
        self.assertEqual([r[0] for r in self.rows("SELECT id FROM s")], [1, 2, 3, 4, 5, 6, 7])

    def test_group_by_first_appearance_order(self):
        self.assertEqual(self.rows("SELECT g, COUNT(*) AS n FROM s GROUP BY g"),
                         [("b", 2), ("a", 2), (None, 2), ("c", 1)])

    def test_group_by_nulls_form_single_group_with_aggregates(self):
        self.assertEqual(self.rows("SELECT g, SUM(v) AS t, COUNT(v) AS c FROM s GROUP BY g"),
                         [("b", 40, 2), ("a", 20, 1), (None, 100, 2), ("c", 20, 1)])

    def test_distinct_keeps_first_appearance(self):
        self.assertEqual(self.rows("SELECT DISTINCT g FROM s"), [("b",), ("a",), (None,), ("c",)])
        self.assertEqual(self.rows("SELECT DISTINCT v FROM s WHERE v = 20 OR v = 10 OR v IS NULL"), [(10,), (20,), (None,)])

    def test_order_by_is_stable_on_ties(self):
        self.assertEqual([r[0] for r in self.rows("SELECT id FROM s ORDER BY v")], [5, 1, 2, 7, 3, 4, 6])
        self.assertEqual([r[0] for r in self.rows("SELECT id FROM s ORDER BY g")], [4, 6, 2, 5, 1, 3, 7])

    def test_order_by_desc_puts_nulls_last_and_is_stable(self):
        self.assertEqual([r[0] for r in self.rows("SELECT id FROM s ORDER BY v DESC")], [6, 4, 3, 2, 7, 1, 5])

    def test_order_by_multiple_keys_alias_ordinal_expression(self):
        ids = lambda sql: [r[0] for r in self.rows(sql)]
        self.assertEqual(ids("SELECT id, v AS w FROM s ORDER BY g DESC, w"), [7, 1, 3, 5, 2, 4, 6])
        self.assertEqual(ids("SELECT id, v AS w FROM s ORDER BY 2 DESC"), [6, 4, 3, 2, 7, 1, 5])
        self.assertEqual(ids("SELECT id FROM s ORDER BY v * -1"), [5, 6, 4, 3, 2, 7, 1])
        self.assertEqual(ids("SELECT id, g FROM s ORDER BY g DESC, id"), [7, 1, 3, 2, 5, 4, 6])

    def test_order_by_non_selected_column(self):
        self.assertEqual(self.rows("SELECT id FROM s ORDER BY v, id LIMIT 2"), [(5,), (1,)])

    def test_limit_offset(self):
        self.assertEqual(self.rows("SELECT id FROM s ORDER BY id LIMIT 3"), [(1,), (2,), (3,)])
        self.assertEqual(self.rows("SELECT id FROM s ORDER BY id LIMIT 3 OFFSET 2"), [(3,), (4,), (5,)])
        self.assertEqual(self.rows("SELECT id FROM s LIMIT 0"), [])
        self.assertEqual(self.rows("SELECT id FROM s ORDER BY id LIMIT 5 OFFSET 100"), [])
        self.assertEqual(self.rows("SELECT id FROM s ORDER BY id LIMIT 100 OFFSET 5"), [(6,), (7,)])
        self.assertEqual(len(self.rows("SELECT id FROM s LIMIT 100")), 7)

    def test_empty_aggregate_returns_exactly_one_row(self):
        r = self.db.execute("SELECT COUNT(*) AS n, COUNT(v) AS c, SUM(v) AS s, AVG(v) AS a, MIN(v) AS lo, MAX(g) AS hi FROM s WHERE id > 100")
        self.assertEqual(r.rows, [(0, 0, None, None, None, None)])
        self.assertEqual(self.rows("SELECT g, COUNT(*) AS n FROM s WHERE id > 100 GROUP BY g"), [])

    def test_aggregates_ignore_nulls_and_types(self):
        r = self.db.execute("SELECT COUNT(*) AS n, COUNT(v) AS c, COUNT(DISTINCT v) AS d, SUM(v) AS s, AVG(v) AS a, MIN(v) AS lo, MAX(v) AS hi, MIN(g) AS gl, MAX(g) AS gh FROM s")
        self.assertEqual(r.rows, [(7, 6, 5, 180, 30.0, 10, 60, "a", "c")])
        row = r.rows[0]
        self.assertIs(type(row[3]), int); self.assertIs(type(row[4]), float)
        self.db.execute("CREATE TABLE f (x REAL)")
        self.db.execute("INSERT INTO f VALUES (1), (2.5), (NULL)")
        r = self.db.execute("SELECT SUM(x) AS s, AVG(x) AS a, COUNT(x) AS c FROM f")
        self.assertEqual(r.rows, [(3.5, 1.75, 2)]); self.assertIs(type(r.rows[0][0]), float)
        self.db.execute("CREATE TABLE i (x INT)")
        self.db.execute("INSERT INTO i VALUES (1), (2)")
        r = self.db.execute("SELECT AVG(x) AS a, SUM(x) AS s FROM i")
        self.assertEqual(r.rows, [(1.5, 3)])
        self.db.execute("INSERT INTO i VALUES (3)")
        a = self.rows("SELECT AVG(x) FROM i")[0][0]
        self.assertEqual(a, 2.0); self.assertIs(type(a), float)

    def test_all_null_group_gives_null_aggregates(self):
        self.assertEqual(self.rows("SELECT g, SUM(v) AS s, MAX(v) AS m, COUNT(v) AS c FROM s WHERE id = 5 GROUP BY g"), [("a", None, None, 0)])

    def test_having_with_aggregates(self):
        self.assertEqual(self.rows("SELECT g, COUNT(*) AS n FROM s GROUP BY g HAVING COUNT(*) > 1"), [("b", 2), ("a", 2), (None, 2)])
        self.assertEqual(self.rows("SELECT g FROM s GROUP BY g HAVING SUM(v) >= 40"), [("b",), (None,)])
        self.assertEqual(self.rows("SELECT g FROM s GROUP BY g HAVING MAX(v) IS NULL"), [])

    def test_order_by_aggregate_and_expression_over_aggregates(self):
        self.assertEqual(self.rows("SELECT g, SUM(v) AS t FROM s GROUP BY g ORDER BY SUM(v) DESC"),
                         [(None, 100), ("b", 40), ("a", 20), ("c", 20)])
        self.assertEqual(self.rows("SELECT MAX(v) - MIN(v) AS spread FROM s"), [(50,)])
        self.assertEqual(self.rows("SELECT SUM(v) + COUNT(*) AS x FROM s"), [(187,)])

    def test_group_by_bare_column_rules(self):
        self.bad("SELECT id, COUNT(*) FROM s GROUP BY g")
        self.bad("SELECT g, v FROM s GROUP BY g")
        self.bad("SELECT g, COUNT(*) FROM s")
        self.bad("SELECT COUNT(*) FROM s HAVING v > 1")

    def test_result_column_names_for_aggregates_and_expressions(self):
        r = self.db.execute("SELECT COUNT(*), SUM(v), id + 1, g FROM s GROUP BY g, id")
        self.assertEqual(r.columns, ["COUNT(*)", "SUM(v)", "id + 1", "g"])

    def test_star_and_qualified_star_and_alias_scoping(self):
        self.db.execute("CREATE TABLE a (x INT, y INT)"); self.db.execute("CREATE TABLE b (x INT, z INT)")
        self.db.execute("INSERT INTO a VALUES (1, 2), (3, 4)"); self.db.execute("INSERT INTO b VALUES (1, 9), (1, 8)")
        r = self.db.execute("SELECT * FROM a JOIN b ON a.x = b.x")
        self.assertEqual(r.columns, ["x", "y", "x", "z"]); self.assertEqual(r.rows, [(1, 2, 1, 9), (1, 2, 1, 8)])
        r = self.db.execute("SELECT b.*, q.y FROM a AS q JOIN b ON q.x = b.x")
        self.assertEqual(r.columns, ["x", "z", "y"]); self.assertEqual(r.rows, [(1, 9, 2), (1, 8, 2)])
        self.bad("SELECT a.x FROM a q")            # original name invalid once aliased
        self.bad("SELECT x FROM a JOIN b ON a.x = b.x")   # ambiguous
        self.bad("SELECT a.x FROM a JOIN a ON a.x = a.x")  # same table twice without alias
        self.bad("SELECT * FROM a JOIN b ON x = 1")        # ambiguous in ON
        self.assertEqual(self.rows("SELECT q.x FROM a q JOIN a r ON q.x = r.x ORDER BY 1"), [(1,), (3,)])

    def test_join_row_order_is_left_major(self):
        self.db.execute("CREATE TABLE l (k INT, n TEXT)"); self.db.execute("CREATE TABLE r (k INT, m TEXT)")
        self.db.execute("INSERT INTO l VALUES (1,'l1'),(2,'l2'),(3,'l3')")
        self.db.execute("INSERT INTO r VALUES (2,'r1'),(1,'r2'),(2,'r3'),(9,'r4')")
        self.assertEqual(self.rows("SELECT l.n, r.m FROM l JOIN r ON l.k = r.k"),
                         [("l1", "r2"), ("l2", "r1"), ("l2", "r3")])
        self.assertEqual(self.rows("SELECT l.n, r.m FROM l LEFT JOIN r ON l.k = r.k"),
                         [("l1", "r2"), ("l2", "r1"), ("l2", "r3"), ("l3", None)])
        self.assertEqual(self.rows("SELECT l.n, r.m FROM l LEFT OUTER JOIN r ON l.k = r.k WHERE r.m IS NULL"), [("l3", None)])
        self.assertEqual(self.rows("SELECT l.n, r.m FROM l INNER JOIN r ON l.k = r.k AND r.m <> 'r3'"), [("l1", "r2"), ("l2", "r1")])

    def test_left_join_on_vs_where_semantics(self):
        self.db.execute("CREATE TABLE l (k INT)"); self.db.execute("CREATE TABLE r (k INT, tag TEXT)")
        self.db.execute("INSERT INTO l VALUES (1),(2)"); self.db.execute("INSERT INTO r VALUES (1,'x'),(2,'y')")
        self.assertEqual(self.rows("SELECT l.k, r.tag FROM l LEFT JOIN r ON l.k = r.k AND r.tag = 'x'"), [(1, "x"), (2, None)])
        self.assertEqual(self.rows("SELECT l.k, r.tag FROM l LEFT JOIN r ON l.k = r.k WHERE r.tag = 'x'"), [(1, "x")])

    def test_null_join_keys_never_match(self):
        self.db.execute("CREATE TABLE l (k INT)"); self.db.execute("CREATE TABLE r (k INT)")
        self.db.execute("INSERT INTO l VALUES (NULL),(1)"); self.db.execute("INSERT INTO r VALUES (NULL),(1)")
        self.assertEqual(self.rows("SELECT l.k, r.k FROM l JOIN r ON l.k = r.k"), [(1, 1)])
        self.assertEqual(self.rows("SELECT l.k, r.k FROM l LEFT JOIN r ON l.k = r.k"), [(None, None), (1, 1)])

    def test_unknown_names_in_select(self):
        self.bad("SELECT nope FROM s"); self.bad("SELECT s.nope FROM s"); self.bad("SELECT nope.id FROM s"); self.bad("SELECT * FROM s JOIN nope ON 1 = 1")

    def test_count_distinct_ignores_null_and_group(self):
        self.assertEqual(self.rows("SELECT COUNT(DISTINCT g) AS d FROM s"), [(3,)])
        self.assertEqual(self.rows("SELECT g, COUNT(DISTINCT v) AS d FROM s GROUP BY g"), [("b", 2), ("a", 1), (None, 2), ("c", 1)])

    def test_where_filters_before_grouping(self):
        self.assertEqual(self.rows("SELECT g, COUNT(*) AS n FROM s WHERE v > 15 GROUP BY g"), [("a", 1), ("b", 1), (None, 2), ("c", 1)])

    def test_expressions_in_select_list_with_table_columns(self):
        self.assertEqual(self.rows("SELECT id * 2 AS d, v + 1 AS w FROM s WHERE id <= 2"), [(2, 11), (4, 21)])
        self.assertEqual(self.rows("SELECT id FROM s WHERE v IS NULL OR g IS NULL"), [(4,), (5,), (6,)])
        self.assertEqual(self.rows("SELECT id FROM s WHERE g = 'a' OR g = 'c'"), [(2,), (5,), (7,)])
        self.assertEqual(self.rows("SELECT id FROM s WHERE NOT g = 'b'"), [(2,), (5,), (7,)])

    def test_select_is_snapshot_of_current_data(self):
        self.db.execute("UPDATE s SET v = v + 1")
        self.assertEqual(self.rows("SELECT v FROM s WHERE id = 1"), [(11,)])
        self.db.execute("DELETE FROM s WHERE id > 1")
        self.assertEqual(self.rows("SELECT COUNT(*) AS n FROM s"), [(1,)])

if __name__ == "__main__":
    unittest.main()
