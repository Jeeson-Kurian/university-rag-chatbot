# 🧭 Course Compass

**An evidence-checked AI layer for official documents. First use case: university curricula.**

Ask in any language and get the answer, the PDF page that proves it, and a second AI that checks it,
or an honest *not in the documents*. Paste your transcript and see what you still need, with your
personal data removed before any AI call. And before you ask ChatGPT about anything else, get a safe
copy of your letter with your details replaced, and put them back into the answer afterwards. Swap
the PDFs and it works for any university, or for any official rules (visa, tax, insurance).

![Course Compass in six steps: answer with citation, highlighted page, second-AI check, refusal, privacy-first planner, credits still needed](docs/submission/course_compass_demo.gif)

**[Live demo](https://aau-course-compass.streamlit.app)** · **[Demo video (2.5 min)](https://youtu.be/MluDmiPP1Lc)** · **[Results](#results)** · **[Limits](#limitations)** · AI OpenBuild 2026 · SLAY HACKS 2026 · student prototype, not an official university service

---

## New on 5 Dec 2026 (built for SLAY HACKS)

| | |
|---|---|
| **Tables are re-read from the page image.** PDF tables lose their layout in text extraction, so a number can land in the wrong row; this was the main source of wrong *checked twice* answers. Table passages are now detected and ranked below running text. When an answer cites a table page, the second-reader model looks at the *image* of the page. An answer that rests only on table rows gets one wider search that reads running text only; if running text does not confirm it, it is never labelled *checked twice*. | ![Italian question, Informatics: 25 ECTS from the rule on page 14 after a wider look](docs/submission/screenshots/10_italian_informatics_thesis.png) |
| **Study planner: "what do I still need?"** Paste a transcript. Name, student number, birth date, address and e-mail are removed in the app *before* any AI call, and a send check re-tests the exact text. The AI sees course titles and credits only, and only for courses that do not match a curriculum course by title. Every requirement is counted in code against the curriculum page that sets it. All four programmes are covered. The privacy design comes from the author's [BriefSafe](https://github.com/Jeeson-Kurian/BreifSafe). | ![Your data stays here: removed values highlighted, the exact AI payload, send check passed](docs/submission/screenshots/08_planner_your_data_stays_here.png) |

Measured in live run 9 (5 Dec): on the held-out set **60% / 90%** correct (strict / any language,
up from 50% / 80% in run 5). Of the held-out answers labelled *checked twice*, **12 of 16 (75%)** pass the
strict keyword check and **16 of 16** pass the model-graded check (run 5: 9 and 12 of 13); on the
development set **41 of 41** pass both (run 5: 42 of 43).
[Details and the regressions below](#results).
A third, harder set of 50 questions (other languages, near-misses, prompt-injection attempts) is in
[`eval/EXPERT_RESULTS.md`](eval/EXPERT_RESULTS.md): free mode only so far, drafted with AI and awaiting human review.

## Live demo, tested on 30 Nov 2026

**https://aau-course-compass.streamlit.app** (AI mode, with a daily spending cap)

| Worlds of English: German-only curriculum, English question | Informatics: thesis credits |
|---|---|
| ![C1 answer from the German curriculum, checked twice](docs/submission/screenshots/live_demo_english_c1.png) | ![25 ECTS from page 14, checked twice](docs/submission/screenshots/live_demo_informatics_thesis.png) |
| Correct (C1), cited from page 5 of the German PDF; the AI also searched *Sprachniveau* and *Muttersprache*. About $0.0005 | Correct (25 ECTS), page 14. About $0.0004 |

## The problem

A curriculum question looks simple: *how many credits is the thesis worth?* The right answer depends
on the programme (23 ECTS in AI and Cybersecurity, 25 in Informatics, 30 in Worlds of English).
Some curricula exist only in German, and many international students ask in English or their own
language. A fluent chatbot answer from the wrong page is worse than no answer, because students
act on it.

## What Course Compass does

| You do | Course Compass does |
|---|---|
| Ask in English, German, Italian, Spanish… | **AI question understanding** turns your words into the terms the curriculum uses (*tesi* → *thesis* → *Masterarbeit*) |
| Pick your programme | Searches **only that programme's documents**, so another programme's rule can't leak in |
| Get an answer | Every sentence cites a page. **The real PDF page opens with the supporting sentence highlighted** |
| Trust it? | A **second AI reader** (a different model) checks every sentence against its page and whether your question was actually answered. A deterministic check flags any number not on the page |
| The first answer missed | It **looks again, wider**, before telling you it failed |
| Ask something the documents don't cover | It **says so** and writes nothing |
| The answer comes from a PDF table | The second reader **re-reads the page image**; a table-only answer gets a wider search for the rule in running text |
| Paste your transcript (*Plan my studies*) | **Personal data is removed before any AI call**; credits still needed per subject, each linked to the page that sets it |
| Want to ask ChatGPT about a letter (*Use any AI safely*) | Your details become placeholders such as [NAME_1] on the page, with **no AI call**; copy the safe version, then paste the AI's reply back to fill your details in locally |
| Not sure which programme matters | **Compare mode** answers the same question for every programme side by side |

## How it works

```
question (any language)
   │
   ├─► [AI] understand: key words + curriculum terms in English and German
   │
   ▼
BM25 keyword search inside ONE programme  (+ optional embedding re-rank, never new evidence)
   │
   ├─► evidence gate: best page covers too little of the question → "not in the documents"
   │
   ▼
[AI] answer from the excerpts only, a citation on every sentence
   │
   ├─► [AI] second reader (another model): each sentence supported / contradicted / not in source;
   │        does the answer address the question?  ── "no" → one wider second look
   ├─► word & number check (deterministic): every number must be on the cited page
   ├─► [AI] table re-read: cited table pages are read from the page IMAGE;
   │        misread, or table-only evidence ── one wider look for running text
   │
   ▼
label for the student + highlighted PDF page        (Compare: the same, for each programme)
```

| Step | Model | Why this choice |
|---|---|---|
| Question understanding | `gpt-4o-mini`, JSON output | Cheap, multilingual; can only add terms for words the student wrote |
| Answer | `gpt-4o-mini`, temperature 0 | Short, citation-constrained answers; ~$0.0003 each |
| Second reader | `gpt-4.1-mini` | A *different* model checks the first one; ~$0.001 per check |
| Embeddings (optional re-rank) | `text-embedding-3-small` | Cached on disk as `.npy`, no pickle |
| Free mode (no key) | none | Copies the best source sentences; labelled "meaning not checked" |

Public-demo safety: a daily spending cap (`DAILY_BUDGET_USD`, default $2) after which the app
falls back to free mode, a per-session question limit, answer caching, and excerpts passed to
the model as untrusted data.

## Use any AI safely

Students already paste letters, e-mails and transcripts into ChatGPT. This tab makes that safe:

```
letter / e-mail / transcript (pasted or uploaded, never stored)
   │
   ├─► personal data found by rules, no model: names (labels, titles, greetings, sign-offs),
   │   student numbers, dates of birth, addresses, e-mail, phone, IBAN, social security numbers,
   │   plus any words the student adds
   ├─► replaced by numbered placeholders: the same person or value keeps the same number
   │   ([NAME_1], [NAME_1_LAST], [IBAN_1]), so the AI can still follow the letter
   ├─► send check on the exact safe text; copy or download it only if it passes
   ▼
the student asks any AI ── pastes the reply back ── placeholders filled in on the page only
```

`Code/tests/test_safe_ai.py` checks the fictional sample letter end to end, the greetings and
titles, organisations that are not people, student-added words, stable numbering, and the
round trip back. The approach comes from the author's
[BriefSafe](https://github.com/Jeeson-Kurian/BreifSafe) project, rebuilt here in Python.

## Study planner: what do I still need?

```
transcript (pasted or uploaded, never stored)
   │
   ├─► personal data found by rules: name, student number, birth date, address, e-mail,
   │   phone, IBAN; removed values are highlighted for the student, never sent
   ├─► course lines parsed (title, credits; grades and dates dropped; failed courses not counted)
   ├─► title match against the curriculum's course list (deterministic)
   ├─► [AI] only unmatched courses, as "title (credits)": which subject do they count toward?
   │        send check first: blocked if any removed value or personal-data pattern remains;
   │        answers outside the programme's subjects are rejected
   ▼
credits per subject, computed in code ── each requirement opens its curriculum page, highlighted
the student can change every assignment; totals recompute without any model call
```

Requirements live in `data/<programme>/requirements.json` for all four programmes. A test checks
every quote against its PDF page, every credit number against its quote, and that the subjects
add up to the programme total (120 ECTS, or 180 for the bachelor). Writing them turned up an
inconsistency in the German Worlds of English curriculum: the binding table (§ 8) gives the
Research Colloquium 4 ECTS and Thesis Writing 6, the recommended plan in the appendix the reverse.
The planner follows § 8. It is a planning aid, not an official audit: recognition and
elective rules are the Programme Director's decision.

## Runs without OpenAI: local open-model evaluation (30 Nov 2026)

The same app, unchanged except for one URL and the model names, answered every question with
**open models running on the CI machine itself**: `qwen2.5:7b-instruct` answered,
`llama3.1:8b` checked the answers, and embeddings came from `nomic-embed-text`. This was a
4-CPU runner with no GPU, no API key and **$0** model cost, and no question left the machine
([workflow](.github/workflows/local-llm-eval.yml), [held-out report](eval/local/held_out/LLM_RESULTS.md),
[development report](eval/local/development/LLM_RESULTS.md)).

| Set | Measure | OpenAI (gpt-4o-mini + gpt-4.1-mini, run 5) | Local open models, 7–8B, CPU |
|---|---|---|---|
| Development (45 + 8) | Correct fact on the right page | 93% | 71% |
| | Unanswerable questions correctly refused | 100% | 100% |
| | Answers shown as *checked twice* that were right | 98% | 94% |
| Held-out (20 + 6) | Correct, strict / model-graded | 50% / 80% | 45% / 55% |
| | Near-miss questions correctly refused | 100% | 100% |
| | Answerable questions wrongly refused | 10% | 25% |
| Compare mode | Programme answers correct | 9 / 9 | 8 / 9 |

What this shows:
- **The safety properties hold with small open models.** Every out-of-scope question was
  refused, and 94% of the answers labelled *checked twice* were right.
- **Small models answer fewer questions.** They refuse more often, especially for Italian or
  cross-lingual wording. One Italian answer passed both checks with a wrong number
  (27 instead of 25 ECTS).
- **Larger open models should close the gap, but this has not been measured yet.** A
  university GPU can serve 24–70B models with second-level latency. The next step is the same
  workflow on GPU hardware.

## Results

All numbers come from scripts in this repository; every run is reproducible.

**Two question sets.** The *development set* (53 questions) was used while building, so its
numbers are optimistic. The *held-out set* (26 questions: paraphrases, questions in Italian,
German, Spanish and French, near-miss unanswerable questions) was **frozen in a commit before any
system ran on it**; its questions and labels were never changed (but fixes were made after seeing its misses, see below). Both were drafted with an AI assistant from the
curriculum pages; labels are machine-checked against the expected page.

**Free mode, offline** (`python scripts/evaluate.py`):

| Set | Expected page in top 4 | False abstention | Correct abstention |
|---|---|---|---|
| Development (45 + 8) | 97.8% | 0.0% | 100% |
| Held-out (20 + 6) | **35.0%** | **65.0%** | 83.3% |

The gap is the honest headline: keyword search plus a hand-written glossary was tuned to the
development questions and fails on fresh wording and on every non-English question (0 of 8). This is the problem the
AI steps are built to solve.

**AI mode, live** (`python scripts/evaluate_llm.py`, run 9 on 5 Dec 2026, 0 provider errors,
≈ $0.09 for everything below; full report: [`eval/LLM_RESULTS.md`](eval/LLM_RESULTS.md)):

| Held-out set (20 answerable + 6 not) | Free mode | **AI mode, run 9** | AI mode, run 5 (16 Nov) |
|---|---|---|---|
| Correct fact on the right page, strict keyword | 10% | **60%** | 50% |
| … in any language (model-graded, translations count) | 10% | **90%** | 80% |
| Answerable questions wrongly refused | 65% | **10%** | 10% |
| Unanswerable questions correctly refused | 83% | **100%** | 100% |
| Answers labelled *checked twice* that were right, strict keyword | – | **12 of 16 (75%)** | 9 of 13 (69%) |
| … right, model-graded (translations count) | – | **16 of 16** | 12 of 13 |

The two held-out answers fixed since run 5: the Italian Informatics thesis question ("30" from
the semester plan, now "25" from the rule on page 14, after the table-only wider look) and the
French bachelor total ("122" required subjects, now "180").

On the development set AI mode gets 91% right on the right page (free 73%), refuses all 8
unanswerable questions, and **all 41** of its *checked twice* answers are right (run 5: 42 of 43).
Strictly that is 2 points below run 5 (93%): `in-01` is now refused (before, it was *wrong*: 22
instead of 34), and two Business answers state the right fact but cite another page that also
states it (`bu-05`, `bu-11`). The supplementary-subject answer (`in-08`) is now right: 18 ECTS,
page 13. Down-ranking table passages also moved one development
question's page out of the free-mode top 4 (`bu-05`; Hit@4 stays 97.8% because another question
gained it, see [`eval/RESULTS.md`](eval/RESULTS.md)).

**Planted errors.** 53 correct AI answers were corrupted on purpose and re-checked:

| Corruption | Caught |
|---|---|
| A number changed (e.g. 23 → 28 ECTS) | 31 / 31 |
| The answer to a different question | 47 / 48 |
| An invented extra rule | 53 / 53 |
| *Untouched* correct answers wrongly flagged | 0 / 53 (52 shown as checked twice) |

Honest note: the deterministic word & number check alone already catches most of these
planted errors (96–100%). The second reader's distinct value is judging *meaning across
languages* and *whether the question was answered*, which word overlap cannot do.

**Compare mode:** 9 of 9 programme answers correct on three questions whose answer differs by
programme (thesis credits, English level, open electives).

**The road there is kept** in [`eval/live_runs/`](eval/live_runs/): five runs on 16 Nov and four
on 5 Dec. Run 1 (first contact with the held-out set) scored 40% strict; every fix after it
(answer language, German word forms, gate, no arithmetic, the table work) was made **after
seeing held-out misses**, so the held-out numbers above are no longer blind. Run 7 is kept
although it changed nothing: a stricter prompt for the page-image reader still confirmed the
semester-plan row, which is why run 8 changed the search instead. The student check is the
next independent test.

**Remaining failures (shown, not hidden):**
- *Tables.* The page-image reader confirms what a table row says, not whether the row is
  the rule. That is why an answer resting on table rows alone now gets a running-text-only
  look, and is never labelled *checked twice* without one. In run 8 the supplementary subject
  was answered "12" from one semester of the plan; in run 9 it is 18 from page 13. The
  required-subjects question that used to get "22" (a subtotal) is now refused instead of
  answered wrongly.
- *Two German-curriculum questions are still refused* ("how long is the programme planned to
  take", "how much time should the thesis topic allow"): their wording never reaches
  *Studiendauer* or *sechs Monaten*.
- **The former known failure is fixed in AI mode:** *"How many words must the master's thesis
  have?"* on the German curriculum is now answered "at least 30,000 words", checked twice, with
  the sentence highlighted on page 10. In free mode it still fails.

## Run it

```bash
python -m pip install -r requirements.txt
streamlit run streamlit_app.py                 # free mode, no key needed
OPENAI_API_KEY=sk-... streamlit run streamlit_app.py   # AI mode
```

API: `uvicorn Code.main:app` → `POST /ask`, `POST /compare`, `GET /page` (PNG with highlight),
`GET /stats`, `GET /health`.

Tests and evaluation: `python -m pytest Code/tests -q` (offline, includes Streamlit UI tests)
and `python scripts/evaluate.py`. CI runs both and builds both Docker images.

**Deploy the public demo** (Hugging Face Space, free): add the GitHub secret `HF_TOKEN` (write
token) and the variable `HF_SPACE` (`name/course-compass`), then run the *Deploy public demo to
Hugging Face* workflow. It copies `OPENAI_API_KEY` into the Space as a secret.

## Limitations

- **Four curricula, one university, ~60 pages.** No OCR; tables extract imperfectly.
  Curricula change; the English versions say they are not legally binding.
- **The second reader is a model too** and can be wrong. Looking at the page image, it
  confirms what a table row says but can still miss that the row is a semester figure.
  The planted-error test measures catch and false-alarm rates on this data; it is not proof.
- **Tables** were the main source of wrong "checked" answers; run 9 has none, but the table
  detector is a heuristic tuned on these four curricula, and the sets are small.
- **The planner** parses transcripts line by line (each course needs a
  credit value), and its redaction rules are a screen tuned to transcripts, not a guarantee:
  the send check is the last line. The model's subject choices are suggestions the student can
  change. Not an official audit; nothing is stored.
- **Question sets are AI-drafted**, not written by students. A small student check
  ([`docs/student_testing/`](docs/student_testing/)) is the next step; its results will be
  reported as they are.
- Keyword search is the gate: a question that shares no words (and no translated terms) with
  the right page is refused rather than guessed.
- Questions and excerpts go to OpenAI. No authentication on the API; the public demo relies on
  spending caps. Prompt-injection resistance has not been independently tested.

## Engineering contributions

**Service architecture.** Jeeson Kurian’s prototype commits changed the Kubernetes service from `NodePort` to `LoadBalancer` and the deployment from a node-local image to one pulled from Docker Hub. This addressed a concrete deployment dependency: a new cluster node needed a way to obtain the application image. These commits document the manifests. The measured rollout and rollback exercise below ran in local Docker on a CI runner. [Service change](https://github.com/Jeeson-Kurian/university-rag-chatbot/commit/2ed71cf8deaac741d47ef3b2e466f60101581afb) · [Image change](https://github.com/Jeeson-Kurian/university-rag-chatbot/commit/6dd6fcbcfb27b8ef7c4810f6d071083838400ea4)

**Retrieval and application code.** A student needs to verify a curriculum answer down to the page. The v3 implementation retrieves within the selected programme, keeps page references and checks evidence coverage before calling a model. This makes abstention cheap and inspectable, at the cost of missing questions that use unfamiliar wording. Claude provided substantial implementation assistance on the retrieval redesign. [Engineering notes](docs/COURSE_COMPASS_ENGINEERING.md) · [Retrieval implementation and tests](https://github.com/Jeeson-Kurian/university-rag-chatbot/commit/28829d12)

**Evaluation and operations.** Retrieval, answer correctness and serving latency have separate tests. Finding the right page still allows an answer to quote the wrong row of a curriculum table. The v4 evaluation records that failure. For the offline service, Codex implemented the load client and Docker rollback rehearsal. CI exercised the same curriculum query before rollout, on the candidate and after restoring the previous image. [v4 evaluation](https://github.com/Jeeson-Kurian/university-rag-chatbot/blob/01417605c95922b5a1cb9ffd676c77663425d5a9/README.md#results) · [Serving benchmark](docs/OFFLINE_SERVING_BENCHMARK.md)

## Prior work and what was built during AI OpenBuild (5 Nov – 10 Dec 2026) and SLAY HACKS (7 Nov – 7 Dec 2026)

**Before the event (May 2026):** a LangChain + OpenAI RetrievalQA prototype with FastAPI, a
pickled FAISS index, the curriculum files, Docker, Kubernetes manifests (now in
`deploy/kubernetes/`) and CI. Kept in `legacy/` for disclosure, not used.

**During the event (from 11 Nov 2026)**, built with substantial help from AI coding assistants
(Claude; ChatGPT/Codex for verification), as disclosed in the commit history:
v3 (11–13 Nov) replaced LangChain with the page-cited BM25 engine, evidence gate, glossary,
lexical grounding check, Streamlit UI and the 53-question evaluation; v4 (from 16 Nov) added
AI question understanding, the second reader with a wider second look, compare mode, the
highlighted-page evidence viewer, the redesigned UI, budget controls, the frozen held-out set,
the planted-error evaluation, and the Hugging Face deployment. On 30 Nov the local open-model
evaluation was added. v5 (5 Dec) added the table-aware answers (detection, ranking, page-image
re-read, table-only wider look), the study planner with local redaction and send check, the
requirements files, the first-screen redesign, deterministic free mode, and live runs 6–8.

All of v3, v4 and v5 falls inside the SLAY HACKS development period (from 7 Nov 2026).
The planner's privacy approach is adapted from the author's own BriefSafe project
(#BuildHybridAI 2026), re-implemented here in Python; no BriefSafe code is copied.

## Repository map

Running or maintaining it (curricula updates, local/GPU models, deployment): **[MAINTENANCE.md](MAINTENANCE.md)**.

| Path | Contents |
|---|---|
| `Code/course_core.py` | Engine: ingestion, search, gate, answers, second look, compare, budget |
| `Code/ai_steps.py` | The model prompts and defensive parsing of their JSON output |
| `Code/grounding.py` | Deterministic word & number check |
| `Code/page_view.py` | Renders a cited PDF page with the evidence highlighted |
| `Code/planner.py` · `Code/privacy.py` · `Code/safe_ai.py` | Study planner · personal-data removal, placeholders, send check · safe copy for any AI |
| `data/<programme>/requirements.json` | The planner's subjects and credits, each quoted from its page |
| `Code/main.py` | FastAPI service |
| `streamlit_app.py` | Student UI: Ask · Plan my studies · Use any AI safely · Compare · How it works |
| `eval/` | Development and held-out sets, results, student check |
| `scripts/` | Offline and live evaluation, screenshot capture, student summary |
| `deploy/` | Hugging Face Space, legacy Kubernetes |

Curriculum documents © University of Klagenfurt, included for demonstration.
