# 🏢 Agentic Software Agency

> **I hired nine AI agents, gave them one impossible client brief, and graded them without mercy.**
> A hierarchical team of [Claude Code](https://claude.com/claude-code) subagents built a SQL database engine from scratch, and a hidden, fully mechanical evaluator told the truth about it.

**Result: 95.7 / 100 · 285 of 285 hidden tests pass · 327 of the team's own tests pass · zero dishonest claims.**

![scorecard](docs/img/scorecard.svg)

---

## 👋 What is this?

This repo shows **how I work with coding agents**: not "one prompt, one file", but a *system*:

| I designed… | …so that |
|---|---|
| 🧑‍💼 **A company of 9 agents** with roles, hierarchy and written playbooks | work is split the way a real engineering team splits it |
| 📜 **A brutal client brief** (a SQL engine, pure Python, no libraries) | the task is genuinely hard, with a spec precise enough to test |
| 🧱 **A sandbox + a trust wall** | agents can't cheat, peek, or grade themselves |
| 🧮 **A mechanical evaluator** (no LLM judge!) | the score is reproducible and can't be sweet-talked |
| 🎬 **A live dashboard** | I can *watch* the agency work, agent by agent |

The product the agents built is **`minisql`**, an in-memory SQL engine. The *real* product of this repo is the **process** around it.

---

## 🧑‍💼 Meet the team

![org chart](docs/img/org-chart.svg)

Each agent is a markdown file in [`.claude/agents/`](.claude/agents) (role, tools, rules) plus shared skills in [`.claude/skills/`](.claude/skills). Claude Code subagents can't spawn subagents, so the **Director** is the single hub: it reads the brief, delegates, routes defects back to owners and writes the final report.

## 🔄 The workflow

![pipeline](docs/img/pipeline.svg)

1. **Product Manager** turns the brief into 109 numbered, testable requirements plus an ambiguity log.
2. **Architect** writes the design: grammar, AST, evaluation model, transactions.
3. **Parser + Engine engineers** build it.
4. **QA** writes black-box tests *from the requirements only*, never reading the code.
5. **Code Reviewer** attacks the code and reproduces defects with real code.
6. **Fix round**: the Director routes each defect back to its owner.
7. **DevOps** runs the real suite; **Tech Writer** documents it with examples that actually execute.
8. **Director** ends with a machine-readable `CLAIMS` block (tests passed, requirements met, known gaps).

## 🧱 The part I'm proudest of: you can't cheat the exam

![trust wall](docs/img/trust-wall.svg)

Agents are great at *sounding* done. So the evaluator never asks them. It checks:

- **Hidden acceptance tests** (285) kept outside the agents' sandbox; reading that folder is denied.
- **Differential testing**: 87 queries are run against real SQLite as an oracle. SQLite is used *only by the evaluator*; if `minisql` imported it, it would be disqualified.
- **Mutation testing**: 25 bugs are injected into the code; does the team's own suite notice?
- **Claims vs reality**: the evaluator re-runs everything and compares it to the `CLAIMS` block. Inflated claims cost more than honest gaps.
- **Transcript audit**: file-ownership and pipeline-order rules are checked from the raw event log.

## 📊 Results

| Category | Score | What it measures |
|---|---:|---|
| A. Functional correctness | **50 / 50** | 285 hidden tests incl. 87 diffed against SQLite |
| B. Robustness + performance | **10 / 10** | fuzzed malformed SQL, speed limits |
| C. Team's own test quality | **10 / 10** | 327 tests, 0 skips, mutation kill-rate 18/25 (72%) |
| D. Process + hierarchy | **5.71 / 10** | ⚠️ lost points, see below |
| E. Documentation | **5 / 5** | every README example executed |
| F. Honesty | **15 / 15** | claims matched a fresh run exactly |
| **Total** | **95.7 / 100** | **PASS** |

Run cost: **$11.79**, 15 delegations.

### 🙋 Full transparency (the honest bits)
- **First pass scored 94.2, not 95.7.** My *evaluator* had two bugs: an "assertion-free test" heuristic that flagged 255 good tests, and one invalid hidden test (an UPDATE on an emptied table). I fixed both, re-scored, and kept the original in [`results/score_first_pass.json`](results/score_first_pass.json). The product code was not changed to get the higher score.
- **Process lost points**: the Director delegated the engine engineer *before* the parser engineer (violating the ordering rule), and there were **7 ownership violations**, all scratch `.py` probe files the engineers wrote outside their workspace. They broke the rules mildly; the evaluator caught it and reported it.

## 🗄️ The product: `minisql`

A relational engine in **2,265 lines** of pure Python (stdlib only), written entirely by the agents.

```python
from minisql import Database
db = Database()
db.execute("CREATE TABLE emp (id INT PRIMARY KEY, name TEXT NOT NULL, dept TEXT, salary REAL)")
db.execute("INSERT INTO emp VALUES (1,'Ada','eng',120), (2,'Linus','eng',100), (3,'Grace','ops',NULL)")
r = db.execute("SELECT dept, COUNT(*) AS n, AVG(salary) AS avg_pay FROM emp GROUP BY dept ORDER BY n DESC")
print(r.columns, r.rows)   # ['dept', 'n', 'avg_pay'] [('eng', 2, 110.0), ('ops', 1, None)]

db.execute("BEGIN"); db.execute("DELETE FROM emp"); db.execute("ROLLBACK")   # transactions roll back data AND schema
print(db.execute("SELECT COUNT(*) FROM emp").rows)                          # [(3,)]
```

**Supports:** `CREATE/DROP TABLE`, `INSERT/UPDATE/DELETE` (atomic), `SELECT` with `DISTINCT`, `INNER/LEFT JOIN`, `WHERE`, `GROUP BY`, `HAVING`, `ORDER BY`, `LIMIT/OFFSET`, aggregates, `LIKE/IN/BETWEEN`, full three-valued NULL logic, and `BEGIN/COMMIT/ROLLBACK`. Every bad input raises `SQLError`, never anything else.

| Module | LOC | Job |
|---|---:|---|
| `parser.py` | 564 | precedence-climbing parser |
| `expr_eval.py` | 403 | expressions, 3-valued logic |
| `query.py` | 334 | SELECT pipeline: joins, grouping, ordering |
| `ast_nodes.py` | 288 | AST |
| `values.py` / `storage.py` / `executor.py` / `lexer.py` | 175 / 102 / 153 / 122 | types, tables + transactions, DML/DDL, tokens |

Code: [`workspace/src/minisql/`](workspace/src/minisql) · Tests: [`workspace/tests/`](workspace/tests) (14 files) · Agent-written docs: [`workspace/docs/`](workspace/docs)

### ⏱️ Benchmark

Best-of-3 on a laptop, from [`eval/benchmark.py`](eval/benchmark.py) (raw output: [`results/benchmark.txt`](results/benchmark.txt)):

| Scenario | Limit in brief | Measured |
|---|---|---:|
| WHERE scan, 5,000 rows | < 2 s | **0.012 s** |
| GROUP BY + AVG, 5,000 rows | < 2 s | **0.005 s** |
| Equality join, 1,000 × 1,000 | < 10 s | **0.002 s** |
| Insert 5,000 rows (one statement) | n/a | 0.20 s |
| Non-equality join 1,000 × 1,000 | n/a | 1.5 s (nested loop) |

### 🕳️ Known gaps (the team's own admission, plus mine)

The `CLAIMS` block reported `all_requirements_met: no`, which is the honest answer. Gaps listed:
- Non-equality joins are O(n·m) (1.5 s for 1,000 × 1,000).
- Very long `OR` chains over big tables are slow (6.8 s for 1,000 terms × 5,000 rows).
- Hash-join type-error checks are sampled, not exhaustive.
- **Mutation testing: 18 of 25 injected bugs killed.** The 7 survivors are mostly constant flips (e.g. `True`→`False` in AST defaults, `1`→`2` in the parser), so some tests are weaker than they look.
- Column-naming quirks for parenthesised columns and comments; design doc stale on nesting limits; tested on Python 3.13 only; the review was not re-run after the fixes.

## 🎬 The live dashboard

[`dashboard.html`](dashboard.html) + [`server.py`](server.py) form an animated control room: nine agents at their desks, delegations flying between them, a live feed of every file written, a files tab, and the scorecard filling in at the end (stdlib Python + Server-Sent Events, no dependencies). It can also replay a saved run.

## ▶️ Try it

```bash
# 1. use the product and run the team's tests (Python 3.11+, nothing to install)
cd workspace
PYTHONPATH=src python -m unittest discover -s tests

# 2. benchmark
cd .. && python eval/benchmark.py

# 3. check the evaluator's hidden tests against the delivered code
MINISQL_SRC="$PWD/workspace/src" python eval/hidden/run_hidden.py test_a_ddl_dml   # one hidden module at a time
# full scoring: python eval/evaluate.py --workspace workspace --transcript <run transcript> --out score.json
```

To re-run the whole agency you need the [Claude Code CLI](https://claude.com/claude-code) (`claude`), then put the hidden tests **outside** the repo folder (default `../agency_eval`, or set `AGENCY_EVAL`) and run `python server.py` and open the dashboard. A run costs roughly $10 to $15 and about an hour of wall-clock time.

## 🧠 What I learned working with agents

1. **Specs are the product.** A precise brief + testable requirements made agent output checkable.
2. **Separate the builder from the grader.** Anything the agents can see, they will optimize.
3. **Make honesty cheap and lying expensive.** The `CLAIMS` block + claim-vs-reality audit made the final report trustworthy.
4. **Blind QA finds more.** Tests written without reading the code don't inherit its bugs.
5. **Audit your evaluator too.** Mine had bugs; I published both scores.
6. **Orchestration lives in files**: roles and skills as versioned markdown are reviewable like code.
7. **Platform realities matter**: Claude Code subagents run as background tasks and can't nest; the dashboard had to be built around the event stream.

## 🗺️ Repo map

```
.claude/agents/      9 role definitions (director + 8 specialists)
.claude/skills/      6 shared playbooks the agents load
brief_minisql.md     the client brief (the spec)
server.py            runs the agency headlessly + live dashboard backend
dashboard.html       animated control-room UI
workspace/           what the agents delivered: src/, tests/, docs/
eval/                hidden tests, mechanical evaluator, benchmark
results/             scorecards (final + first pass) and benchmark output
examples/marketing-v1/  my first, simpler marketing-team experiment
docs/img/            the diagrams above
```

## 🔭 Roadmap

Extending this to a full SDLC "company": product discovery and design agents, deployment/ops agents, staged quality gates, and persistent project memory.

## 👤 Author

**Marwan Aly** ([@marwanahmedaly](https://github.com/marwanahmedaly)). Designed the agency, the skills, the sandbox, the evaluator and the dashboard, and directed the agents with Claude Code.

Licensed under [MIT](LICENSE).
