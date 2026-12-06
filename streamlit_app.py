"""Course Compass student interface.

Default: runs the engine in-process (one command; also what the Hugging Face Space runs).
Set UNIVERSITY_API_URL to call a separately running FastAPI service instead.
"""
from __future__ import annotations

import html
import os

import streamlit as st

from Code import planner, safe_ai
from Code.course_core import (DEPARTMENTS, EXAMPLES, ROOT, SHORT_NAMES, CourseAssistant,
                              document_path)
from Code.page_view import best_sentence, render_page

API_URL = os.getenv("UNIVERSITY_API_URL", "").rstrip("/")
SESSION_AI_LIMIT = int(os.getenv("SESSION_AI_LIMIT", "25"))

ASK_EXAMPLES = EXAMPLES  # from data/programmes.json
COMPARE_EXAMPLES = [
    "How many ECTS credits does the thesis comprise?",
    "How long must the internship last?",
    "What English level is required for admission?",
]
VERDICTS = {
    "verified": ("✓ Checked twice", "#0f7b4f", "#e3f5ec"),
    "screened": ("📄 Copied from the page, meaning not checked", "#1d5fa8", "#e6effa"),
    "check": ("⚠ Partly confirmed: check the page", "#9a5b00", "#fff3dc"),
    "not_answered": ("✗ Not answered by these pages", "#b42318", "#fde8e6"),
    "contradicted": ("✗ Contradicted by the page", "#b42318", "#fde8e6"),
    "abstained": ("○ Not in the documents", "#5b6270", "#eef0f3"),
    "error": ("! Model unavailable", "#b42318", "#fde8e6"),
}
READER_ICONS = {"supported": "✅", "contradicted": "❌", "not_in_source": "⚠️", "unchecked": "·"}
TABLE_ICONS = {"matches": "✅", "differs": "❌", "not_in_table": "·", "unavailable": "·"}
METHOD_TEXT = {"title": "📄 title match", "ai": "🤖 placed by AI",
               "student": "✋ chosen by you", "unassigned": "not placed yet", "failed": "not passed"}
LABEL_LEGEND = """
| Label | Meaning |
|---|---|
| ✓ **Checked twice** | Every sentence cites a page; a second AI model and a word-and-number check both found it on that page. Table pages were also re-read from the page image. |
| ⚠ **Partly confirmed: check the page** | Something could not be confirmed (e.g. a table value or part of the question). Read the highlighted page. |
| ✗ **Not answered / Contradicted** | The cited pages do not answer the question, or say something else. |
| ○ **Not in the documents** | Nothing relevant was found, so nothing was written. |
| 📄 **Copied from the page** | Free mode: a sentence copied from the page, its meaning not checked by a model. |
"""
LEXICAL_TEXT = {
    "supported": "words and numbers found on the cited page",
    "uncited": "no citation",
    "number_not_in_evidence": "a number is not on the cited page",
    "weak_support": "few words match the cited page",
}

st.set_page_config(page_title="Course Compass · Klagenfurt curricula", page_icon="🧭",
                   layout="wide", initial_sidebar_state="collapsed")
st.markdown("""
<style>
.block-container {max-width: 1120px; padding-top: 2.2rem;}
.cc-hero h1 {font-size: 2.3rem; margin-bottom: .1rem;}
.cc-hero p {color: #4a5160; font-size: 1.05rem; margin-top: 0;}
.cc-pill {display:inline-block; padding: .28rem .75rem; border-radius: 999px; font-weight: 600;
          font-size: .92rem; margin: .2rem 0 .6rem 0;}
.cc-mode {font-size: .85rem; color: #4a5160;}
.cc-terms code {font-size: .8rem;}
.cc-card-title {font-weight: 700; font-size: 1.02rem; margin-bottom: .15rem;}
.cc-badges {display:flex; flex-wrap:wrap; gap:.4rem; margin:.1rem 0 .9rem 0;}
.cc-badges span {background:#f3f5f8; border:1px solid #e2e6ec; border-radius:999px;
                 padding:.22rem .7rem; font-size:.86rem; color:#2f3542;}
.cc-box {white-space:pre-wrap; font-family:ui-monospace,Menlo,Consolas,monospace; font-size:.8rem;
         background:#fafbfc; border:1px solid #e2e6ec; border-radius:6px; padding:.6rem .7rem;
         max-height:300px; overflow:auto;}
.cc-box mark {background:#ffe08a; border-radius:3px; padding:0 .1rem;}
.cc-subject {font-weight:700;}
.cc-summary {background:#f4f1ff; border-left: 4px solid #6b4fd8; padding:.8rem 1rem;
             border-radius: 6px; margin: .4rem 0 1rem 0;}
</style>""", unsafe_allow_html=True)


@st.cache_resource(show_spinner="Reading the curriculum documents…")
def local_assistant() -> CourseAssistant:
    if not os.getenv("OPENAI_API_KEY"):
        try:  # Streamlit / Hugging Face secrets
            key = st.secrets.get("OPENAI_API_KEY")
            if key:
                os.environ["OPENAI_API_KEY"] = key
        except Exception:
            pass
    return CourseAssistant()


def ai_allowed() -> bool:
    return st.session_state.get("ai_questions", 0) < SESSION_AI_LIMIT


def ask(question: str, department: str) -> dict:
    if API_URL:
        import requests
        response = requests.post(f"{API_URL}/ask", json={"department": department,
                                                         "question": question}, timeout=60)
        response.raise_for_status()
        return response.json()
    return local_assistant().ask(question, department)


def compare(question: str, departments: list[str]) -> dict:
    if API_URL:
        import requests
        response = requests.post(f"{API_URL}/compare", json={
            "question": question, "departments": departments}, timeout=120)
        response.raise_for_status()
        return response.json()
    return local_assistant().compare(question, departments)


@st.cache_data(show_spinner=False, max_entries=64)
def page_png(department: str, document: str, page: int, highlight: str, crop: bool) -> bytes:
    if API_URL:
        import requests
        response = requests.get(f"{API_URL}/page", params={
            "department": department, "document": document, "page": page,
            "highlight": highlight, "crop": crop}, timeout=60)
        response.raise_for_status()
        return response.content
    return render_page(document_path(department, document), page, highlight, crop=crop)


def pill(verdict: str, text: str | None = None) -> None:
    label, colour, background = VERDICTS.get(verdict, (verdict, "#333", "#eee"))
    tip = f' title="{html.escape(text)}"' if text else ""
    st.markdown(f'<span class="cc-pill" style="color:{colour};background:{background}"{tip}>'
                f"{label}</span>", unsafe_allow_html=True)


def claim_for_source(result: dict, source_id: str) -> str:
    for line in result["answer"].splitlines():
        if f"[{source_id}]" in line:
            return line
    return result["answer"]


def show_sources(result: dict, key: str, expanded_first: bool = True) -> None:
    for n, source in enumerate(result.get("sources") or []):
        page = source.get("page")
        title = (f"[{source['id']}] {source['document']}" + (f" · page {page}" if page else "")
                 + (" · table" if source.get("table") else ""))
        with st.expander(title, expanded=expanded_first and n == 0 and bool(page)):
            highlight = best_sentence(source["excerpt"], claim_for_source(result, source["id"]))
            if page and source["document"].lower().endswith(".pdf"):
                whole = st.toggle("Show the whole page", key=f"whole-{key}-{source['id']}")
                try:
                    st.image(page_png(source["department"], source["document"], page, highlight,
                                      not whole),
                             caption="The highlighted sentence is the evidence for this answer.")
                except Exception:
                    st.caption("The page image is unavailable; the excerpt is shown instead.")
                    st.write(source["excerpt"])
            else:
                st.caption("Text source (no page image).")
                st.write(source["excerpt"])


def show_checks(result: dict) -> None:
    review = result.get("review") or {}
    grounding = result.get("grounding") or {}
    if review.get("status") == "done":
        st.markdown(f"**Second reader** ({review['model']}): does the answer address the "
                    f"question? **{review['answers_question']}**. {review.get('reason', '')}")
        for row in review["sentences"]:
            st.markdown(f"{READER_ICONS.get(row['verdict'], '·')} {row.get('sentence', '')}  \n"
                        f"<small>{html.escape(row['verdict'].replace('_', ' '))}: "
                        f"{html.escape(row.get('reason', ''))}</small>", unsafe_allow_html=True)
    elif review.get("status") == "unavailable":
        st.caption("The second reader was unavailable for this answer; only the word and number check ran.")
    table = result.get("table_check") or {}
    if table.get("checks"):
        st.markdown(f"**Table re-read from the page image** ({table.get('model', '')}): the cited "
                    "page holds a table whose text loses its layout, so the page itself was read.")
        for check in table["checks"]:
            says = f" It reads: *{html.escape(check['table_says'])}*." if check.get("table_says") else ""
            st.markdown(f"{TABLE_ICONS.get(check['verdict'], '·')} page {check['page']}: "
                        f"**{check['verdict'].replace('_', ' ')}**.{says} "
                        f"<small>{html.escape(check.get('reason', ''))}</small>",
                        unsafe_allow_html=True)
    if grounding.get("sentences"):
        st.markdown("**Word and number check** (deterministic, no model)")
        for row in grounding["sentences"]:
            st.caption(f"{LEXICAL_TEXT.get(row['status'], row['status'])} · "
                       f"{', '.join(row['citations']) or 'no citation'} · {row['sentence'][:160]}")


def show_meta(result: dict) -> None:
    parts = []
    if result.get("searched_terms"):
        parts.append("also searched for " + ", ".join(f"<i>{html.escape(t)}</i>"
                                                       for t in result["searched_terms"][:8]))
    if result.get("second_look"):
        parts.append("looked twice (a wider search, because the first answer missed or rested only on a table)")
    cost = 0.0
    for usage in [result.get("usage"), (result.get("review") or {}).get("usage"),
                  (result.get("table_check") or {}).get("usage")]:
        if usage and usage.get("estimated_cost_usd"):
            cost += usage["estimated_cost_usd"]
    if result.get("model"):
        parts.append(f"answer by {result['model']}" + (f" · ≈ ${cost:.4f}" if cost else ""))
    if result.get("cached"):
        parts.append("served from cache")
    if parts:
        st.markdown(f'<div class="cc-mode cc-terms">{" · ".join(parts)}</div>',
                    unsafe_allow_html=True)


def show_result(result: dict, key: str) -> None:
    pill(result.get("verdict", result["mode"]), result.get("verdict_text"))
    if result.get("verdict_text"):
        st.caption(result["verdict_text"])
    st.markdown(result["answer"])
    if result.get("warning"):
        st.warning(result["warning"])
    show_meta(result)
    if result["mode"] in {"llm", "extractive"}:
        with st.expander("How this answer was checked"):
            show_checks(result)
        st.markdown("##### Evidence")
        show_sources(result, key)


# ------------------------------------------------------------------ header
engine = None if API_URL else local_assistant()
AI_ON = engine is not None and engine.client is not None
st.markdown('<div class="cc-hero"><h1>🧭 Course Compass</h1>'
            + ("<p>Curriculum answers you can check. Ask in any language and get the answer, "
               "the page that proves it, and a second AI that checks it, or an honest "
               "<i>not in the documents</i>.</p></div>" if AI_ON or API_URL else
               "<p>Curriculum answers you can check. Every answer shows the page it came from, "
               "and the assistant says so when the documents don't cover your question.</p></div>"),
            unsafe_allow_html=True)
st.markdown('<div class="cc-badges"><span>📄 Every answer opens its PDF page, highlighted</span>'
            + ('<span>🔎 A second AI checks each sentence, and re-reads tables from the page image</span>'
               if AI_ON or API_URL else "")
            + '<span>○ Refuses instead of guessing</span>'
            '<span>🔒 Personal data removed before any AI: study planner, and a safe copy for ChatGPT</span></div>',
            unsafe_allow_html=True)
if engine is not None:
    if engine.client is None:
        st.info("Free mode: no AI key is configured, so answers are sentences copied from the "
                "documents and nothing is generated.", icon="📄")
    elif not engine.ai_available:
        st.warning("Today's AI budget for this public demo is used up. Answers are copied "
                   "from the documents until tomorrow.", icon="⏸️")
    else:
        st.markdown(f'<div class="cc-mode">AI mode · answers by <b>{engine.chat_model}</b>, '
                    f"checked by <b>{engine.review_model}</b> · University of Klagenfurt "
                    "curricula · not an official university service</div>",
                    unsafe_allow_html=True)

with st.expander("What the labels mean"):
    st.markdown(LABEL_LEGEND)

ask_tab, plan_tab, safe_tab, compare_tab, about_tab = st.tabs(
    ["Ask a question", "Plan my studies", "Use any AI safely", "Compare programmes",
     "How it works · limits"])

# ------------------------------------------------------------------ ask
with ask_tab:
    department = st.selectbox("Your programme", list(DEPARTMENTS),
                              format_func=lambda k: DEPARTMENTS[k], key="dept")
    st.caption("Try:")
    for column, example in zip(st.columns(3), ASK_EXAMPLES.get(department, [])):
        if column.button(example, key=f"ex-{department}-{example}"):
            st.session_state["question"] = example
    question = st.text_area("Your question", key="question", max_chars=800, height=90,
                            placeholder="How many ECTS credits does the Master's thesis comprise?")
    if st.button("Find the answer", type="primary", disabled=len(question.strip()) < 4):
        if not ai_allowed() and engine is not None and engine.client is not None:
            st.info(f"You've asked {SESSION_AI_LIMIT} questions in this session, the limit for "
                    "the public demo. Please reload the page later.")
        else:
            try:
                with st.spinner("Searching the curriculum, writing and checking the answer…"):
                    st.session_state["last"] = ask(question.strip(), department)
                st.session_state["ai_questions"] = st.session_state.get("ai_questions", 0) + 1
            except Exception:
                st.error("The assistant is unavailable right now. Please retry.")
    last = st.session_state.get("last")
    if last and last["department"] == department:
        st.divider()
        show_result(last, "ask")

# ------------------------------------------------------------------ planner
DATA_DIR = engine.data_dir if engine is not None else ROOT / "data"
PLANNABLE = planner.available_programmes(DATA_DIR, list(DEPARTMENTS))


def marked_transcript(text: str, findings) -> str:
    """The transcript as HTML with every removed value highlighted (shown only here)."""
    out, position = [], 0
    for f in findings:
        out.append(html.escape(text[position:f.start]))
        out.append(f'<mark title="{html.escape(f.kind)}">{html.escape(text[f.start:f.end])}</mark>')
        position = f.end
    out.append(html.escape(text[position:]))
    return "".join(out)


def show_plan(result, stored: dict) -> None:
    rows = {r.n: r for r in result.rows}
    open_rows = [r for r in result.rows if r.method == "unassigned"]
    remaining = max(0.0, result.total_required - result.total_done)
    c1, c2, c3 = st.columns(3)
    c1.metric("Credits counted", f"{result.total_done:g} / {result.total_required:g} ECTS")
    c2.metric("Still needed", f"{remaining:g} ECTS")
    c3.metric("Courses not placed yet", str(len(open_rows)))
    st.progress(min(1.0, result.total_done / (result.total_required or 1)))
    ai = stored.get("ai") or {}
    if ai.get("status") == "done":
        st.caption(f"{ai.get('placed', 0)} of {ai.get('sent', 0)} courses without a matching "
                   f"curriculum title were placed by {ai.get('model')} from their titles and "
                   "credits only. Check them in the table below.")
    elif ai.get("status") == "unparseable":
        st.warning("The AI's reply could not be used, so only title matches were placed. "
                   "Place the other courses yourself in the table below.")
    elif ai.get("status") == "blocked":
        st.error("Nothing was sent: the send check found personal data in the course list.")
    elif ai.get("status") in {"unavailable", "error"} or not AI_ON:
        st.caption("Only courses whose title matches a curriculum course were placed "
                   "automatically. Place the others yourself in the table below.")
    for subject in result.subjects:
        with st.container(border=True):
            done, need = subject["done"], subject["ects"]
            head = (f'<span class="cc-subject">{html.escape(subject["name"])}</span> · '
                    f"{done:g} of {need:g} ECTS")
            if subject["remaining"]:
                head += f" · <b>{subject['remaining']:g} still needed</b>"
            else:
                head += " · ✓ complete"
            if subject["surplus"]:
                head += f" · {subject['surplus']:g} above the requirement (not moved elsewhere)"
            st.markdown(head, unsafe_allow_html=True)
            st.progress(min(1.0, done / (need or 1)))
            counted = [rows[n] for n in subject["counted"]]
            if counted:
                st.caption(" · ".join(f"{r.title} ({r.ects:g}) — {METHOD_TEXT[r.method]}"
                                      for r in counted))
            missing = subject.get("missing_courses") or []
            if missing:
                shown = "; ".join(f"**{c['code']} {html.escape(c['title'])}** ({c['ects']} ECTS)"
                                  for c in missing[:8])
                more = f" … and {len(missing) - 8} more" if len(missing) > 8 else ""
                st.markdown("Missing required courses: " + shown + more)
            evidence = subject["evidence"][-1]
            with st.expander(f"Where this is written: page {evidence['page']}"):
                try:
                    st.image(page_png(result.programme, evidence["document"], evidence["page"],
                                      evidence["quote"], True),
                             caption=f"“{evidence['quote']}”")
                except Exception:
                    st.caption(f"“{evidence['quote']}” (page {evidence['page']})")
    failed = [r for r in result.rows if r.failed]
    if failed:
        st.caption("Not counted (not passed): " + ", ".join(r.title for r in failed))

    st.markdown("##### Change where a course counts")
    import pandas as pd

    names = {s["id"]: s["name"] for s in result.subjects}
    by_name = {v: k for k, v in names.items()}
    choices = ["(not counted)"] + list(names.values())
    table = pd.DataFrame([{"#": r.n, "Course": r.title, "ECTS": r.ects,
                           "Counts toward": names.get(r.subject, "(not counted)"),
                           "How": METHOD_TEXT[r.method]} for r in result.rows if not r.failed])
    edited = st.data_editor(
        table, hide_index=True, key=f"plan_editor_{stored['version']}",
        disabled=["#", "Course", "ECTS", "How"],
        column_config={"Counts toward": st.column_config.SelectboxColumn(
            "Counts toward", options=choices, required=True)})
    changed = False
    for record in edited.to_dict("records"):
        n = int(record["#"])
        subject = by_name.get(record["Counts toward"])
        if subject != rows[n].subject:
            stored["assignments"][n] = (subject, "student", "chosen by you")
            changed = True
    if changed:
        stored["version"] += 1
        st.rerun()
    st.caption("A planning aid, not an official audit: recognition, double-degree courses and "
               "which elective counts where are decided by the Programme Director.")


with plan_tab:
    st.markdown("**What do I still need?** Paste your transcript (or try the fictional sample). "
                "Course Compass removes your personal data *before* anything is sent, shows you "
                "exactly what the AI receives (course titles and credits, nothing else), and "
                "counts every requirement against the page of the curriculum that sets it.")
    if not PLANNABLE:
        st.info("The planner has no programme requirements yet.")
    else:
        plan_programme = st.selectbox("Your programme", PLANNABLE, key="plan_programme",
                                      format_func=lambda k: DEPARTMENTS[k])
        st.caption("Requirements are quoted from the curriculum of each programme ("
                   + ", ".join(SHORT_NAMES[p] for p in PLANNABLE) + ").")
        left_btn, right_upload = st.columns([1, 2])
        if left_btn.button("Load the fictional sample transcript", key="plan_sample"):
            st.session_state["plan_text"] = planner.sample_transcript(plan_programme) or ""
        upload = right_upload.file_uploader("…or upload your transcript (PDF or TXT)",
                                            type=["pdf", "txt"], key="plan_upload")
        if upload is not None and st.session_state.get("plan_upload_seen") != (upload.name, upload.size):
            st.session_state["plan_upload_seen"] = (upload.name, upload.size)
            data = upload.getvalue()
            try:
                st.session_state["plan_text"] = (planner.transcript_text_from_pdf(data)
                                                 if upload.name.lower().endswith(".pdf")
                                                 else data.decode("utf-8", errors="replace"))
            except Exception:
                st.error("This file could not be read. Paste the text instead.")
        transcript = st.text_area("Transcript", key="plan_text", height=180, max_chars=30000,
                                  placeholder="623.404 VI Machine Learning and Deep Learning  6,0 ECTS  1 (sehr gut)")
        if transcript.strip():
            prepared = planner.prepare(transcript, plan_programme, DATA_DIR)
            kinds = sorted({f.kind.replace("_", " ") for f in prepared["findings"]})
            st.markdown("##### 1 · Your data stays here")
            mine, theirs = st.columns(2)
            with mine:
                st.markdown("**Your transcript** (removed values highlighted)")
                st.markdown(f'<div class="cc-box">{marked_transcript(transcript, prepared["findings"])}</div>',
                            unsafe_allow_html=True)
                st.caption(("Removed: " + ", ".join(kinds) + ". ") if kinds else "No personal data found. ")
            with theirs:
                st.markdown("**What the AI receives**")
                st.code(prepared["payload"] or "(nothing: every course matched a curriculum course "
                        "by its title, so no AI call is needed)", language=None, wrap_lines=True)
                st.caption("Course titles and credits only: no name, student number, date of "
                           "birth, address or grade. Courses that match the curriculum by title "
                           "are placed without the AI.")
                if prepared["gate"]:
                    st.error("Send check failed, nothing will be sent: " + ", ".join(prepared["gate"]))
                elif prepared["payload"]:
                    st.success("Send check passed: no removed value and no personal-data pattern "
                               "is in this text.", icon="🔒")
            st.markdown("##### 2 · Your progress")
            if not prepared["rows"]:
                st.info("No course lines with credits were found. Each course needs a credit "
                        "value, e.g. “Machine Learning 6 ECTS” or “Machine Learning; 6”.")
            elif st.button("Check my progress", type="primary", key="plan_go",
                           disabled=bool(prepared["gate"])):
                use_ai = AI_ON and engine is not None and ai_allowed()
                result = planner.plan(transcript, plan_programme, DATA_DIR,
                                      assistant=engine if use_ai else None, use_ai=use_ai)
                if use_ai and (result.ai or {}).get("status") == "done":
                    st.session_state["ai_questions"] = st.session_state.get("ai_questions", 0) + 1
                st.session_state["plan"] = {
                    "text": transcript, "programme": plan_programme, "ai": result.ai, "version": 0,
                    "assignments": {r.n: (r.subject, r.method, r.reason) for r in result.rows}}
            stored = st.session_state.get("plan")
            if stored and stored["text"] == transcript and stored["programme"] == plan_programme:
                replay = planner.plan(transcript, plan_programme, DATA_DIR,
                                      assignments=stored["assignments"])
                show_plan(replay, stored)

# ------------------------------------------------------------------ use any AI safely
with safe_tab:
    st.markdown("**Ask ChatGPT or any AI about a letter, an e-mail or your transcript, without "
                "giving away who you are.** Paste it here first. Your personal data is replaced on "
                "this page (no AI is called in this tab), and you copy a safe version. When the AI "
                "answers, paste its reply below to put your details back, here, only for you.")
    sample_col, upload_col = st.columns([1, 2])
    if sample_col.button("Load a fictional sample letter", key="safe_sample"):
        st.session_state["safe_text"] = safe_ai.SAMPLE_LETTER
    safe_upload = upload_col.file_uploader("…or upload a document (PDF or TXT)", type=["pdf", "txt"],
                                           key="safe_upload")
    if safe_upload is not None and st.session_state.get("safe_upload_seen") != (safe_upload.name, safe_upload.size):
        st.session_state["safe_upload_seen"] = (safe_upload.name, safe_upload.size)
        data = safe_upload.getvalue()
        try:
            st.session_state["safe_text"] = (planner.transcript_text_from_pdf(data)
                                             if safe_upload.name.lower().endswith(".pdf")
                                             else data.decode("utf-8", errors="replace"))
        except Exception:
            st.error("This file could not be read. Paste the text instead.")
    safe_text = st.text_area("Your document", key="safe_text", height=200, max_chars=30000,
                             placeholder="Paste a letter, an e-mail or a transcript")
    safe_extra = st.text_input("Also remove these words (comma-separated), e.g. a name the rules missed",
                               key="safe_extra")
    if safe_text.strip():
        protected = safe_ai.protect(safe_text, [t for t in safe_extra.split(",") if t.strip()])
        st.markdown("##### 1 · Check what is removed")
        original_col, safe_col = st.columns(2)
        with original_col:
            st.markdown("**Your document** (removed values highlighted)")
            st.markdown(f'<div class="cc-box">{marked_transcript(safe_text, protected["findings"])}</div>',
                        unsafe_allow_html=True)
            if protected["summary"]:
                st.caption("Replaced: " + ", ".join(f"{n} {kind}" for kind, n in protected["summary"]) + ".")
            else:
                st.caption("The rules found no personal data. Add anything they missed above.")
        with safe_col:
            st.markdown("**Safe version to paste into any AI** (copy icon at the top right)")
            if protected["gate"]:
                st.error("Not safe to send yet, still in the text: " + ", ".join(protected["gate"])
                         + ". Add the missing words above.")
            else:
                st.code(protected["prompt"], language=None, wrap_lines=True)
                st.success("Send check passed: none of the removed values and no personal-data "
                           "pattern is in this text.", icon="🔒")
                st.download_button("Download the safe version (.txt)", protected["prompt"],
                                   file_name="safe_version.txt", key="safe_download")
        if protected["replaced"]:
            with st.expander("What each placeholder stands for (shown only to you)"):
                import pandas as pd

                st.dataframe(pd.DataFrame([{"Placeholder": ph, "Type": safe_ai.KIND_NAMES.get(kind, kind),
                                            "Your value": value}
                                           for ph, (kind, value) in protected["replaced"].items()]),
                             hide_index=True)
        st.caption("The rules catch names next to labels, titles, greetings and sign-offs, student "
                   "numbers, dates of birth, addresses, e-mail addresses, phone numbers, IBANs and "
                   "social security numbers. They can miss a name without such a cue: read the "
                   "highlighted text before you copy.")
        st.markdown("##### 2 · Put your details back into the AI's answer")
        reply = st.text_area("Paste the AI's answer", key="safe_reply", height=140,
                             placeholder="Dear [NAME_1_LAST], you need to pay by …")
        if reply.strip():
            restored, filled = safe_ai.put_back(reply, protected["findings"])
            st.markdown(f"**Your answer with your details** ({filled} placeholder"
                        f"{'' if filled == 1 else 's'} filled in, on this page only)")
            st.code(restored, language=None, wrap_lines=True)
    st.caption("Nothing is stored. On the hosted demo the text passes through this app's server "
               "memory; run Course Compass on your own computer to keep it there. The approach "
               "comes from the author's BriefSafe project (github.com/Jeeson-Kurian/BreifSafe).")

# ------------------------------------------------------------------ compare
with compare_tab:
    st.markdown("The right answer often depends on the programme. Ask once and see each "
                "programme's answer side by side, each with its own page.")
    for column, example in zip(st.columns(3), COMPARE_EXAMPLES):
        if column.button(example, key=f"cmp-{example}"):
            st.session_state["cmp_question"] = example
    cmp_question = st.text_input("Question for every programme", key="cmp_question",
                                 max_chars=800,
                                 placeholder="How many ECTS credits does the thesis comprise?")
    chosen = st.multiselect("Programmes", list(DEPARTMENTS), default=list(DEPARTMENTS),
                            format_func=lambda k: SHORT_NAMES[k])
    if st.button("Compare", type="primary", disabled=len(cmp_question.strip()) < 4 or not chosen):
        if not ai_allowed() and engine is not None and engine.client is not None:
            st.info("Session limit for the public demo reached. Please reload later.")
        else:
            try:
                with st.spinner("Asking each programme's curriculum…"):
                    st.session_state["cmp"] = compare(cmp_question.strip(), chosen)
                st.session_state["ai_questions"] = st.session_state.get("ai_questions", 0) + len(chosen)
            except Exception:
                st.error("The assistant is unavailable right now. Please retry.")
    cmp = st.session_state.get("cmp")
    if cmp:
        st.divider()
        if cmp.get("summary"):
            st.markdown(f'<div class="cc-summary"><b>In short:</b> {html.escape(cmp["summary"])}'
                        "<br><small>Written by the model only from the answers marked ✓ checked twice; "
                        "every number in it appears in one of them.</small></div>",
                        unsafe_allow_html=True)
        results = cmp["results"]
        for row_start in range(0, len(results), 2):
            columns = st.columns(2)
            for column, result in zip(columns, results[row_start:row_start + 2]):
                with column.container(border=True):
                    st.markdown(f'<div class="cc-card-title">{html.escape(DEPARTMENTS[result["department"]])}</div>',
                                unsafe_allow_html=True)
                    pill(result.get("verdict", result["mode"]), result.get("verdict_text"))
                    st.markdown(result["answer"])
                    if result["mode"] in {"llm", "extractive"}:
                        show_sources(result, f"cmp-{result['department']}", expanded_first=False)

# ------------------------------------------------------------------ about
with about_tab:
    st.markdown("""
**What happens when you ask**

1. **Understanding (AI).** A language model lists the key words of your question with the
   words a curriculum uses for them, in English and German. So *tesi*, *thesis* and
   *Masterarbeit* all reach the same page.
2. **Search.** A keyword search (BM25) looks only inside the selected programme's documents.
   Optional embeddings can re-order the results but never add new ones.
3. **Evidence gate.** If the best page covers too little of your question, Course Compass
   says it cannot find the answer, and no answer is written.
4. **Answer (AI).** A model writes a short answer using only the retrieved excerpts, with a
   citation on every sentence.
5. **Second reader (AI).** A different model checks each sentence against its cited page
   (supported, contradicted or not in the source) and whether the question was actually
   answered. If not, Course Compass searches once more, more widely, before giving up.
6. **Word and number check.** A deterministic check flags any number in the answer that
   does not appear on the cited page.
7. **Table re-read (AI).** PDF tables lose their layout when their text is extracted, so a
   number can land in the wrong row. When an answer cites a table page, the second-reader
   model looks at the *image* of the page. If it reads something else, the answer is
   labelled *check the page* and Course Compass searches once more.

**Use any AI safely**

Before a student pastes a letter, an e-mail or a transcript into ChatGPT or any other AI, the
same rules replace their personal data with numbered placeholders ([NAME_1], [IBAN_1]) on this
page, without calling any model. The same person keeps the same placeholder, so the AI can still
follow the text. The AI's reply can be pasted back, and the placeholders are filled in again
locally. The approach comes from the author's BriefSafe project.

**Study planner**

Personal data (name, student number, date of birth, address, e-mail, phone, IBAN) is found
with rules and removed in the app before any AI call, and a send check re-tests the exact
text. The AI only ever sees course titles and credits, and only for courses that don't match
a curriculum course by title. Every requirement links to the curriculum page that sets it;
all sums are computed in code, not by the model.

**Limits you should know**

- Four curricula from one university; they can change. The English versions say they are
  not legally binding. Check the official documents before decisions.
- The second reader is itself a model and can be wrong. The evaluation in the repository
  measures how often it catches planted errors.
- Questions and excerpts are sent to the model provider (OpenAI). Don't enter personal data.
- The planner is a planning aid, not an official audit; recognition and elective rules are
  decided by the Programme Director. Transcripts are not stored.
- This is a student hackathon prototype (AI OpenBuild and SLAY HACKS 2026), not an official
  university service.
""")
    if engine is not None and engine.stats:
        st.caption("This server since start: " + ", ".join(
            f"{k.replace('_', ' ')} = {v}" for k, v in sorted(engine.stats.items())))
