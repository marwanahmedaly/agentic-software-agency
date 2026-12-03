"""Run the agency demo: python run.py ["custom task"]  -> runs director, saves transcript, then scores."""
import json, shutil, subprocess, sys, pathlib, time

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"
CLAUDE = shutil.which("claude") or "claude"

TASK = """CLIENT BRIEF
Product: Ember - a (fictional) coffee subscription for night-shift workers (nurses, drivers, bakers). $24/month, 3 bags.
Goal: launch campaign for social + landing page.
HARD CONSTRAINTS:
- Headline: max 8 words.
- Exactly 3 taglines.
- Body copy: max 100 words.
- Never use these words: revolutionary, game-changing, unlock, supercharge, elevate, seamless.
- Product is always called "Ember".
- Visual brief: exactly 4 palette colors with hex codes.
Deliver the finished campaign package in out/05_final_campaign.md."""

def main():
    task = sys.argv[1] if len(sys.argv) > 1 else TASK
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    cmd = [CLAUDE, "-p", "--agent", "director",
           "--output-format", "stream-json", "--verbose",
           "--permission-mode", "acceptEdits",
           "--allowedTools", "Agent,Task,Read,Write,Glob",
           "--max-budget-usd", "3", "--no-session-persistence"]
    t0 = time.time()
    print("=== Running agency (director -> strategist -> copywriter + art-director -> qa-editor) ===")
    with open(OUT / "transcript.jsonl", "w", encoding="utf-8") as log:
        p = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        p.stdin.write(task); p.stdin.close()
        for line in p.stdout:
            log.write(line)
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") != "assistant":
                continue
            who = "specialist" if ev.get("parent_tool_use_id") else "director"
            for b in ev["message"].get("content", []):
                if b.get("type") == "tool_use":
                    inp = b.get("input", {})
                    if b["name"] in ("Agent", "Task"):
                        print(f"[{who}] delegates -> {inp.get('subagent_type')}")
                    elif b["name"] == "Write":
                        print(f"[{who}] writes {inp.get('file_path', '').replace(chr(92), '/').split('/')[-1]}")
        p.wait()
    print(f"=== Finished in {time.time()-t0:.0f}s (exit {p.returncode}) ===\n")
    subprocess.run([sys.executable, str(ROOT / "evaluate.py")])

if __name__ == "__main__":
    main()
