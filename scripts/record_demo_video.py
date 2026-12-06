"""Film the running app for the demo video: one JPEG per shot plus a manifest with the
narration for that shot. The video itself is assembled by scripts/build_demo_video.py.

Each shot is a real screenshot of the app in AI mode (OPENAI_API_KEY set), taken after a
real interaction. Viewport 1280x720 at device scale 1.5, so every frame is 1920x1080.

Usage:  OPENAI_API_KEY=... python scripts/record_demo_video.py [out_dir]
"""
from pathlib import Path
import json
import os
import subprocess
import sys
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "demo-video")
SHOTS = OUT / "shots"
SHOTS.mkdir(parents=True, exist_ok=True)

HIDE_CHROME = """
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"],
[data-testid="stAppDeployButton"], #MainMenu { display: none !important; }
header[data-testid="stHeader"] { background: transparent !important; height: 0 !important; }
"""
SCROLL_TO = """(e, off) => {
  let p = e.parentElement;
  while (p && !(p.scrollHeight > p.clientHeight &&
                /(auto|scroll)/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
  p = p || document.scrollingElement;
  const top = p.scrollTop + e.getBoundingClientRect().top - p.getBoundingClientRect().top - off;
  p.scrollTo({top: Math.max(0, top), behavior: 'smooth'});
}"""
# A visible cursor: Playwright moves the real mouse, this dot follows it (and shrinks on click).
CURSOR = """(() => {
  const add = () => {
    if (document.getElementById('__demo_cursor')) return;
    const c = document.createElement('div');
    c.id = '__demo_cursor';
    c.style.cssText = 'position:fixed;z-index:2147483647;width:24px;height:24px;border-radius:50%;' +
      'background:rgba(107,79,216,.30);border:2px solid rgba(107,79,216,.95);pointer-events:none;' +
      'left:-60px;top:-60px;transform:translate(-50%,-50%);' +
      'transition:left .35s ease,top .35s ease,transform .12s ease';
    document.body.appendChild(c);
    document.addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
    document.addEventListener('mousedown', () => { c.style.transform = 'translate(-50%,-50%) scale(.65)'; }, true);
    document.addEventListener('mouseup', () => { c.style.transform = 'translate(-50%,-50%) scale(1)'; }, true);
  };
  if (document.body) add(); else document.addEventListener('DOMContentLoaded', add);
})();"""

manifest: list[dict] = []
failures: list[str] = []

env = dict(os.environ)
env.pop("UNIVERSITY_API_URL", None)
log = open(OUT / "server.log", "w")
server = subprocess.Popen([
    sys.executable, "-m", "streamlit", "run", "streamlit_app.py", "--server.headless=true",
    "--server.address=127.0.0.1", "--browser.gatherUsageStats=false",
    "--client.toolbarMode=minimal",
], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)

try:
    for _ in range(90):
        try:
            with urlopen("http://127.0.0.1:8501/_stcore/health", timeout=1) as r:
                if r.status == 200:
                    break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("Streamlit did not become healthy")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5,
                                      record_video_dir=str(OUT / "raw"),
                                      record_video_size={"width": 1920, "height": 1080})
        context.add_init_script(CURSOR)
        page = context.new_page()
        t0 = time.monotonic()        # the screen recording starts with the page
        page.goto("http://127.0.0.1:8501", wait_until="networkidle")
        expect(page.get_by_text("Course Compass").first).to_be_visible(timeout=90000)
        page.add_style_tag(content=HIDE_CHROME)
        page.wait_for_timeout(2000)
        page.mouse.move(980, 300)
        timeline = {"ready": time.monotonic() - t0}

        def settle(ms=1200):
            page.wait_for_timeout(ms)

        def show(locator, offset=24):
            locator.first.evaluate(SCROLL_TO, offset)
            settle(1100)

        def top():
            page.locator("h1").first.evaluate("""e => {
              let p = e.parentElement;
              while (p && !(p.scrollHeight > p.clientHeight &&
                            /(auto|scroll)/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
              (p || document.scrollingElement).scrollTo({top: 0, behavior: 'smooth'});
            }""")
            settle(1200)

        def click(locator):
            """Move the visible cursor to the element, pause, then click."""
            target = locator.first
            target.scroll_into_view_if_needed()
            target.hover()
            settle(450)
            target.click()

        def shot(name, narration):
            try:
                path = SHOTS / f"{len(manifest) + 1:02d}_{name}.jpg"
                page.screenshot(path=str(path), type="jpeg", quality=92)
                manifest.append({"file": path.name, "narration": narration,
                                 "t": round(time.monotonic() - t0, 3)})
                print("shot", path.name, flush=True)
            except Exception as exc:
                failures.append(name)
                print("FAILED shot", name, exc, flush=True)

        def step(name, action):
            try:
                action()
                return True
            except Exception as exc:
                failures.append(name)
                print("FAILED", name, type(exc).__name__, str(exc)[:300], flush=True)
                page.screenshot(path=str(OUT / f"ERR_{name}.png"))
                return False

        def tab(name):
            click(page.get_by_role("tab", name=name))
            settle(900)

        def choose(label):
            click(page.get_by_role("combobox"))
            settle(500)
            click(page.get_by_role("option", name=label))
            settle(900)

        def type_question(question):
            box = page.get_by_label("Your question", exact=True)
            click(box)
            box.press("Control+A")
            box.press("Delete")
            box.press_sequentially(question, delay=28)
            box.press("Tab")
            settle(400)

        def ask(question):
            box = page.get_by_label("Your question", exact=True)
            if box.input_value() != question:
                type_question(question)
            click(page.get_by_role("button", name="Find the answer", exact=True))
            settle(800)
            expect(page.locator(".cc-pill").first).to_be_visible(timeout=150000)
            settle(3500)  # the page image renders after the answer

        # ---------------------------------------------------------------- 1. the problem
        top()
        shot("home", "How many credits is the master's thesis worth? At my university the "
                     "answer is 23, 25 or 30, depending on the programme, and one curriculum "
                     "exists only in German.")
        def tour_badges():
            for box in page.locator(".cc-badges span").all()[:4]:
                bb = box.bounding_box()
                if bb:
                    page.mouse.move(bb["x"] + bb["width"] * 0.5, bb["y"] + bb["height"] / 2, steps=12)
                    settle(900)
        step("badges", tour_badges)
        shot("home", "A chatbot that answers fluently from the wrong page is worse than no "
                     "answer, because students plan their semesters on it. Course Compass gives "
                     "answers you can check.")

        # ---------------------------------------------------------------- 2. ask
        thesis = "How many ECTS credits does the Master's thesis comprise?"

        def type_thesis():
            show(page.get_by_text("Your programme").first, 150)
            type_question(thesis)
            settle(300)
        if step("type_thesis", type_thesis):
            shot("question", "Pick your programme and ask. Here: how many credits is the "
                             "thesis in A.I. and Cybersecurity?")
        if step("answer_thesis", lambda: (ask(thesis), show(page.locator(".cc-pill"), 120))):
            shot("answer", "Every sentence of the answer cites a page, and the green label "
                           "says it was checked twice.")
        if step("evidence_thesis", lambda: show(page.get_by_text("Evidence", exact=True), 10)):
            shot("evidence", "The real page of the curriculum opens, with the supporting "
                             "sentence highlighted.")

        def open_checks():
            show(page.locator(".cc-pill"), 120)
            click(page.get_by_text("How this answer was checked"))
            settle(900)
            show(page.get_by_text("How this answer was checked"), 20)
        if step("checks", open_checks):
            shot("checks", "A second A.I. model, a different one, judged every sentence "
                           "against that page, and a deterministic check confirmed that every "
                           "number in the answer is on it.")

        # ---------------------------------------------------------------- 3. German curriculum
        def german():
            top()
            choose("Worlds of English (Master, German curriculum)")
            ask("How many words must the master's thesis have?")
            show(page.locator(".cc-pill"), 220)
        if step("german", german):
            shot("german_answer", "This curriculum exists only in German. Ask in English "
                                  "anyway, and the answer comes back in English,")
        if step("german_page", lambda: show(page.get_by_text("Evidence", exact=True), 10)):
            shot("german_page", "with the German sentence highlighted on the page: at least "
                                "thirty thousand words.")

        # ---------------------------------------------------------------- 4. refusal
        def refusal():
            top()
            choose("AI and Cybersecurity (Master)")
            ask("How much does student housing in Klagenfurt cost?")
            show(page.locator(".cc-pill"), 220)
        if step("refusal", refusal):
            shot("refusal", "And when the documents don't say it, Course Compass says so, "
                            "and writes nothing.")

        # ---------------------------------------------------------------- 5. tables
        def italian():
            top()
            choose("Informatics (Master)")
            ask("Quanti crediti ECTS vale la tesi magistrale in Informatica?")
            show(page.locator(".cc-pill"), 220)
        if step("italian", italian):
            shot("italian_answer", "Tables are tricky, because PDF text loses their layout. "
                                   "Here, in Italian, the first answer came only from a "
                                   "semester-plan table, so Course Compass searched wider,")
        if step("italian_page", lambda: show(page.get_by_text("Evidence", exact=True), 10)):
            shot("italian_page", "and found the rule in running text: 25 credits, on page "
                                 "fourteen. When an answer does cite a table, the second "
                                 "reader also looks at the image of the page.")

        # ---------------------------------------------------------------- 6. planner
        def planner():
            top()
            tab("Plan my studies")
            click(page.get_by_role("button", name="Load the fictional sample transcript"))
            settle(1800)
            expect(page.get_by_text("What the AI receives").first).to_be_visible(timeout=60000)
            top()
        if step("planner", planner):
            shot("planner", "New for SLAY HACKS: what do I still need? Paste your transcript. "
                            "This one is fictional.")
        if step("protect", lambda: show(page.get_by_text("1 · Your data stays here"), 10)):
            shot("protect", "Name, student number, birth date and address are removed in the "
                            "app, before any A.I. call. On the right is exactly what the A.I. "
                            "receives: course titles and credits, nothing else.")

        def progress():
            click(page.get_by_role("button", name="Check my progress"))
            settle(1000)
            expect(page.get_by_text("Credits counted").first).to_be_visible(timeout=150000)
            settle(2000)
            show(page.get_by_text("2 · Your progress"), 10)
        if step("progress", progress):
            shot("progress", "A send check re-tests that text before it leaves. Then every "
                             "requirement is counted in code, not by the model.")
        if step("missing", lambda: show(page.locator(".cc-subject").first, 30)):
            shot("missing", "One required course is still missing,")

        def rule_page():
            click(page.get_by_text("Where this is written: page 7"))
            settle(3000)
            show(page.get_by_text("Missing required courses").first, 10)
        if step("rule_page", rule_page):
            shot("rule_page", "and here is the line in the curriculum that sets the "
                              "requirement.")
        if step("editor", lambda: show(page.get_by_text("Change where a course counts"), 10)):
            shot("editor", "Every placement can be changed, and the totals update at once.")

        # ---------------------------------------------------------------- 7. use any AI safely
        def safe_ai():
            top()
            tab("Use any AI safely")
            click(page.get_by_role("button", name="Load a fictional sample letter"))
            settle(1800)
            expect(page.get_by_text("Safe version to paste into any AI").first).to_be_visible(timeout=60000)
            show(page.get_by_text("1 · Check what is removed"), 10)
        if step("safe_ai", safe_ai):
            shot("safe_ai", "And for everything else: before you paste a letter into ChatGPT, paste "
                            "it here. Your personal data is replaced by placeholders on this page, "
                            "with no A.I. call, and you copy a safe version.")

        def put_back():
            box = page.get_by_label("Paste the AI's answer", exact=True)
            show(box, 160)
            click(box)
            box.press_sequentially("Dear [NAME_1_LAST], please pay EUR 363.36 by 31 January 2027 "
                                   "and quote [STUDENT_ID_1].", delay=22)
            box.press("Tab")
            settle(1200)
            show(page.get_by_text("2 · Put your details back into the AI's answer"), 10)
        if step("put_back", put_back):
            shot("put_back", "When the A.I. answers, paste its reply back, and your details are "
                             "filled in again, only here.")
        timeline["end"] = round(time.monotonic() - t0, 3)
        video = page.video.path() if page.video else None
        context.close()             # writes the screen recording
        browser.close()
        if video:
            import shutil
            shutil.move(video, OUT / "screen.webm")
            (OUT / "timeline.json").write_text(json.dumps(timeline), encoding="utf-8")
finally:
    server.terminate()
    server.wait(timeout=15)
    log.close()

manifest.append({"file": "end_card", "narration":
                 "Everything is measured. On a question set frozen before testing: ninety "
                 "percent correct in any language, every unanswerable question refused, and "
                 "sixteen of sixteen checked answers right. Course Compass: curriculum answers "
                 "you can check."})
(OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print("shots:", len(manifest) - 1, "failed:", failures or "none")
sys.exit(1 if failures else 0)
