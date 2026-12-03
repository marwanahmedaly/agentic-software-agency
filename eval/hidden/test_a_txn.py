import unittest
from _h import new_db, sqlerror

class Txn(unittest.TestCase):
    def setUp(self):
        self.db = new_db(); self.E = sqlerror()
        self.db.execute("CREATE TABLE t (id INT PRIMARY KEY, v TEXT)")
        self.db.execute("INSERT INTO t VALUES (1, 'a'), (2, 'b')")
    def ex(self, s): return self.db.execute(s)
    def rows(self, s="SELECT * FROM t"): return self.db.execute(s).rows

    def test_rollback_undoes_insert_update_delete(self):
        self.ex("BEGIN")
        self.ex("INSERT INTO t VALUES (3, 'c')"); self.ex("UPDATE t SET v = 'z' WHERE id = 1"); self.ex("DELETE FROM t WHERE id = 2")
        self.assertEqual(self.rows(), [(1, "z"), (3, "c")])
        r = self.ex("ROLLBACK")
        self.assertEqual((r.columns, r.rows, r.rowcount), ([], [], 0))
        self.assertEqual(self.rows(), [(1, "a"), (2, "b")])

    def test_commit_makes_changes_permanent(self):
        self.ex("BEGIN"); self.ex("INSERT INTO t VALUES (3, 'c')"); self.ex("COMMIT")
        self.assertEqual(self.rows(), [(1, "a"), (2, "b"), (3, "c")])
        with self.assertRaises(self.E): self.ex("ROLLBACK")
        self.assertEqual(self.rows(), [(1, "a"), (2, "b"), (3, "c")])

    def test_rollback_undoes_create_table(self):
        self.ex("BEGIN"); self.ex("CREATE TABLE n (x INT)"); self.ex("INSERT INTO n VALUES (1)")
        self.assertEqual(self.rows("SELECT * FROM n"), [(1,)])
        self.ex("ROLLBACK")
        with self.assertRaises(self.E): self.ex("SELECT * FROM n")
        self.ex("CREATE TABLE n (y TEXT)")
        self.assertEqual(self.ex("SELECT * FROM n").columns, ["y"])

    def test_rollback_undoes_drop_table_with_data(self):
        self.ex("BEGIN"); self.ex("DROP TABLE t")
        with self.assertRaises(self.E): self.ex("SELECT * FROM t")
        self.ex("ROLLBACK")
        self.assertEqual(self.rows(), [(1, "a"), (2, "b")])
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (1, 'dup')")

    def test_bad_transaction_state_errors(self):
        with self.assertRaises(self.E): self.ex("COMMIT")
        with self.assertRaises(self.E): self.ex("ROLLBACK")
        self.ex("BEGIN")
        with self.assertRaises(self.E): self.ex("BEGIN")
        self.ex("ROLLBACK")
        self.ex("BEGIN"); self.ex("COMMIT")          # can begin again after finishing
        with self.assertRaises(self.E): self.ex("COMMIT")

    def test_failed_statement_inside_transaction_keeps_it_open(self):
        self.ex("BEGIN")
        self.ex("INSERT INTO t VALUES (3, 'c')")
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (3, 'dup')")
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (4, 'd'), (2, 'dup')")
        with self.assertRaises(self.E): self.ex("SELECT * FROM nope")
        self.ex("INSERT INTO t VALUES (5, 'e')")
        self.assertEqual(self.rows(), [(1, "a"), (2, "b"), (3, "c"), (5, "e")])
        self.ex("COMMIT")
        self.assertEqual(self.rows(), [(1, "a"), (2, "b"), (3, "c"), (5, "e")])

    def test_rollback_after_failed_statement_restores_original(self):
        self.ex("BEGIN"); self.ex("DELETE FROM t WHERE id = 1")
        with self.assertRaises(self.E): self.ex("UPDATE t SET id = 'x'")      # row 2 still matches, so the type check must fire
        self.ex("ROLLBACK")
        self.assertEqual(self.rows(), [(1, "a"), (2, "b")])

    def test_autocommit_statement_atomicity_outside_transaction(self):
        with self.assertRaises(self.E): self.ex("INSERT INTO t VALUES (7, 'g'), (1, 'dup')")
        self.assertEqual(self.rows(), [(1, "a"), (2, "b")])
        with self.assertRaises(self.E): self.ex("COMMIT")      # no transaction was left open by the failure

    def test_results_obtained_before_rollback_are_unaffected(self):
        self.ex("BEGIN"); self.ex("INSERT INTO t VALUES (3, 'c')")
        inside = self.ex("SELECT * FROM t")
        self.ex("ROLLBACK")
        self.assertEqual(inside.rows, [(1, "a"), (2, "b"), (3, "c")])
        self.assertEqual(self.rows(), [(1, "a"), (2, "b")])

    def test_transaction_keywords_case_insensitive_and_semicolon(self):
        self.ex("begin;"); self.ex("insert into t values (9, 'q')"); self.ex("Rollback ;")
        self.assertEqual(self.rows("SELECT COUNT(*) AS n FROM t"), [(2,)])

    def test_rollback_restores_state_for_subsequent_pk_checks(self):
        self.ex("BEGIN"); self.ex("INSERT INTO t VALUES (3, 'c')"); self.ex("ROLLBACK")
        self.ex("INSERT INTO t VALUES (3, 'again')")
        self.assertEqual(self.rows("SELECT v FROM t WHERE id = 3"), [("again",)])

    def test_multiple_transactions_in_sequence(self):
        self.ex("BEGIN"); self.ex("UPDATE t SET v = 'x'"); self.ex("COMMIT")
        self.ex("BEGIN"); self.ex("UPDATE t SET v = 'y'"); self.ex("ROLLBACK")
        self.assertEqual(self.rows(), [(1, "x"), (2, "x")])

if __name__ == "__main__":
    unittest.main()
