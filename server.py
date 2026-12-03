"""Quillworks Engineering - live dashboard server.   python server.py  ->  http://localhost:8765
Runs the director agent through `claude -p --output-format stream-json`, streams what every agent does to the browser (SSE),
then runs the hidden evaluator (../agency_eval) and streams the scorecard."""
import json, os, pathlib, shutil, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parent
WORKSPACE = ROOT / "workspace"
EVAL = pathlib.Path(os.environ.get("AGENCY_EVAL") or ROOT.parent / "agency_eval")   # hidden tests live OUTSIDE the repo folder at run time
RUNS = EVAL / "runs"
BRIEF = ROOT / "brief_minisql.md"
CLAUDE = shutil.which("claude") or "claude"
PORT = 8765
MAX_RUN_SECS = 75 * 60

ROSTER = [  # name, label, role, emoji, colour, x%, y%
    dict(id="director", label="Director", role="Engineering manager", emoji="🎩", color="#f5b042", x=50, y=11),
    dict(id="product-manager", label="Product Manager", role="Requirements", emoji="📋", color="#4cc9f0", x=27, y=34),
    dict(id="architect", label="Architect", role="Design & interfaces", emoji="📐", color="#7aa2ff", x=73, y=34),
    dict(id="parser-engineer", label="Parser Eng.", role="Lexer & parser", emoji="🧩", color="#b388ff", x=17, y=57),
    dict(id="engine-engineer", label="Engine Eng.", role="Executor & storage", emoji="⚙️", color="#ff7eb6", x=50, y=57),
    dict(id="qa-engineer", label="QA Engineer", role="Black-box tests", emoji="🧪", color="#5ee2a0", x=83, y=57),
    dict(id="code-reviewer", label="Code Reviewer", role="Adversarial review", emoji="🔎", color="#ff9f6e", x=17, y=80),
    dict(id="tech-writer", label="Tech Writer", role="README & docs", emoji="✍️", color="#d6c36b", x=50, y=80),
    dict(id="devops-engineer", label="DevOps", role="Build & CI report", emoji="🚦", color="#6ee7e7", x=83, y=80),
]

TASK = ("A client brief is at workspace/docs/00_client_brief.md. Deliver the project end to end by running your full pipeline "
        "exactly as defined in your instructions (product-manager, architect, parser-engineer with qa-engineer, engine-engineer, "
        "devops-engineer, code-reviewer, fix loop, tech-writer, devops-engineer, final report). Work only inside the workspace/ folder. "
        "Finish by writing workspace/docs/00_final_report.md with the CLAIMS block copied from real results.")

events, last_reset = [], 0
cond = threading.Condition()
state = {"running": False, "proc": None}


def emit(**ev):
    global last_reset
    with cond:
        ev["t"] = time.time()
        if ev["kind"] == "reset":
            last_reset = len(events)
        events.append(ev)
        cond.notify_all()


def _text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict))
    return ""


class Parser:
    """Raw stream-json line -> small dashboard events."""

    def __init__(self):
        self.agent_of_call = {}   # Agent tool_use id -> subagent name
        self.bash = {}            # bash tool_use id -> agent
        self.last_result = None

    def who(self, ev):
        parent = ev.get("parent_tool_use_id")
        return self.agent_of_call.get(parent, "director") if parent else "director"

    def feed(self, line):
        try:
            ev = json.loads(line)
        except ValueError:
            return []
        out, t = [], ev.get("type")
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        content = msg.get("content", []) if isinstance(msg.get("content"), list) else []
        if t == "assistant":
            who = self.who(ev)
            for b in content:
                if b.get("type") == "text" and b["text"].strip():
                    out.append(dict(kind="say", agent=who, text=b["text"].strip()))
                elif b.get("type") == "tool_use":
                    inp, name = b.get("input", {}) or {}, b["name"]
                    base = (inp.get("file_path") or inp.get("path") or "").replace("\\", "/")
                    short = base.split("workspace/", 1)[-1] if "workspace/" in base else base.split("/")[-1]
                    if name in ("Agent", "Task"):
                        sub = inp.get("subagent_type") or "general-purpose"
                        self.agent_of_call[b["id"]] = sub
                        out.append(dict(kind="delegate", agent=sub, prompt=inp.get("prompt", ""), id=b["id"]))
                    elif name == "Write":
                        out.append(dict(kind="write", agent=who, file=short, content=(inp.get("content", "") or "")[:80000]))
                    elif name == "Edit":
                        out.append(dict(kind="edit", agent=who, file=short))
                    elif name in ("Read", "Glob", "Grep"):
                        out.append(dict(kind="read", agent=who, file=short or inp.get("pattern", "")))
                    elif name == "Bash":
                        self.bash[b["id"]] = who
                        out.append(dict(kind="bash", agent=who, cmd=(inp.get("command", "") or "")[:300], id=b["id"]))
        elif t == "user":
            for b in content:
                if b.get("type") == "tool_result" and b.get("tool_use_id") in self.bash:
                    txt = _text_of(b.get("content")).strip()
                    out.append(dict(kind="bash_result", agent=self.bash[b["tool_use_id"]], out=txt[-700:], id=b["tool_use_id"]))
        elif t == "system" and ev.get("subtype") == "task_started" and ev.get("tool_use_id"):
            self.agent_of_call.setdefault(ev["tool_use_id"], ev.get("subagent_type") or "general-purpose")
        elif t == "system" and ev.get("subtype") == "task_notification":
            if ev.get("tool_use_id") in self.agent_of_call and ev.get("status") in ("completed", "failed", "stopped"):
                out.append(dict(kind="agent_done", agent=self.agent_of_call[ev["tool_use_id"]], status=ev.get("status"),
                                summary=ev.get("summary", "")))
        elif t == "result":
            self.last_result = dict(kind="result", cost=ev.get("total_cost_usd"), secs=round((ev.get("duration_ms") or 0) / 1000))
        return out


def snapshot():
    files = {}
    if WORKSPACE.is_dir():
        for f in sorted(WORKSPACE.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc" and f.stat().st_size < 400_000:
                try:
                    files[f.relative_to(WORKSPACE).as_posix()] = f.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    pass
    return files


def reset_workspace():
    if WORKSPACE.exists():
        shutil.rmtree(WORKSPACE, ignore_errors=True)
    (WORKSPACE / "docs").mkdir(parents=True)
    shutil.copy(BRIEF, WORKSPACE / "docs" / "00_client_brief.md")


def score(run_dir):
    emit(kind="scoring")
    cmd = [sys.executable, str(EVAL / "evaluate.py"), "--workspace", str(WORKSPACE),
           "--transcript", str(run_dir / "transcript.jsonl"), "--out", str(run_dir / "score.json")]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    for line in p.stderr:
        if line.startswith("PROGRESS:"):
            emit(kind="score_progress", text=line[9:].strip())
    p.wait()
    sc = run_dir / "score.json"
    if sc.exists():
        emit(kind="score", data=json.loads(sc.read_text(encoding="utf-8")))
    else:
        emit(kind="error", text="evaluator produced no score (exit %s)" % p.returncode)


def live_run():
    run_dir = RUNS / "latest"
    try:
        if run_dir.exists():
            shutil.move(str(run_dir), str(RUNS / time.strftime("run_%Y%m%d_%H%M%S")))
        run_dir.mkdir(parents=True)
        reset_workspace()
        emit(kind="reset")
        emit(kind="start", task=TASK)
        allowed = ["Agent", "Task", "Read", "Write", "Edit", "Glob", "Grep", "Bash(python:*)", "Bash(python3:*)", "Bash(cd:*)",
                   "Bash(PYTHONPATH=src python:*)", "Bash(PYTHONPATH=* python:*)", "Bash(ls:*)", "Bash(cat:*)", "Bash(grep:*)",
                   "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)", "Bash(mkdir:*)", "Bash(sed:*)"]
        denied = ["Bash(rm:*)", "Bash(curl:*)", "Bash(wget:*)", "Bash(pip:*)", "Bash(pip3:*)", "Bash(git:*)", "WebFetch", "WebSearch",
                  "Read(**/agency_eval/**)", "Bash(*agency_eval*)"]
        cmd = [CLAUDE, "-p", "--agent", "director", "--output-format", "stream-json", "--verbose",
               "--permission-mode", "acceptEdits", "--allowedTools", ",".join(allowed), "--disallowedTools", ",".join(denied),
               "--max-budget-usd", "25", "--no-session-persistence"]
        p = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        state["proc"] = p
        p.stdin.write(TASK)
        p.stdin.close()
        threading.Timer(MAX_RUN_SECS, lambda: p.poll() is None and p.kill()).start()
        parser = Parser()
        with open(run_dir / "transcript.jsonl", "w", encoding="utf-8") as log:
            for line in p.stdout:
                log.write(line)
                log.flush()
                for e in parser.feed(line):
                    emit(**e)
        p.wait()
        if parser.last_result:
            emit(**parser.last_result)
        emit(kind="finished", code=p.returncode)
        snap = snapshot()
        (run_dir / "snapshot.json").write_text(json.dumps(snap), encoding="utf-8")
        emit(kind="snapshot", files=snap)
        score(run_dir)
    except Exception as ex:
        emit(kind="error", text=repr(ex))
    finally:
        state["running"] = False
        state["proc"] = None


def replay():
    run_dir = RUNS / "latest"
    try:
        emit(kind="reset")
        emit(kind="start", task="(replay of the last saved run)")
        parser = Parser()
        pace = {"delegate": 1.6, "write": 1.2, "agent_done": 1.2, "bash_result": 0.7, "bash": 0.5, "edit": 0.5, "say": 0.7, "read": 0.15}
        for line in (run_dir / "transcript.jsonl").read_text(encoding="utf-8").splitlines():
            for e in parser.feed(line):
                emit(**e)
                time.sleep(pace.get(e["kind"], 0.3))
        if parser.last_result:
            emit(**parser.last_result)
        emit(kind="finished", code=0)
        if (run_dir / "snapshot.json").exists():
            emit(kind="snapshot", files=json.loads((run_dir / "snapshot.json").read_text(encoding="utf-8")))
        if (run_dir / "score.json").exists():
            emit(kind="scoring"); time.sleep(1.5)
            emit(kind="score", data=json.loads((run_dir / "score.json").read_text(encoding="utf-8")))
    except Exception as ex:
        emit(kind="error", text=repr(ex))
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
        elif path == "/init":
            self._send(200, json.dumps({"roster": ROSTER, "brief": BRIEF.read_text(encoding="utf-8"), "running": state["running"],
                                        "has_replay": (RUNS / "latest" / "transcript.jsonl").exists()}))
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
        self.rfile.read(n)
        if path == "/stop":
            p = state.get("proc")
            if p and p.poll() is None:
                p.kill()
            return self._send(200, "{}")
        if state["running"]:
            return self._send(409, json.dumps({"error": "already running"}))
        if path == "/start":
            state["running"] = True
            threading.Thread(target=live_run, daemon=True).start()
        elif path == "/replay":
            state["running"] = True
            threading.Thread(target=replay, daemon=True).start()
        else:
            return self._send(404, "{}")
        self._send(200, "{}")


if __name__ == "__main__":
    RUNS.mkdir(parents=True, exist_ok=True)
    print("Quillworks dashboard: http://localhost:%d" % PORT)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
