"""Tiny benchmark for minisql. Run from the repo root:  python eval/benchmark.py
Reports best-of-3 wall-clock seconds for the performance scenarios in the client brief (plus a few extras)."""
import pathlib, random, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "workspace" / "src"))
from minisql import Database

def best(fn, n=3):
    t = []
    for _ in range(n):
        s = time.perf_counter(); fn(); t.append(time.perf_counter() - s)
    return min(t)

rnd = random.Random(7)
db = Database()
db.execute("CREATE TABLE big (id INT PRIMARY KEY, grp INT, val REAL, name TEXT)")
rows = ", ".join(f"({i}, {i % 50}, {rnd.random()*100:.3f}, 'n{i}')" for i in range(5000))
t_insert = best(lambda: (lambda d: (d.execute("CREATE TABLE big (id INT PRIMARY KEY, grp INT, val REAL, name TEXT)"),
                                    d.execute("INSERT INTO big VALUES " + rows)))(Database()))
db.execute("INSERT INTO big VALUES " + rows)
db.execute("CREATE TABLE a (id INT PRIMARY KEY, k INT)"); db.execute("CREATE TABLE b (id INT PRIMARY KEY, k INT)")
db.execute("INSERT INTO a VALUES " + ", ".join(f"({i}, {i})" for i in range(1000)))
db.execute("INSERT INTO b VALUES " + ", ".join(f"({i}, {i})" for i in range(1000)))
singles = Database(); singles.execute("CREATE TABLE s (id INT PRIMARY KEY, v INT)")
def many_inserts():
    d = Database(); d.execute("CREATE TABLE s (id INT PRIMARY KEY, v INT)")
    for i in range(2000): d.execute(f"INSERT INTO s VALUES ({i}, {i})")

tests = [
    ("INSERT 5,000 rows (one multi-row statement)", "-", t_insert),
    ("2,000 single-row INSERT statements", "-", best(many_inserts)),
    ("WHERE scan, 5,000 rows", "< 2 s", best(lambda: db.execute("SELECT * FROM big WHERE val > 50 AND name LIKE 'n1%'"))),
    ("GROUP BY + AVG, 5,000 rows", "< 2 s", best(lambda: db.execute("SELECT grp, COUNT(*), AVG(val) FROM big GROUP BY grp"))),
    ("ORDER BY on 5,000 rows", "-", best(lambda: db.execute("SELECT * FROM big ORDER BY val DESC LIMIT 10"))),
    ("Equality join 1,000 x 1,000", "< 10 s", best(lambda: db.execute("SELECT a.id, b.id FROM a JOIN b ON a.k = b.k"))),
    ("Non-equality join 1,000 x 1,000 (nested loop)", "-", best(lambda: db.execute("SELECT COUNT(*) FROM a JOIN b ON a.k < b.k"), 1)),
]
print(f"{'scenario':50} {'limit':8} {'seconds':>9}")
for n, lim, s in tests:
    print(f"{n:50} {lim:8} {s:9.3f}")
