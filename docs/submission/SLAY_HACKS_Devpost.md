# Course Compass: SLAY HACKS 2026 submission text

Copy each section into the matching Devpost field. All numbers are from live run 9
(5 Dec 2026, [`eval/LLM_RESULTS.md`](../../eval/LLM_RESULTS.md)) and the offline tests.

**Lines to check before submitting:** the *Team* line. The *Students* line: replace it if you
run the student check before the deadline (`docs/student_testing/`).

---

**Project name:** Course Compass

**Tagline (Devpost "elevator pitch", max 200 characters):**
An evidence-checked AI layer for official documents: answers in any language with the page that proves them, a second AI that checks them, or an honest "not in the documents".

---

## Inspiration

How many ECTS credits is the master's thesis worth? At the University of Klagenfurt the answer
is 23 in AI and Cybersecurity, 25 in Informatics and 30 in Worlds of English, a programme whose
curriculum exists only in German. International students ask in English, Italian (AI and
Cybersecurity is a double degree with Udine) or their own language. A chatbot that answers
fluently from the wrong programme or the wrong page is worse than no answer, because students
plan their semesters on it. I wanted an assistant whose every answer a student can check in
ten seconds.

## What it does (problem, solution, intended users)

Course Compass is an **evidence-checked AI layer for official documents**. Every answer comes
with the page that proves it and a second AI's check, or the app refuses. Its first use case is
university curricula. Swap the PDFs and it works for any university, or for any official rules
(visa, tax, insurance).

**Users:** students at the University of Klagenfurt, especially international students reading
curricula that are long, legal and sometimes only in German. Study advisors and the
Studienabteilung benefit too: fewer repeated questions, and answers that point to the rule.

**Ask a question** in any language. Course Compass:
1. **Understands the question with AI** and maps your words to the curriculum's terms
   (*tesi* → *thesis* → *Masterarbeit*).
2. **Searches only your programme's documents** and refuses when the best page covers too
   little of the question, so it does not make up an answer.
3. **Answers from the excerpts only**, with a citation on every sentence. **The real PDF page
   opens with the supporting sentence highlighted.**
4. **Has a second AI check it.** A different model judges every sentence against its page, and
   whether the question was actually answered. A deterministic check flags any number that
   is not on the page.
5. **Re-reads tables from the page image.** PDF tables lose their layout in text extraction,
   so a number can land in the wrong row. When an answer cites a table page, the second
   reader looks at the *image* of the page. An answer resting only on tables gets a wider
   search for the rule in running text.

The student sees one plain label: *checked twice*, *check the page*, *not answered by these
pages*, *contradicted* or *not in the documents*. **Compare mode** asks one question for every
programme side by side.

**Plan my studies (new, all four programmes):** paste your transcript and see what you still need. Your name,
student number, birth date, address and e-mail are removed in the app **before any AI call**,
and you see exactly what the AI receives: course titles and credits, nothing else. A send check
re-tests that exact text and blocks it if personal data remains. Courses that match the
curriculum by title are placed without AI. Each requirement (e.g. *34 ECTS in required
subjects*) is quoted from the curriculum and opens its page highlighted, and all sums are
computed in code. You can change any assignment. Writing the requirements files even turned
up an inconsistency in one curriculum: the German Worlds of English curriculum gives two courses
different credits in its binding table and in its recommended plan.

**Use any AI safely (new):** students already paste letters, e-mails and transcripts into
ChatGPT. Here they paste them into Course Compass first. Names, student numbers, dates of birth,
addresses, e-mail addresses, phone numbers and IBANs are replaced by numbered placeholders on
the page (the same person keeps the same number, so the AI can still follow the text), with
**no AI call** in this tab. A send check tests the safe copy before the student can copy or
download it. When the AI answers, the student pastes the reply back and the placeholders are
filled in again, on the page only. This is my BriefSafe project's privacy design, rebuilt into
Course Compass.

## How we built it (AI implementation)

Python, Streamlit (student UI) and FastAPI (API). Retrieval is BM25 over page-aware passages,
scoped to one programme; optional embeddings can re-order candidates but never add evidence.
Passages flattened from PDF tables are detected and ranked below running text.

| Step | Model / method | Role |
|---|---|---|
| Question understanding | OpenAI `gpt-4o-mini`, JSON | Curriculum terms in English and German; may only expand words the student wrote |
| Answer | `gpt-4o-mini`, temperature 0 | Short answer from the excerpts, a citation on every sentence |
| Second reader | `gpt-4.1-mini`, JSON | Per-sentence verdict (supported / contradicted / not in source) and "was the question answered?" |
| Table re-read | `gpt-4.1-mini` with the **page image** | Reads the cited table as a table |
| Planner | `gpt-4o-mini`, JSON | Places courses without a title match into the programme's subjects; anything else is rejected |
| Use any AI safely | No model | Rules, placeholders, send check and restoring the reply all run without AI |
| Embeddings | `text-embedding-3-small` | Optional re-ranking |
| Word & number check, redaction, send check, arithmetic | Deterministic Python | No model |

All model output is treated as untrusted. JSON is parsed defensively, citations are validated,
and documents and course titles are passed as data, not instructions. The public demo has a
daily spending cap, a per-session limit and answer caching. Without a key, a free mode copies
source sentences and says that their meaning was not checked. The same app also ran
entirely on **local open models** (Qwen 2.5 7B + Llama 3.1 8B, CPU, $0); the safety properties
held. No model was trained or fine-tuned.

## How we tested it (responsible AI)

- **A frozen held-out set**: 26 questions in five languages, with paraphrases and near-miss
  questions the documents do not answer. It was committed before any system ran on it.
  AI mode, run 9: **60%** correct on the right page with a strict keyword match, **90%** in
  any language (model-graded), versus 10% for keyword-only search. **All 6 unanswerable
  questions were refused**. Of the answers labelled *checked twice*, **12 of 16** pass the
  strict keyword check and **16 of 16** the model-graded check (development set: 41 of 41 on both).
- **Planted errors**: 53 correct answers were corrupted on purpose. Changed numbers were
  caught **31/31**, answers to another question **47/48**, invented rules **53/53**, with
  **0/53** false alarms on untouched answers.
- **The planner**: tests check every requirement quote against its PDF page and every credit
  number against its quote (the subjects add up to 120 ECTS). Other tests check that the
  model never receives a name, student number, birth date, address, grade or course code from
  the sample transcript, and that the send check blocks a payload containing one.
- **Kept honest**: all nine live runs are in the repository, including run 7, which changed
  nothing. Every fix after run 1 was made after seeing held-out misses, so these numbers are
  not blind. Some development answers changed for the worse along the way (one is now refused,
  two cite another page that also states the fact), and all are reported. One full evaluation
  costs about $0.09.
- **Students:** the question sets were drafted with an AI assistant from the curriculum
  pages, not by students. A student check is prepared (`docs/student_testing/`) but has not
  been run yet.
- CI runs 105 offline tests (engine, API, planner, safe-AI helper, Streamlit UI) and the offline evaluation
  with regression floors, and builds both Docker images.

## Challenges we ran into

- **A test set you tune on lies to you.** Keyword search looked excellent on its development
  set (right page in the top 4 for 97.8%) and found the right page for only 35% of fresh
  questions, and 0 of 8 non-English ones.
- **Tables.** The Informatics thesis came out as "30 ECTS" from the semester plan, labelled
  *checked twice*, because 30 really is on that page (thesis *including* research seminar, 4th
  semester). Showing the page image to the checker was not enough: it confirmed the row. The
  fix that worked changed the search instead: an answer resting only on tables gets one wider
  look, and running text wins. The last case (the supplementary subject, "12" from one
  semester instead of 18) needed one more step: that wider look now reads running text only,
  and a table row that running text does not confirm is never labelled *checked twice*.
- **Models renumber lists.** The planner first sent courses numbered 11, 12, 14 and got
  answers for 1, 2, 3. They are now numbered 1..k and mapped back.
- **Refusing versus answering.** Every threshold that stops a made-up answer also withholds
  some real ones, so both rates are reported.

## Accomplishments that we're proud of

Every answer can be checked against its source in seconds. The assistant says *not in the
documents* instead of guessing (100% of unanswerable questions). A planner works on a
student's real transcript without the AI ever seeing who the student is, and any letter can
be taken to ChatGPT without the student's identity. And the evaluation
is honest enough to show its own regressions.

## What we learned

Citations are not correctness: an answer can quote a real page and still not answer the
question. Live runs find bugs that no offline test does. Privacy is easiest to explain when
the student can *see* what is sent.

## What's next

A student check with real questions. More universities: each programme needs only its PDFs and
one requirements file. The same layer for other official rules that people must act on, such as
residence permits, tax letters and insurance terms. My BriefSafe project already explains German
official letters with the same privacy-first design. Table extraction that keeps the layout. A
GPU-hosted open model, so nothing leaves the university.

## Built with

python · streamlit · fastapi · openai (gpt-4o-mini, gpt-4.1-mini, text-embedding-3-small) ·
bm25 · pypdf · pypdfium2 · faiss · numpy · pandas · ollama (local evaluation) · docker ·
github-actions

## Links and access

- **Live demo:** https://aau-course-compass.streamlit.app (AI mode while the daily budget
  lasts, then free mode). No login. *Ask*: pick a programme and click an example. *Plan my
  studies*: click **Load the fictional sample transcript**, then **Check my progress**.
- **Code and documentation:** https://github.com/Jeeson-Kurian/university-rag-chatbot (README:
  results, limitations, how to run; `MAINTENANCE.md`: setup and operations)
- **Video (2:15):** https://youtu.be/MluDmiPP1Lc
- **Screenshots:** `docs/submission/screenshots/` (00, 01, 02, 05, 06, 08, 09, 10 are the best
  for the gallery)

## Prior work, AI assistance, team

Before the event (May 2026) the repository held a LangChain/OpenAI prototype (kept in
`legacy/`, not used). Everything in the current app was built from 11 Nov 2026, inside the
SLAY HACKS development period: v3 engine, v4 AI checks and compare mode, and on 5 Dec the
table re-read and the study planner. The project is also entered in AI OpenBuild 2026. The
planner's privacy approach comes from my BriefSafe project, re-implemented in Python. Claude
gave substantial help with implementation, tests and documentation, and ChatGPT/Codex helped
verify the repository. This is disclosed in the commit history. Curriculum documents ©
University of Klagenfurt. This is an independent student prototype, not an official
university service.

**Team:** Jeeson Kurian (solo: design, engineering, evaluation). Confirm this before you submit.
