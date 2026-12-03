import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _support import SQLTestCase  # noqa: E402

EMP = [(1, "ann", 1, 100), (2, "bob", 1, 200), (3, "cy", 2, None), (4, "di", None, 50)]


class TransactionTests(SQLTestCase):
    def test_TXN_01_rollback_restores_data(self):
        """R-TXN-01, R-TXN-03 / AC-TXN-01."""
        self.load_emp()
        for s in ("BEGIN",):
            res = self.db.execute(s)
            self.assertEqual((res.columns, res.rows, res.rowcount), ([], [], 0))
        self.ok("INSERT INTO emp VALUES (5,'ed',1,1)")
        self.ok("UPDATE emp SET sal = 0")
        self.ok("DELETE FROM emp WHERE id = 1")
        res = self.db.execute("ROLLBACK")
        self.assertEqual((res.columns, res.rows, res.rowcount), ([], [], 0))
        self.check("SELECT * FROM emp", EMP, ["id", "name", "dept_id", "sal"])

    def test_TXN_02_rollback_undoes_create(self):
        """R-TXN-03 / AC-TXN-02."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("CREATE TABLE x (a INT)")
        self.ok("INSERT INTO x VALUES (1)")
        self.ok("ROLLBACK")
        self.err("SELECT * FROM x")
        self.ok("CREATE TABLE x (b TEXT)")
        self.check("SELECT * FROM x", [], ["b"])

    def test_TXN_02b_rollback_undoes_drop(self):
        """R-TXN-03 / AC-TXN-02."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("DROP TABLE emp")
        self.err("SELECT * FROM emp")
        self.ok("ROLLBACK")
        self.check("SELECT COUNT(*) FROM emp", [(4,)])
        self.check("SELECT * FROM emp", EMP)

    def test_TXN_02c_rollback_undoes_drop_and_recreate_with_other_schema(self):
        """R-TXN-03 / AC-TXN-02."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("DROP TABLE emp")
        self.ok("CREATE TABLE emp (z INT)")
        self.ok("INSERT INTO emp VALUES (9)")
        self.ok("ROLLBACK")
        self.check("SELECT * FROM emp", EMP, ["id", "name", "dept_id", "sal"])

    def test_TXN_03_commit_is_permanent(self):
        """R-TXN-04 / AC-TXN-03."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("INSERT INTO emp VALUES (5,'ed',1,1)")
        self.ok("CREATE TABLE x (a INT)")
        res = self.db.execute("COMMIT")
        self.assertEqual((res.columns, res.rows, res.rowcount), ([], [], 0))
        self.err("ROLLBACK")
        self.check("SELECT COUNT(*) FROM emp", [(5,)])
        self.check("SELECT * FROM x", [], ["a"])

    def test_TXN_03b_commit_then_begin_rollback_keeps_committed_data(self):
        """R-TXN-04."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("DELETE FROM emp WHERE id > 2")
        self.ok("COMMIT")
        self.ok("BEGIN")
        self.ok("DELETE FROM emp")
        self.ok("ROLLBACK")
        self.check("SELECT id FROM emp", [(1,), (2,)])

    def test_TXN_04_state_errors(self):
        """R-TXN-02 / AC-TXN-04."""
        self.ok("BEGIN")
        self.err("BEGIN")
        self.ok("ROLLBACK")          # still open after the failed BEGIN
        self.err("ROLLBACK")

    def test_TXN_04b_commit_rollback_outside_transaction(self):
        """R-TXN-02 / AC-TXN-04."""
        self.err("COMMIT")
        self.err("ROLLBACK")
        self.ok("BEGIN")
        self.ok("COMMIT")
        self.err("COMMIT")
        self.ok("BEGIN")
        self.ok("ROLLBACK")
        self.err("ROLLBACK")
        self.err("COMMIT")

    def test_TXN_04c_failed_begin_does_not_discard_pending_changes(self):
        """R-TXN-02, R-TXN-05: a failing BEGIN inside a txn changes nothing."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("DELETE FROM emp WHERE id = 1")
        self.err("BEGIN")
        self.check("SELECT COUNT(*) FROM emp", [(3,)])
        self.ok("ROLLBACK")
        self.check("SELECT COUNT(*) FROM emp", [(4,)])

    def test_TXN_05_failed_statements_keep_txn_open(self):
        """R-TXN-05 / AC-TXN-05."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("INSERT INTO emp VALUES (10,'a',1,1)")
        self.err("INSERT INTO emp VALUES (10,'dup',1,1)")
        self.err("INSERT INTO emp VALUES (11,'b',1,1),(12,NULL,1,1)")
        self.err("UPDATE emp SET name = NULL")
        self.err("SELECT nope FROM emp")
        self.err("CREATE TABLE emp (a INT)")
        self.ok("INSERT INTO emp VALUES (13,'c',1,1)")
        self.ok("COMMIT")
        self.check("SELECT id FROM emp WHERE id >= 10", [(10,), (13,)])
        self.check("SELECT name FROM emp WHERE id = 10", [("a",)])

    def test_TXN_05b_failed_statement_then_rollback_restores_original(self):
        """R-TXN-05, R-TXN-03."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("UPDATE emp SET sal = 1")
        self.err("UPDATE emp SET sal = 'x'")
        self.ok("ROLLBACK")
        self.check("SELECT * FROM emp", EMP)

    def test_TXN_06_autocommit_statement_atomicity(self):
        """R-TXN-06 / AC-TXN-06."""
        self.load_emp()
        self.err("INSERT INTO emp VALUES (20,'a',1,1),(20,'b',1,1)")
        self.check("SELECT id FROM emp WHERE id = 20", [])
        self.ok("BEGIN")
        self.ok("ROLLBACK")

    def test_TXN_07_snapshot_isolation_and_repeated_rollback(self):
        """R-TXN-07 / AC-TXN-07."""
        self.load_emp()
        self.ok("BEGIN")
        r = self.db.execute("SELECT * FROM emp")
        self.ok("UPDATE emp SET name = 'x'")
        self.ok("ROLLBACK")
        self.assertEqual(r.rows, EMP)
        self.check("SELECT name FROM emp ORDER BY id", [("ann",), ("bob",), ("cy",), ("di",)])
        self.ok("BEGIN")
        self.ok("UPDATE emp SET name = 'y'")
        self.ok("ROLLBACK")
        self.check("SELECT name FROM emp ORDER BY id", [("ann",), ("bob",), ("cy",), ("di",)])
        self.ok("BEGIN")
        self.ok("UPDATE emp SET name = 'k'")
        self.ok("COMMIT")
        self.ok("BEGIN")
        self.ok("ROLLBACK")
        self.check("SELECT name FROM emp ORDER BY id", [("k",), ("k",), ("k",), ("k",)])

    def test_TXN_07b_changes_after_rollback_do_not_corrupt_next_rollback(self):
        """R-TXN-07: write after ROLLBACK (outside txn), then BEGIN/ROLLBACK keeps that write."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("DELETE FROM emp")
        self.ok("ROLLBACK")
        self.ok("INSERT INTO emp VALUES (5,'ed',1,1)")
        self.ok("BEGIN")
        self.ok("DELETE FROM emp WHERE id = 5")
        self.ok("ROLLBACK")
        self.check("SELECT id FROM emp", [(1,), (2,), (3,), (4,), (5,)])

    def test_TXN_07c_result_rows_held_across_commit_and_later_changes(self):
        """R-TXN-07, R-API-12."""
        self.load_emp()
        self.ok("BEGIN")
        r = self.db.execute("SELECT id FROM emp ORDER BY id")
        self.ok("DELETE FROM emp")
        self.ok("COMMIT")
        self.assertEqual(r.rows, [(1,), (2,), (3,), (4,)])
        self.check("SELECT COUNT(*) FROM emp", [(0,)])

    def test_TXN_07d_reads_inside_txn_see_own_writes(self):
        """R-TXN-03 (visibility inside the transaction)."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("INSERT INTO emp VALUES (5,'ed',1,1)")
        self.check("SELECT COUNT(*) FROM emp", [(5,)])
        self.ok("CREATE TABLE x (a INT)")
        self.ok("INSERT INTO x VALUES (1),(2)")
        self.check("SELECT SUM(a) FROM x", [(3,)])
        self.ok("ROLLBACK")

    def test_TXN_08_rollback_restores_order_and_pk_index(self):
        """R-TXN-03 / AC-TXN-08."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("DELETE FROM emp WHERE id = 1")
        self.ok("INSERT INTO emp VALUES (1,'new',1,1)")
        self.ok("ROLLBACK")
        self.err("INSERT INTO emp VALUES (1,'dup',1,1)")
        self.check("SELECT id FROM emp", [(1,), (2,), (3,), (4,)])
        self.check("SELECT name FROM emp WHERE id = 1", [("ann",)])

    def test_TXN_08b_rollback_frees_keys_inserted_in_txn(self):
        """R-TXN-03: key 50 inserted inside the txn is insertable again after ROLLBACK."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("INSERT INTO emp VALUES (50,'tmp',1,1)")
        self.err("INSERT INTO emp VALUES (50,'tmp2',1,1)")
        self.ok("ROLLBACK")
        self.ok("INSERT INTO emp VALUES (50,'real',1,1)")
        self.check("SELECT name FROM emp WHERE id = 50", [("real",)])

    def test_TXN_09_failed_ddl_keeps_txn_open(self):
        """R-TXN-05 / AC-TXN-09."""
        self.ok("BEGIN")
        self.err("DROP TABLE nope")
        self.ok("CREATE TABLE y (a INT)")
        self.ok("COMMIT")
        self.check("SELECT * FROM y", [], ["a"])

    def test_TXN_10_syntax_variants(self):
        """R-TXN-01 / AC-TXN-10."""
        self.ok("begin")
        self.ok("Commit")
        self.ok("BEGIN;")
        self.ok("RollBack")
        self.errs(["BEGIN WORK", "BEGIN TRANSACTION", "COMMIT x", "ROLLBACK TO sp", "SAVEPOINT s", "BEGIN BEGIN", "END"])

    def test_TXN_10b_failed_syntax_inside_txn_keeps_txn(self):
        """R-TXN-05: even a syntax error leaves the transaction open and untouched."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("DELETE FROM emp WHERE id = 1")
        self.err("SELEC 1")
        self.err("BEGIN WORK")
        self.ok("ROLLBACK")
        self.check("SELECT COUNT(*) FROM emp", [(4,)])

    def test_TXN_11_many_cycles(self):
        """R-TXN-03/07: 200 BEGIN/INSERT/ROLLBACK cycles leave the table unchanged and consistent."""
        self.load_emp()
        for i in range(200):
            self.db.execute("BEGIN")
            self.db.execute("INSERT INTO emp VALUES (100, 'tmp', 1, %d)" % i)
            self.db.execute("ROLLBACK")
        self.check("SELECT * FROM emp", EMP)
        self.ok("INSERT INTO emp VALUES (100,'real',1,1)")
        self.check("SELECT COUNT(*) FROM emp", [(5,)])

    def test_TXN_12_rollback_of_update_changing_pk(self):
        """R-TXN-03: PK index restored after rolled back PK update."""
        self.load_emp()
        self.ok("BEGIN")
        self.ok("UPDATE emp SET id = id + 10")
        self.ok("INSERT INTO emp VALUES (1,'free',1,1)")
        self.ok("ROLLBACK")
        self.check("SELECT id FROM emp", [(1,), (2,), (3,), (4,)])
        self.err("INSERT INTO emp VALUES (1,'dup',1,1)")
        self.ok("INSERT INTO emp VALUES (11,'ok',1,1)")

    def test_TXN_13_two_tables_rolled_back_together(self):
        """R-TXN-03: all tables restored at once."""
        self.load_both()
        self.ok("BEGIN")
        self.ok("DELETE FROM emp")
        self.ok("DELETE FROM dept")
        self.ok("DROP TABLE dept")
        self.ok("ROLLBACK")
        self.check("SELECT COUNT(*) FROM emp", [(4,)])
        self.check("SELECT COUNT(*) FROM dept", [(3,)])


if __name__ == "__main__":
    unittest.main()
