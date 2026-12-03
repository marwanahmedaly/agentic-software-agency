import unittest
from _h import new_db, sqlerror

class DdlDml(unittest.TestCase):
    def setUp(self):
        self.db = new_db()
        self.E = sqlerror()
    def ex(self, s): return self.db.execute(s)
    def rows(self, s): return self.db.execute(s).rows

    def test_create_insert_select_star(self):
        self.ex("CREATE TABLE t (id INT PRIMARY KEY, name TEXT, score REAL, ok BOOL)")
        r = self.ex("INSERT INTO t VALUES (1, 'a', 1.5, TRUE), (2, 'b', 2, FALSE)")
        self.assertEqual(r.rowcount, 2)
        r = self.ex("SELECT * FROM t")
        self.assertEqual(r.columns, ["id", "name", "score", "ok"])
        self.assertEqual(r.rows, [(1, "a", 1.5, True), (2, "b", 2.0, False)])
        self.assertEqual(r.rowcount, 2)
        self.assertIs(type(r.rows[1][2]), float)
        self.assertIs(type(r.rows[0][3]), bool)

    def test_declared_column_casing_and_case_insensitive_names(self):
        self.ex("CREATE TABLE Things (Id INT, NaMe TEXT)")
        self.ex("insert into THINGS values (1, 'x')")
        r = self.ex("SELECT id, NAME FROM things")
        self.assertEqual(r.columns, ["Id", "NaMe"])
        self.assertEqual(r.rows, [(1, "x")])

    def test_insert_column_list_omitted_become_null(self):
        self.ex("CREATE TABLE t (a INT, b TEXT, c INT)")
        self.ex("INSERT INTO t (c, a) VALUES (3, 1)")
        self.assertEqual(self.rows("SELECT a, b, c FROM t"), [(1, None, 3)])

    def test_insert_reordered_columns_values_land_in_right_columns(self):
        self.ex("CREATE TABLE t (a INT, b TEXT)")
        self.ex("INSERT INTO t (b, a) VALUES ('x', 7)")
        self.assertEqual(self.rows("SELECT a, b FROM t"), [(7, "x")])

    def test_insert_omitted_not_null_column_fails(self):
        self.ex("CREATE TABLE t (a INT NOT NULL, b INT)")
        with self.assertRaises(self.E):
            self.ex("INSERT INTO t (b) VALUES (1)")
        self.assertEqual(self.rows("SELECT * FROM t"), [])

    def test_insert_wrong_value_count(self):
        self.ex("CREATE TABLE t (a INT, b INT)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (1)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (1, 2, 3)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t (a) VALUES (1, 2)")
        self.assertEqual(self.rows("SELECT * FROM t"), [])

    def test_multirow_insert_is_atomic(self):
        self.ex("CREATE TABLE t (a INT)")
        with self.assertRaises(self.E):
            self.ex("INSERT INTO t VALUES (1), (2), ('x')")
        self.assertEqual(self.rows("SELECT * FROM t"), [])

    def test_primary_key_duplicate_rejected_and_atomic(self):
        self.ex("CREATE TABLE t (id INT PRIMARY KEY, v INT)")
        self.ex("INSERT INTO t VALUES (1, 10)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (1, 11)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (2, 20), (3, 30), (2, 21)")
        self.assertEqual(self.rows("SELECT * FROM t"), [(1, 10)])

    def test_primary_key_implies_not_null(self):
        self.ex("CREATE TABLE t (id INT PRIMARY KEY)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (NULL)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t (id) VALUES (NULL)")

    def test_not_null_violation(self):
        self.ex("CREATE TABLE t (a TEXT NOT NULL)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (NULL)")
        self.ex("INSERT INTO t VALUES ('')")
        self.assertEqual(self.rows("SELECT * FROM t"), [("",)])

    def test_int_column_rejects_other_types(self):
        self.ex("CREATE TABLE t (a INT)")
        for bad in ("1.5", "2.0", "'3'", "TRUE"):
            with self.assertRaises(self.E, msg=bad):
                self.ex("INSERT INTO t VALUES (%s)" % bad)
        self.assertEqual(self.rows("SELECT * FROM t"), [])

    def test_real_column_accepts_int_stores_float(self):
        self.ex("CREATE TABLE t (a REAL)")
        self.ex("INSERT INTO t VALUES (3)")
        v = self.rows("SELECT a FROM t")[0][0]
        self.assertEqual(v, 3.0)
        self.assertIs(type(v), float)
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES ('x')")
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (TRUE)")

    def test_text_and_bool_columns_reject_other_types(self):
        self.ex("CREATE TABLE t (s TEXT, b BOOL)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t (s) VALUES (5)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t (b) VALUES (1)")
        with self.assertRaises(self.E): self.ex("INSERT INTO t (b) VALUES ('true')")
        self.ex("INSERT INTO t VALUES ('ok', TRUE)")
        self.assertEqual(self.rows("SELECT * FROM t"), [("ok", True)])

    def test_null_accepted_in_every_nullable_type(self):
        self.ex("CREATE TABLE t (a INT, b REAL, c TEXT, d BOOL)")
        self.ex("INSERT INTO t VALUES (NULL, NULL, NULL, NULL)")
        self.assertEqual(self.rows("SELECT * FROM t"), [(None, None, None, None)])

    def test_ddl_errors(self):
        self.ex("CREATE TABLE t (a INT)")
        with self.assertRaises(self.E): self.ex("CREATE TABLE t (a INT)")
        with self.assertRaises(self.E): self.ex("CREATE TABLE T (b INT)")
        with self.assertRaises(self.E): self.ex("DROP TABLE nope")
        with self.assertRaises(self.E): self.ex("CREATE TABLE d (a INT, A TEXT)")
        with self.assertRaises(self.E): self.ex("CREATE TABLE p (a INT PRIMARY KEY, b INT PRIMARY KEY)")
        with self.assertRaises(self.E): self.ex("CREATE TABLE q (a BLOB)")

    def test_drop_table_and_recreate(self):
        self.ex("CREATE TABLE t (a INT)")
        self.ex("INSERT INTO t VALUES (1)")
        self.ex("DROP TABLE t")
        with self.assertRaises(self.E): self.ex("SELECT * FROM t")
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (1)")
        self.ex("CREATE TABLE t (b TEXT)")
        self.assertEqual(self.rows("SELECT * FROM t"), [])

    def test_unknown_table_and_column_errors(self):
        self.ex("CREATE TABLE t (a INT)")
        for sql in ("SELECT * FROM nope", "SELECT zz FROM t", "INSERT INTO nope VALUES (1)", "INSERT INTO t (zz) VALUES (1)",
                    "UPDATE nope SET a = 1", "UPDATE t SET zz = 1", "DELETE FROM nope", "SELECT * FROM t WHERE zz = 1"):
            with self.assertRaises(self.E, msg=sql):
                self.ex(sql)

    def test_update_basic_rowcount_and_values(self):
        self.ex("CREATE TABLE t (id INT, v INT)")
        self.ex("INSERT INTO t VALUES (1, 10), (2, 20), (3, 30)")
        r = self.ex("UPDATE t SET v = v + 1 WHERE id >= 2")
        self.assertEqual(r.rowcount, 2)
        self.assertEqual(r.rows, [])
        self.assertEqual(self.rows("SELECT * FROM t"), [(1, 10), (2, 21), (3, 31)])
        self.assertEqual(self.ex("UPDATE t SET v = 0").rowcount, 3)
        self.assertEqual(self.ex("UPDATE t SET v = 1 WHERE id = 99").rowcount, 0)

    def test_update_uses_old_values_swap(self):
        self.ex("CREATE TABLE t (a INT, b INT)")
        self.ex("INSERT INTO t VALUES (1, 2)")
        self.ex("UPDATE t SET a = b, b = a")
        self.assertEqual(self.rows("SELECT a, b FROM t"), [(2, 1)])

    def test_update_checks_uniqueness_on_final_state(self):
        self.ex("CREATE TABLE u (id INT PRIMARY KEY)")
        self.ex("INSERT INTO u VALUES (1), (2), (3)")
        r = self.ex("UPDATE u SET id = id + 1")
        self.assertEqual(r.rowcount, 3)
        self.assertEqual(self.rows("SELECT id FROM u"), [(2,), (3,), (4,)])

    def test_update_is_atomic_on_constraint_violation(self):
        self.ex("CREATE TABLE u (id INT PRIMARY KEY, n TEXT)")
        self.ex("INSERT INTO u VALUES (1, 'a'), (2, 'b'), (3, 'c')")
        with self.assertRaises(self.E): self.ex("UPDATE u SET id = 2 WHERE id = 1")
        with self.assertRaises(self.E): self.ex("UPDATE u SET id = 7")
        with self.assertRaises(self.E): self.ex("UPDATE u SET n = NULL, id = NULL WHERE id = 3")
        self.assertEqual(self.rows("SELECT * FROM u"), [(1, "a"), (2, "b"), (3, "c")])

    def test_update_type_violation_changes_nothing(self):
        self.ex("CREATE TABLE t (a INT)")
        self.ex("INSERT INTO t VALUES (1), (2)")
        with self.assertRaises(self.E): self.ex("UPDATE t SET a = 'x'")
        with self.assertRaises(self.E): self.ex("UPDATE t SET a = a / 2")   # REAL into INT column
        self.assertEqual(self.rows("SELECT a FROM t"), [(1,), (2,)])

    def test_delete(self):
        self.ex("CREATE TABLE t (a INT)")
        self.ex("INSERT INTO t VALUES (1), (2), (3), (NULL)")
        self.assertEqual(self.ex("DELETE FROM t WHERE a >= 2").rowcount, 2)
        self.assertEqual(self.rows("SELECT a FROM t"), [(1,), (None,)])
        self.assertEqual(self.ex("DELETE FROM t WHERE a = 99").rowcount, 0)
        self.assertEqual(self.ex("DELETE FROM t").rowcount, 2)
        self.assertEqual(self.rows("SELECT * FROM t"), [])

    def test_delete_where_null_comparison_deletes_nothing(self):
        self.ex("CREATE TABLE t (a INT)")
        self.ex("INSERT INTO t VALUES (NULL), (1)")
        self.assertEqual(self.ex("DELETE FROM t WHERE a = NULL").rowcount, 0)
        self.assertEqual(self.ex("DELETE FROM t WHERE a IS NULL").rowcount, 1)

    def test_non_select_result_shape(self):
        for sql in ("CREATE TABLE t (a INT)",):
            r = self.ex(sql)
            self.assertEqual((r.columns, r.rows, r.rowcount), ([], [], 0))
        r = self.ex("INSERT INTO t VALUES (1)")
        self.assertEqual((r.columns, r.rows, r.rowcount), ([], [], 1))
        r = self.ex("DROP TABLE t")
        self.assertEqual((r.columns, r.rows, r.rowcount), ([], [], 0))

    def test_returned_rows_are_independent_copies(self):
        self.ex("CREATE TABLE t (a INT)")
        self.ex("INSERT INTO t VALUES (1), (2)")
        r = self.ex("SELECT a FROM t")
        self.assertIsInstance(r.rows, list)
        self.assertTrue(all(isinstance(x, tuple) for x in r.rows))
        r.rows.append((99,)); r.rows.clear()
        self.assertEqual(self.rows("SELECT a FROM t"), [(1,), (2,)])
        before = self.ex("SELECT a FROM t")
        self.ex("INSERT INTO t VALUES (3)")
        self.ex("UPDATE t SET a = 0")
        self.assertEqual(before.rows, [(1,), (2,)])

    def test_insert_constant_expressions_ok_column_refs_rejected(self):
        self.ex("CREATE TABLE t (a INT, s TEXT, r REAL)")
        self.ex("INSERT INTO t VALUES (1 + 2 * 3, 'a' || 'b', -2.5)")
        self.assertEqual(self.rows("SELECT * FROM t"), [(7, "ab", -2.5)])
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (a, 'x', 1)")

    def test_syntax_variants_semicolon_comments_case_whitespace(self):
        self.ex("create table t (a int);")
        self.ex("  INSERT   INTO t\n VALUES\t(1) ; ")
        self.ex("-- a comment\nINSERT INTO t VALUES (2) -- trailing\n")
        r = self.ex("SeLeCt A fRoM T -- done\n;")
        self.assertEqual(r.rows, [(1,), (2,)])

    def test_exactly_one_statement_and_nonempty(self):
        self.ex("CREATE TABLE t (a INT)")
        for sql in ("", "   ", "-- nothing", ";", "SELECT 1; SELECT 2", "INSERT INTO t VALUES (1); INSERT INTO t VALUES (2)"):
            with self.assertRaises(self.E, msg=repr(sql)):
                self.ex(sql)
        self.assertEqual(self.rows("SELECT * FROM t"), [])

    def test_string_literals_roundtrip(self):
        self.ex("CREATE TABLE t (s TEXT)")
        self.ex("INSERT INTO t VALUES ('it''s'), (''), ('a b  c'), ('semi;colon'), ('-- not a comment')")
        self.assertEqual(self.rows("SELECT s FROM t"), [("it's",), ("",), ("a b  c",), ("semi;colon",), ("-- not a comment",)])

    def test_two_databases_are_independent(self):
        other = new_db()
        self.ex("CREATE TABLE t (a INT)")
        with self.assertRaises(self.E): other.execute("SELECT * FROM t")
        other.execute("CREATE TABLE t (b TEXT)")
        self.assertEqual(self.ex("SELECT * FROM t").columns, ["a"])

if __name__ == "__main__":
    unittest.main()
