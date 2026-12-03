"""Live dashboard server.  python server.py  ->  http://localhost:8765
Streams the agency's activity (from `claude -p --output-format stream-json`) to the browser via SSE."""
import json, pathlib, shutil, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import evaluate
from run import TASK

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"
CLAUDE = shutil.which("claude") or "claude"
PORT = 8765

events, last_reset = [], 0
cond = threading.Condition()
state = {"running": False}


def emit(**ev):
    global last_reset
    with cond:
        ev["t"] = time.time()
        if ev["kind"] == "reset":
            last_reset = len(events)
        events.append(ev)
        cond.notify_all()


class Parser:
    """Turns raw stream-json lines into small dashboard events."""

    def __init__(self):
        self.agent_of_call = {}  # Agent tool_use id -> subagent name
        self.last_result = None

    def feed(self, line):
        try:
            ev = json.loads(line)
        except ValueError:
            return []
        out, parent = [], ev.get("parent_tool_use_id")
        who = self.agent_of_call.get(parent, "director") if parent else "director"
        content = ev.get("message", {}).get("content", []) if isinstance(ev.get("message"), dict) else []
        if ev.get("type") == "assistant":
            for b in content:
                if b.get("type") == "text" and b["text"].strip():
                    out.append(dict(kind="say", agent=who, text=b["text"].strip()))
                elif b.get("type") == "tool_use":
                    inp = b.get("input", {})
                    if b["name"] in ("Agent", "Task"):
                        sub = inp.get("subagent_type") or "general-purpose"
                        self.agent_of_call[b["id"]] = sub
                        out.append(dict(kind="delegate", agent=sub, prompt=inp.get("prompt", ""), id=b["id"]))
                    elif b["name"] == "Write":
                        out.append(dict(kind="write", agent=who, file=inp.get("file_path", "").replace("\\", "/").split("/")[-1], content=inp.get("content", "")))
                    elif b["name"] in ("Read", "Glob"):
                        f = inp.get("file_path") or inp.get("pattern", "")
                        out.append(dict(kind="read", agent=who, file=f.replace("\\", "/").split("/")[-1]))
        elif ev.get("type") == "system" and ev.get("subtype") == "task_notification":
            # subagents run as background tasks: completion arrives as a notification, not as the Agent tool_result
            if ev.get("tool_use_id") in self.agent_of_call and ev.get("status") in ("completed", "failed", "stopped"):
                out.append(dict(kind="agent_done", agent=self.agent_of_call[ev["tool_use_id"]], status=ev.get("status"),
                                summary=ev.get("summary", "")))
        elif ev.get("type") == "result":
            self.last_result = dict(kind="result", cost=ev.get("total_cost_usd"), secs=round((ev.get("duration_ms") or 0) / 1000))
        return out


def score():
    emit(kind="scoring")
    checks = evaluate.deterministic()
    det = sum(50 / len(checks) for _, ok, _ in checks if ok)
    emit(kind="det", checks=[dict(name=n, ok=bool(ok), ev=e if not ok else "") for n, ok, e in checks], score=round(det, 1))
    j = evaluate.judge()
    crit = ["audience_fit", "coherence", "copy_quality", "visual_usability", "actionability"]
    js = sum(j[c] for c in crit) * 2 if j and all(c in j for c in crit) else 0
    total = det + js
    emit(kind="score", det=round(det, 1), judge=js, total=round(total), judge_detail=j,
         grade="PASS" if total >= 80 else "MARGINAL" if total >= 65 else "FAIL")


def live_run(task):
    try:
        if OUT.exists():
            shutil.rmtree(OUT)
        OUT.mkdir()
        emit(kind="reset")
        emit(kind="start", task=task)
        cmd = [CLAUDE, "-p", "--agent", "director", "--output-format", "stream-json", "--verbose",
               "--permission-mode", "acceptEdits", "--allowedTools", "Agent,Task,Read,Write,Glob",
               "--max-budget-usd", "3", "--no-session-persistence"]
        p = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        p.stdin.write(task)
        p.stdin.close()
        parser = Parser()
        with open(OUT / "transcript.jsonl", "w", encoding="utf-8") as log:
            for line in p.stdout:
                log.write(line)
                log.flush()
                for e in parser.feed(line):
                    emit(**e)
        p.wait()
        if parser.last_result:
            emit(**parser.last_result)
        emit(kind="finished", code=p.returncode)
        score()
    except Exception as ex:  # keep the server alive
        emit(kind="error", text=str(ex))
    finally:
        state["running"] = False


def replay():
    try:
        emit(kind="reset")
        emit(kind="start", task="(replay of the last saved run)")
        parser = Parser()
        for line in (OUT / "transcript.jsonl").read_text(encoding="utf-8").splitlines():
            for e in parser.feed(line):
                emit(**e)
                time.sleep(2.2 if e["kind"] in ("delegate", "write") else 0.9)
        if parser.last_result:
            emit(**parser.last_result)
        emit(kind="finished", code=0)
        sc = OUT / "scorecard.json"
        if sc.exists():
            d = json.loads(sc.read_text(encoding="utf-8"))
            emit(kind="scoring"); time.sleep(1.5)
            emit(kind="det", checks=[dict(name=n, ok=ok, ev="") for n, ok in d["checks"]], score=d["deterministic"])
            time.sleep(1.5)
            emit(kind="score", det=d["deterministic"], judge=d["judge"], total=round(d["total"]), judge_detail=d["judge_detail"],
                 grade="PASS" if d["total"] >= 80 else "MARGINAL" if d["total"] >= 65 else "FAIL")
    except Exception as ex:
        emit(kind="error", text=str(ex))
    finally:
        state["running"] = False


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self._send(200, (ROOT / "dashboard.html").read_bytes(), "text/html; charset=utf-8")
        elif path == "/default_task":
            self._send(200, json.dumps({"task": TASK, "running": state["running"], "has_replay": (OUT / "transcript.jsonl").exists()}))
        elif path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            i = last_reset
            try:
                while True:
                    with cond:
                        if i >= len(events):
                            cond.wait(10)
                        batch, i = events[i:], len(events)
                    if not batch:
                        self.wfile.write(b": ping\n\n")
                    for e in batch:
                        self.wfile.write(("data: " + json.dumps(e) + "\n\n").encode("utf-8"))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
        else:
            self._send(404, "{}")

    def do_POST(self):
        path = urlparse(self.path).path
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        if state["running"]:
            return self._send(409, json.dumps({"error": "already running"}))
        if path == "/start":
            state["running"] = True
            threading.Thread(target=live_run, args=(body.get("task") or TASK,), daemon=True).start()
        elif path == "/replay":
            state["running"] = True
            threading.Thread(target=replay, daemon=True).start()
        else:
            return self._send(404, "{}")
        self._send(200, "{}")


if __name__ == "__main__":
    print(f"Agency dashboard: http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
