"""Run the minisql test suite (stdlib only).

Usage: python run_tests.py [--slow N]

Prints unittest output, the N slowest tests, the failing test ids and, as the
very last line, exactly:
    UNITTEST_SUMMARY: ran=<n> failures=<n> errors=<n> skipped=<n>
Exit code is non-zero if any test failed/errored or the suite could not load.
"""
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
TESTS = os.path.join(HERE, "tests")


class TimedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.timings = []
        self._t0 = 0.0

    def startTest(self, test):
        self._t0 = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        self.timings.append((time.perf_counter() - self._t0, test.id()))
        super().stopTest(test)


def main(argv):
    slow_n = 15
    if "--slow" in argv:
        slow_n = int(argv[argv.index("--slow") + 1])
    sys.path.insert(0, SRC)
    sys.path.insert(0, HERE)
    os.chdir(HERE)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS, top_level_dir=HERE)
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=1, resultclass=TimedResult)
    result = runner.run(suite)

    print()
    print("SLOWEST TESTS (seconds):")
    for secs, tid in sorted(result.timings, reverse=True)[:slow_n]:
        print(f"  {secs:8.3f}  {tid}")

    failing = [t.id() for t, _ in result.failures] + [t.id() for t, _ in result.errors]
    print("FAILING TESTS:")
    if failing:
        for tid in failing:
            print(f"  {tid}")
    else:
        print("  (none)")

    bad = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print(
        f"UNITTEST_SUMMARY: ran={result.testsRun} failures={len(result.failures)} "
        f"errors={len(result.errors)} skipped={len(result.skipped)}"
    )
    sys.stdout.flush()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
