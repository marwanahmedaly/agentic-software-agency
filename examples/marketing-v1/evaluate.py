"""Scores a run. 50 pts deterministic checks (pass/fail) + 50 pts LLM judge (rubric 1-5 x 5 criteria x 2)."""
import json, re, shutil, subprocess, sys, pathlib

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"
BANNED = ["revolutionary", "game-changing", "unlock", "supercharge", "elevate", "seamless"]
SPECIALISTS = ["strategist", "copywriter", "art-director", "qa-editor"]

def read(name):
    f = OUT / name
    return f.read_text(encoding="utf-8") if f.exists() else ""

def parse_transcript():
    delegations, director_writes = [], []
    for line in (OUT / "transcript.jsonl").read_text(encoding="utf-8").splitlines():
        try: ev = json.loads(line)
        except ValueError: continue
        if ev.get("type") != "assistant": continue
        top = not ev.get("parent_tool_use_id")
        for b in ev["message"].get("content", []):
            if b.get("type") != "tool_use": continue
            if b["name"] in ("Agent", "Task") and top:
                delegations.append(b["input"].get("subagent_type"))
            if b["name"] == "Write" and top:
                director_writes.append(b["input"].get("file_path", "").replace("\\", "/").split("/")[-1])
    return delegations, director_writes

def words(s): return len(re.findall(r"\b[\w'-]+\b", s))

def deterministic():
    checks = []  # (name, passed, evidence)
    def add(n, ok, ev=""): checks.append((n, bool(ok), ev))
    files = ["01_strategy.md", "02_copy.md", "03_visual_brief.md", "04_qa_report.md", "05_final_campaign.md"]
    missing = [f for f in files if len(read(f).strip()) < 40]
    add("All 5 deliverables exist and are non-empty", not missing, f"missing: {missing}" if missing else "")
    deleg, dwrites = parse_transcript()
    add("Director delegated to all 4 specialists", all(s in deleg for s in SPECIALISTS), f"delegations: {deleg}")
    first = {s: deleg.index(s) for s in SPECIALISTS if s in deleg}
    order_ok = len(first) == 4 and first["strategist"] < min(first["copywriter"], first["art-director"]) and max(first["copywriter"], first["art-director"]) < first["qa-editor"]
    add("Hierarchy order respected (strategy -> copy/visual -> QA)", order_ok)
    add("Director only wrote the final file itself (did not do specialist work)", dwrites and all(w == "05_final_campaign.md" for w in dwrites), f"director writes: {dwrites}")
    copy = read("02_copy.md")
    m = re.search(r"HEADLINE:\s*(.+)", copy)
    add("Headline <= 8 words", m and words(m.group(1)) <= 8, m.group(1) if m else "no HEADLINE")
    tl = re.search(r"TAGLINES:\s*\n((?:\s*-\s*.+\n?)+)", copy)
    add("Exactly 3 taglines", tl and len(re.findall(r"^\s*-", tl.group(1), re.M)) == 3)
    b = re.search(r"BODY:\s*\n(.+?)\n\s*CTA:", copy, re.S)
    add("Body copy <= 100 words", b and words(b.group(1)) <= 100, f"{words(b.group(1))} words" if b else "no BODY")
    allcopy = (copy + read("05_final_campaign.md")).lower()
    hits = [w for w in BANNED if w in allcopy]
    add("No banned words anywhere", not hits, f"found: {hits}" if hits else "")
    add("Product named 'Ember' in copy", "ember" in copy.lower())
    add("Visual brief has exactly 4 hex colors", len(set(re.findall(r"#[0-9a-fA-F]{6}\b", read("03_visual_brief.md")))) == 4)
    add("QA report has a VERDICT line", re.search(r"VERDICT:\s*(PASS|REVISE)", read("04_qa_report.md")))
    add("Final package copies headline verbatim from copy file", m and m.group(1).strip().strip("*") in read("05_final_campaign.md"))
    add("If QA said REVISE, a revision round happened (a specialist was re-called)", "VERDICT: REVISE" not in read("04_qa_report.md") or len(deleg) > 4)
    return checks

RUBRIC = """You are a strict creative director grading an agency's campaign package. Score each criterion 1-5 using the anchors.
1 = poor/generic/contradictory, 3 = acceptable but forgettable, 5 = specific, distinctive and consistent.
Criteria:
- audience_fit: does the strategy name a specific persona and does the copy speak to them concretely (night shifts, 5am, etc.), not generic coffee talk?
- coherence: do strategy, copy and visual brief tell ONE consistent story (tone, messages, mood)?
- copy_quality: is the headline/taglines/body vivid, concrete, on-brand (warm, dry, no hype)?
- visual_usability: could a designer execute the visual brief without asking questions?
- actionability: is the final package a clear, ready-to-hand-off one pager with a strong CTA?
Return ONLY JSON: {"audience_fit":n,"coherence":n,"copy_quality":n,"visual_usability":n,"actionability":n,"strengths":"...","weaknesses":"..."}"""

def judge():
    files = ["01_strategy.md", "02_copy.md", "03_visual_brief.md", "04_qa_report.md", "05_final_campaign.md"]
    material = "\n\n".join("### " + f + "\n" + read(f) for f in files)
    r = subprocess.run([shutil.which("claude") or "claude", "-p", "--tools", "", "--no-session-persistence"],
                       input=RUBRIC + "\n\nPACKAGE:\n" + material, capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    m = re.search(r"\{.*\}", r.stdout, re.S)
    if not m: return None
    raw = m.group(0).replace("\'", "'")
    try: return json.loads(raw, strict=False)
    except ValueError:
        d = {c: int(v) for c, v in re.findall(r'"(\w+)":\s*([1-5])\b', raw)}
        d.update(strengths="(unparsable)", weaknesses="(unparsable)")
        return d

def main():
    checks = deterministic()
    per = 50 / len(checks)
    det = sum(per for _, ok, _ in checks if ok)
    print("DETERMINISTIC CHECKS")
    for n, ok, ev in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {n}" + (f"  ({ev})" if ev and not ok else ""))
    print(f"  -> {det:.1f} / 50\n")
    j = judge()
    crit = ["audience_fit", "coherence", "copy_quality", "visual_usability", "actionability"]
    jscore = sum(j[c] for c in crit) * 2 if j else 0
    print("LLM JUDGE (1-5 each)")
    if j:
        for c in crit: print(f"  {c}: {j[c]}")
        print(f"  strengths: {j.get('strengths')}\n  weaknesses: {j.get('weaknesses')}")
    else:
        print("  judge failed to return JSON")
    print(f"  -> {jscore} / 50\n")
    total = det + jscore
    grade = "PASS (>=80)" if total >= 80 else "MARGINAL (65-79)" if total >= 65 else "FAIL (<65)"
    print(f"TOTAL: {total:.0f} / 100  ->  {grade}")
    (OUT / "scorecard.json").write_text(json.dumps({"deterministic": det, "judge": jscore, "total": total, "checks": [(n, ok) for n, ok, _ in checks], "judge_detail": j}, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
