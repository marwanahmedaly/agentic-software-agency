"""Run one hidden test module and print machine-readable results.  usage: run_hidden.py <module>
Each test runs in a worker thread with a big stack and a per-test timeout, so one hang/crash cannot hide the others."""
import importlib, json, sys, threading, time, traceback, unittest, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
mod = importlib.import_module(sys.argv[1])
TIMEOUT = float(os.environ.get("HIDDEN_TEST_TIMEOUT", "60"))

def iter_tests(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite): yield from iter_tests(t)
        else: yield t

suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
tests = list(iter_tests(suite))
print(json.dumps({"plan": [t.id().split(".", 1)[-1] for t in tests]}), flush=True)
if os.environ.get("PLAN_ONLY"): os._exit(0)
seen_classes = set()
for t in tests:
    tid = t.id().split(".", 1)[-1]
    cls = type(t)
    if cls not in seen_classes:
        seen_classes.add(cls)
        try: cls.setUpClass()
        except Exception: pass
    res = unittest.TestResult(); box = {}
    def work():
        t0 = time.time()
        try: t.run(res)
        except BaseException as ex: box["crash"] = repr(ex)
        box["dt"] = time.time() - t0
    th = threading.Thread(target=work, daemon=True); th.start(); th.join(TIMEOUT)
    if th.is_alive():
        out = {"id": tid, "ok": False, "why": "TIMEOUT after %ss" % TIMEOUT}
    elif "crash" in box:
        out = {"id": tid, "ok": False, "why": "CRASH " + box["crash"][:300]}
    elif res.wasSuccessful():
        out = {"id": tid, "ok": True, "secs": round(box["dt"], 2)}
    else:
        probs = (res.failures + res.errors)
        msg = probs[0][1].strip().splitlines()[-1][:400] if probs else "failed"
        out = {"id": tid, "ok": False, "why": msg, "secs": round(box["dt"], 2)}
    print(json.dumps(out), flush=True)
os._exit(0)
