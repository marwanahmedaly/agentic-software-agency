# CI report (final run)

Generated (UTC): 2026-12-03T07:16:10Z (timestamp taken at the start of the run script; all results below come from that single run)
Python: 3.13.1 (MSC v.1942 64 bit, AMD64), Windows 11

## Commands run (from `workspace/`)
1. `python run_tests.py --slow 40`  (exit code 0)
2. `PYTHONPATH=src python -m unittest discover -s tests`  (the brief's command; exit code 0)
3. `PYTHONPATH=src python -c "import minisql; print(minisql.__all__)"`  (exit code 0)
4. Case-insensitive text search for the forbidden module name over every file under `workspace/` (`__pycache__` excluded)
5. AST import scan of every `.py` under `workspace/src` (absolute imports compared with `sys.stdlib_module_names`)
6. Extraction of every ```` ```python ```` block from `README.md` and `docs/06_usage.md`; each block written to its own file and run with `PYTHONPATH=src`, cwd `workspace/`

All of this was driven by one helper script kept outside the workspace; `run_tests.py`, `src/` and `tests/` were not modified. `Makefile`, `pyproject.toml`, `make test`, mutation testing, `-W error`, `-X dev`: not run.

## Test numbers (copied from real output)
Verbatim summary line from `python run_tests.py`:

    UNITTEST_SUMMARY: ran=327 failures=0 errors=0 skipped=0

| ran | passed | failed | errors | skipped |
|---|---|---|---|---|
| 327 | 327 (ran - failures - errors - skipped) | 0 | 0 | 0 |

- run_tests.py: `Ran 327 tests in 9.731s` / `OK`, exit code 0.
- Brief command (2): `Ran 327 tests in 11.225s` / `OK`, exit code 0.
- Import check (3): `['Database', 'SQLError', 'Result']`.

## Failing / erroring tests
Verbatim from run_tests.py:

    FAILING TESTS:
      (none)

## Performance tests (whole-test wall time incl. setup, from run_tests.py slowest list)
| test | seconds | brief bar |
|---|---|---|
| test_PERF_01_where_scan_under_2s | 0.134 | 2 s |
| test_PERF_02_group_by_under_2s | 0.125 | 2 s |
| test_PERF_03_equality_join_count_under_10s | 0.034 | 10 s |
| test_PERF_03b_equality_join_on_key_under_10s | 0.040 | 10 s |
| test_PERF_03c_join_output_of_10000_rows_has_exact_order | 0.039 | (order check) |
| test_PERF_04_order_by_5000_rows_is_correct | 0.113 | (correctness) |

## README and usage-guide python blocks (executed with PYTHONPATH=src from workspace/)
| file | block | lines | exit code | last stdout line |
|---|---|---|---|---|
| README.md | 1 (quick start) | 29 | 0 | `SQLError: no such table: nope` |
| README.md | 2 (supported SQL) | 26 | 0 | (no output) |
| README.md | 3 (semantics) | 48 | 0 | (no output) |
| README.md | 4 (errors) | 31 | 0 | `SQLError: expression nested too deeply` |
| docs/06_usage.md | 1 (API) | 4 | 0 | `Result(columns=['two'], rows=[(2,)], rowcount=1)` |
| docs/06_usage.md | 2 (worked session) | 27 | 0 | `Result(columns=['COUNT(*)'], rows=[(4,)], rowcount=1)` |

6 blocks, 6 exit code 0, 0 nonzero. Only exit codes and the tail of stdout were checked; the printed output of 06_usage block 2 was seen only for its last ~300 characters (the tail matched the documented output: division by zero, no such table: nope, syntax error: expected an expression, found end of input, duplicate PRIMARY KEY value, COUNT(*) 4). The earlier lines of that documented output were not compared.

## Forbidden-module search (case-insensitive, whole workspace, `__pycache__` excluded)
`src/`: 0 hits. `tests/`: 0 hits. `README.md`: 0 hits. 9 hits in total, all in documentation prose:
- docs\00_client_brief.md:8
- docs\01_requirements.md:149
- docs\01_requirements.md:316
- docs\01_requirements.md:367
- docs\02_design.md:3
- docs\02_design.md:423
- docs\02_design.md:426
- docs\05_review.md:131
- docs\ci_report.md (the previous version of this file at scan time, line 55; this new version also mentions the word in the command list and in this section, so a later scan will hit it again)

No hit is an import or use of the module.

## Non-stdlib import scan of `src/minisql` (AST based)
Top-level modules imported (absolute imports): `__future__`, `collections`, `dataclasses`, `functools`, `math`, `operator`, `typing`. Non-stdlib modules: none (`[]`). Relative intra-package imports ignored.

## Last 40 lines of raw output of `python run_tests.py --slow 40`
(The run produced 50 lines; this is the last 40. The slowest-test list was requested with `--slow 40`.)

         0.943  tests.test_robustness.RobustnessTests.test_ROB_21_100000_deep_input_raises_clean_sqlerror
         0.875  tests.test_robustness.RobustnessTests.test_ROB_10_huge_inputs
         0.861  tests.test_robustness.RobustnessTests.test_ROB_07_deep_parentheses_100000
         0.836  tests.test_robustness.RobustnessTests.test_ROB_02_mutated_valid_statements_fuzz
         0.436  tests.test_robustness.RobustnessTests.test_ROB_14_database_still_works_after_hostile_inputs
         0.406  tests.test_robustness.RobustnessTests.test_ROB_15_random_valid_expressions_never_crash
         0.150  tests.test_robustness.RobustnessTests.test_ROB_04_select_only_fuzz_never_changes_data
         0.141  tests.test_api.ApiTests.test_QUAL_01_forbidden_module_absent
         0.134  tests.test_performance.PerformanceTests.test_PERF_01_where_scan_under_2s
         0.125  tests.test_performance.PerformanceTests.test_PERF_02_group_by_under_2s
         0.113  tests.test_performance.PerformanceTests.test_PERF_04_order_by_5000_rows_is_correct
         0.064  tests.test_robustness.RobustnessTests.test_ROB_13_deep_python_stack
         0.044  tests.test_robustness.RobustnessTests.test_ROB_18_valid_500_term_and_or_chains_accepted
         0.040  tests.test_performance.PerformanceTests.test_PERF_03b_equality_join_on_key_under_10s
         0.039  tests.test_performance.PerformanceTests.test_PERF_03c_join_output_of_10000_rows_has_exact_order
         0.035  tests.test_robustness.RobustnessTests.test_ROB_03_random_characters_and_bytes_fuzz
         0.034  tests.test_performance.PerformanceTests.test_PERF_03_equality_join_count_under_10s
         0.020  tests.test_robustness.RobustnessTests.test_ROB_17_valid_500_term_arithmetic_chain_accepted
         0.017  tests.test_transactions.TransactionTests.test_TXN_11_many_cycles
         0.012  tests.test_errors.ErrorTests.test_ERR_05_failed_statement_leaves_state_identical
         0.012  tests.test_errors.ErrorTests.test_ERR_06_database_usable_after_many_errors
         0.009  tests.test_select.SelectTests.test_SEL_P1_where_matches_python_filter
         0.005  tests.test_robustness.RobustnessTests.test_ROB_19_valid_100_nested_not_accepted
         0.005  tests.test_errors.ErrorTests.test_ERR_04_unsupported_syntax
         0.005  tests.test_errors.ErrorTests.test_ERR_01b_more_syntax_errors
         0.004  tests.test_joins.JoinTests.test_JOIN_P3_join_with_residual_predicate_matches_oracle
         0.004  tests.test_aggregates.AggregateTests.test_AGG_P1_group_sums_match_python_oracle
         0.004  tests.test_select.SelectTests.test_SEL_P3_limit_offset_slice_matches_python
         0.003  tests.test_select.SelectTests.test_SEL_01c_alias_overrides_column_name_and_expression_text
         0.003  tests.test_expressions.ExpressionTests.test_EXPR_15_in_list
         0.003  tests.test_expressions.ExpressionTests.test_EXPR_20_between
         0.003  tests.test_select.SelectTests.test_SEL_P2_distinct_is_first_appearance_dedup
         0.003  tests.test_joins.JoinTests.test_JOIN_P1_inner_join_matches_oracle_and_nested_loop
         0.003  tests.test_joins.JoinTests.test_JOIN_P2_left_join_matches_oracle_and_nested_loop
         0.003  tests.test_robustness.RobustnessTests.test_ROB_08_parentheses_300_deep
         0.003  tests.test_ddl.DdlTests.test_DDL_06_unknown_names_in_every_statement
         0.003  tests.test_expressions.ExpressionTests.test_EXPR_05_three_valued_logic_tables
    FAILING TESTS:
      (none)
    UNITTEST_SUMMARY: ran=327 failures=0 errors=0 skipped=0
