"""Differential tests: the same query is run on minisql and on sqlite3 (used here ONLY as an oracle, in the evaluator)
and results must be identical. Only constructs whose semantics are the same in both engines are used."""
import sqlite3, unittest
from _h import new_db

DDL = [
    "CREATE TABLE emp (id INT PRIMARY KEY, name TEXT NOT NULL, dept_id INT, salary INT, bonus REAL, boss INT)",
    "CREATE TABLE dept (id INT PRIMARY KEY, dname TEXT NOT NULL, city TEXT)",
    "CREATE TABLE proj (pid INT, emp_id INT, hours INT, title TEXT)",
    "INSERT INTO dept VALUES (1,'Eng','Paris'),(2,'Sales','Berlin'),(3,'Ops','Paris'),(4,'Legal',NULL)",
    "INSERT INTO emp VALUES (1,'Ann',1,5000,500.0,NULL),(2,'Bob',1,4000,NULL,1),(3,'Cy',2,4000,300.5,1),(4,'Dee',2,NULL,NULL,3),"
    "(5,'Eve',NULL,3500,100.0,1),(6,'Fay',3,3000,0.0,3),(7,'Gus',1,6000,1000.0,1),(8,'Hal',NULL,NULL,NULL,NULL),"
    "(9,'Ivy',3,3000,250.0,6),(10,'Jo',2,4500,NULL,3),(11,'Kim',1,4000,50.0,2),(12,'Lee',99,2000,10.0,7)",
    "INSERT INTO proj VALUES (1,1,10,'alpha'),(1,2,20,'alpha'),(1,7,5,'alpha'),(2,2,15,'beta'),(2,3,NULL,'beta'),(3,3,8,'a_b%'),"
    "(3,9,12,'a_b%'),(4,NULL,7,'gamma'),(5,11,30,NULL),(5,11,5,'delta'),(6,100,9,'orphan')",
]

# (category, sql, ordered, compare_column_names)
Q = []
def add(cat, sql, ordered=True, cols=False): Q.append((cat, sql, ordered, cols))

# ---- select / where / expressions
add("select", "SELECT * FROM emp ORDER BY id", True, True)
add("select", "SELECT name, salary FROM emp WHERE salary > 3500 ORDER BY id", True, True)
add("select", "SELECT id FROM emp WHERE salary >= 4000 AND bonus IS NULL ORDER BY id")
add("select", "SELECT id FROM emp WHERE dept_id = 1 OR dept_id = 3 ORDER BY id")
add("select", "SELECT id FROM emp WHERE NOT (salary < 4000) ORDER BY id")
add("select", "SELECT id FROM emp WHERE salary IS NULL OR bonus IS NULL ORDER BY id")
add("select", "SELECT id FROM emp WHERE dept_id IN (1, 3) ORDER BY id")
add("select", "SELECT id FROM emp WHERE dept_id NOT IN (1, 3) ORDER BY id")
add("select", "SELECT id FROM emp WHERE dept_id IN (1, NULL) ORDER BY id")
add("select", "SELECT id FROM emp WHERE dept_id NOT IN (1, NULL) ORDER BY id")
add("select", "SELECT id FROM emp WHERE name LIKE 'A%' ORDER BY id")
add("select", "SELECT id FROM emp WHERE name LIKE '%e' ORDER BY id")
add("select", "SELECT id FROM emp WHERE name LIKE '_o_' ORDER BY id")
add("select", "SELECT id FROM emp WHERE name NOT LIKE '%a%' ORDER BY id")
add("select", "SELECT id FROM emp WHERE salary BETWEEN 3000 AND 4500 ORDER BY id")
add("select", "SELECT id FROM emp WHERE salary NOT BETWEEN 3000 AND 4500 ORDER BY id")
add("select", "SELECT id, salary * 2 AS dbl, salary + bonus AS tot FROM emp ORDER BY id", True, True)
add("select", "SELECT id, -salary AS neg FROM emp WHERE id < 5 ORDER BY id")
add("select", "SELECT id, salary % 7 AS m FROM emp ORDER BY id")
add("select", "SELECT DISTINCT dept_id FROM emp ORDER BY dept_id")
add("select", "SELECT DISTINCT salary, dept_id FROM emp ORDER BY salary, dept_id")
add("select", "SELECT name FROM emp WHERE id > 3 AND id < 9 AND (salary > 3000 OR bonus > 100) ORDER BY id")
add("select", "SELECT 1 AS one FROM dept", False, True)
add("select", "SELECT id FROM emp WHERE bonus > 100.5 ORDER BY id")
add("select", "SELECT id FROM emp WHERE bonus = 0 ORDER BY id")
add("select", "SELECT id FROM emp WHERE salary = 4000 ORDER BY id")
add("select", "SELECT id, name || '-' || name AS dbl FROM emp WHERE id <= 3 ORDER BY id")
add("select", "SELECT title FROM proj WHERE title LIKE 'a_b%' ORDER BY pid, emp_id")
add("select", "SELECT pid, emp_id FROM proj WHERE title LIKE '%ph%' ORDER BY pid, emp_id")
add("select", "SELECT pid, emp_id, hours * 2 AS h2 FROM proj WHERE hours IS NOT NULL ORDER BY pid, emp_id, hours")
add("select", "SELECT id FROM emp WHERE id <> 5 AND NOT (dept_id = 1) ORDER BY id")
add("select", "SELECT id FROM emp WHERE (salary > 3000 AND dept_id = 1) OR (salary < 3000 AND dept_id = 99) ORDER BY id")
add("select", "SELECT id FROM emp WHERE salary + 500 > 4500 ORDER BY id")
add("select", "SELECT id FROM emp WHERE boss = id - 1 ORDER BY id")
# ---- order / limit
add("order", "SELECT id, salary FROM emp ORDER BY salary, id", True, True)
add("order", "SELECT id, salary FROM emp ORDER BY salary DESC, id")
add("order", "SELECT id FROM emp ORDER BY dept_id DESC, salary ASC, id")
add("order", "SELECT name FROM emp ORDER BY id LIMIT 5")
add("order", "SELECT name FROM emp ORDER BY id LIMIT 5 OFFSET 3")
add("order", "SELECT name FROM emp ORDER BY id LIMIT 0")
add("order", "SELECT name FROM emp ORDER BY id LIMIT 5 OFFSET 100")
add("order", "SELECT id, salary AS s FROM emp ORDER BY s DESC, id", True, True)
add("order", "SELECT id, salary FROM emp ORDER BY 2, 1")
add("order", "SELECT id, salary FROM emp ORDER BY 2 DESC, 1 DESC")
add("order", "SELECT id FROM emp ORDER BY salary * -1, id")
add("order", "SELECT name FROM emp ORDER BY name DESC")
add("order", "SELECT id FROM emp WHERE dept_id IS NOT NULL ORDER BY bonus, id LIMIT 4 OFFSET 1")
# ---- group / aggregates
add("group", "SELECT dept_id, COUNT(*) AS n FROM emp GROUP BY dept_id ORDER BY dept_id", True, True)
add("group", "SELECT dept_id, COUNT(salary) AS n, SUM(salary) AS s, MIN(salary) AS lo, MAX(salary) AS hi FROM emp GROUP BY dept_id ORDER BY dept_id")
add("group", "SELECT dept_id, AVG(salary) AS a FROM emp GROUP BY dept_id ORDER BY dept_id")
add("group", "SELECT dept_id, SUM(bonus) AS s FROM emp GROUP BY dept_id ORDER BY dept_id")
add("group", "SELECT id, MAX(bonus) AS b FROM emp GROUP BY id ORDER BY id")
add("group", "SELECT COUNT(*) AS n, COUNT(salary) AS c, COUNT(DISTINCT salary) AS d, SUM(salary) AS s, AVG(salary) AS a, MIN(name) AS mn, MAX(name) AS mx FROM emp")
add("group", "SELECT COUNT(*) AS n, SUM(salary) AS s, MIN(salary) AS m, AVG(salary) AS a, COUNT(salary) AS c FROM emp WHERE id > 1000")
add("group", "SELECT dept_id, COUNT(*) AS n FROM emp WHERE id > 1000 GROUP BY dept_id")
add("group", "SELECT dept_id, COUNT(*) AS n FROM emp GROUP BY dept_id HAVING COUNT(*) > 1 ORDER BY dept_id")
add("group", "SELECT dept_id, SUM(salary) AS s FROM emp GROUP BY dept_id HAVING SUM(salary) >= 10000 ORDER BY dept_id")
add("group", "SELECT dept_id FROM emp GROUP BY dept_id HAVING AVG(salary) > 3600 ORDER BY dept_id")
add("group", "SELECT dept_id, COUNT(*) AS n FROM emp GROUP BY dept_id ORDER BY COUNT(*) DESC, dept_id")
add("group", "SELECT dept_id, salary, COUNT(*) AS n FROM emp GROUP BY dept_id, salary ORDER BY dept_id, salary")
add("group", "SELECT COUNT(DISTINCT dept_id) AS d FROM emp")
add("group", "SELECT salary, COUNT(DISTINCT dept_id) AS d FROM emp GROUP BY salary ORDER BY salary")
add("group", "SELECT SUM(salary) + COUNT(*) AS x FROM emp")
add("group", "SELECT MAX(salary) - MIN(salary) AS spread FROM emp")
add("group", "SELECT pid, COUNT(*) AS n, SUM(hours) AS h, AVG(hours) AS a FROM proj GROUP BY pid ORDER BY pid")
add("group", "SELECT title, COUNT(*) AS n FROM proj GROUP BY title ORDER BY title")
add("group", "SELECT dept_id, COUNT(*) AS n FROM emp WHERE salary > 3000 GROUP BY dept_id HAVING COUNT(*) >= 2 ORDER BY dept_id")
# ---- joins
add("join", "SELECT e.name, d.dname FROM emp e INNER JOIN dept d ON e.dept_id = d.id ORDER BY e.id", True, True)
add("join", "SELECT e.name, d.dname FROM emp e JOIN dept d ON e.dept_id = d.id WHERE d.city = 'Paris' ORDER BY e.id")
add("join", "SELECT e.id, d.dname FROM emp AS e LEFT JOIN dept AS d ON e.dept_id = d.id ORDER BY e.id")
add("join", "SELECT d.dname, e.name FROM dept d LEFT JOIN emp e ON e.dept_id = d.id ORDER BY d.id, e.id")
add("join", "SELECT d.dname, COUNT(e.id) AS n FROM dept d LEFT JOIN emp e ON e.dept_id = d.id GROUP BY d.dname ORDER BY d.dname")
add("join", "SELECT d.dname FROM dept d LEFT JOIN emp e ON e.dept_id = d.id WHERE e.id IS NULL ORDER BY d.id")
add("join", "SELECT e.id, d.dname FROM emp e LEFT JOIN dept d ON e.dept_id = d.id AND d.city = 'Paris' ORDER BY e.id")
add("join", "SELECT e.name, b.name AS boss FROM emp e JOIN emp b ON e.boss = b.id ORDER BY e.id")
add("join", "SELECT e.name, b.name AS boss FROM emp e LEFT JOIN emp b ON e.boss = b.id ORDER BY e.id")
add("join", "SELECT e.name, d.dname, p.title FROM emp e JOIN dept d ON e.dept_id = d.id JOIN proj p ON p.emp_id = e.id ORDER BY e.id, p.pid, p.hours")
add("join", "SELECT e.name, p.title FROM emp e LEFT JOIN proj p ON p.emp_id = e.id ORDER BY e.id, p.pid, p.hours")
add("join", "SELECT a.id, b.id AS bid FROM emp a JOIN emp b ON a.salary < b.salary AND a.dept_id = b.dept_id ORDER BY a.id, b.id")
add("join", "SELECT COUNT(*) AS n FROM emp a JOIN emp b ON a.id <> b.id")
add("join", "SELECT d.dname, SUM(p.hours) AS h FROM dept d JOIN emp e ON e.dept_id = d.id JOIN proj p ON p.emp_id = e.id GROUP BY d.dname ORDER BY d.dname")
add("join", "SELECT * FROM dept d JOIN emp e ON e.dept_id = d.id ORDER BY e.id", True, True)
add("join", "SELECT e.*, d.dname FROM emp e JOIN dept d ON d.id = e.dept_id ORDER BY e.id", True, True)
add("join", "SELECT p.pid, e.name FROM proj p LEFT JOIN emp e ON p.emp_id = e.id ORDER BY p.pid, p.emp_id, p.hours")
add("join", "SELECT d.city, COUNT(*) AS n FROM dept d JOIN emp e ON e.dept_id = d.id GROUP BY d.city ORDER BY d.city")
add("join", "SELECT e.id, d.dname FROM emp e JOIN dept d ON d.id = e.dept_id WHERE e.salary > 3500 AND d.city IS NOT NULL ORDER BY e.id LIMIT 3")
add("join", "SELECT x.id FROM emp x JOIN emp y ON x.boss = y.id JOIN emp z ON y.boss = z.id ORDER BY x.id")

def norm(v):
    if v is None: return ("n",)
    if isinstance(v, bool): return ("b", v)
    if isinstance(v, int): return ("i", v)
    if isinstance(v, float): return ("f", round(v, 9))
    return ("s", v)

def nrows(rows, ordered):
    out = [tuple(norm(v) for v in r) for r in rows]
    return out if ordered else sorted(out, key=repr)

_oracle = sqlite3.connect(":memory:", check_same_thread=False)
_oracle.execute("PRAGMA case_sensitive_like = ON")
for _s in DDL: _oracle.execute(_s)

class Diff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = new_db()
        for s in DDL:
            cls.db.execute(s)

def _make(i, cat, sql, ordered, cols):
    def t(self):
        cur = _oracle.execute(sql)
        exp_cols = [d[0] for d in cur.description]
        exp = nrows(cur.fetchall(), ordered)
        res = self.db.execute(sql)
        got = nrows(res.rows, ordered)
        self.assertEqual(got, exp, "\nSQL: %s\n" % sql)
        if cols:
            self.assertEqual(res.columns, exp_cols, "column names differ for: " + sql)
    t.__doc__ = sql
    return t

for _i, (_c, _s, _o, _k) in enumerate(Q):
    setattr(Diff, "test_diff_%s_%02d" % (_c, _i), _make(_i, _c, _s, _o, _k))

if __name__ == "__main__":
    unittest.main()
