# Course Compass: maintenance and handover guide

This guide is for whoever runs Course Compass at the University of Klagenfurt: an IT
staff member, a student assistant or a future developer. It assumes basic Linux and
Docker skills and **no Python or AI knowledge**. Routine work (adding or updating
curricula) needs no code changes.

| Task | How often | Time | Section |
|---|---|---|---|
| Replace a changed curriculum PDF | When the Mitteilungsblatt publishes a change | 10 min | [2](#2-update-or-add-curricula-each-semester) |
| Add a new programme | Once per programme | 20 min | [2](#2-update-or-add-curricula-each-semester) |
| Check health and usage | Monthly | 5 min | [6](#6-monitoring) |
| Update Python dependencies | Each semester | 30 min | [8](#8-routine-upkeep) |

---

## 1. What runs where

```
Browser ──► Streamlit UI (port 8501) ──► CourseAssistant (Python, in-process)
                                            │  search + evidence gate: CPU only
                                            └─► any OpenAI-compatible model server
                                                 (OpenAI, Azure, vLLM, Ollama, DHInfra …)
Optional: FastAPI JSON service (port 8000), same engine.
```

* **Documents** are in `data/<ProgrammeId>/` (PDF or TXT). They are indexed in memory
  when the app starts; there is no database.
* **Programmes** are listed in `data/programmes.json`.
* **Without a model server** the app still works in *free mode*. It copies the best
  source sentences and labels them "meaning not checked".
* **With a model server** it runs three small calls per question: understanding the
  question, answering with citations, and a second model checking the answer. Questions
  that the documents don't cover are refused before any model call.

## 2. Update or add curricula (each semester)

**Replace a changed curriculum**

1. Download the new official PDF (Mitteilungsblatt / curriculum page).
2. Put it in the programme's folder, e.g. `data/Informatics/`, and delete the outdated file.
   Each file must be under 6 MB and 150 pages. Scanned PDFs without a text layer can't be
   read, so run OCR on them first (e.g. `ocrmypdf in.pdf out.pdf`).
3. Run the checks (section 4). Then restart or redeploy (section 5).

**Add a programme**

1. Create the folder `data/<Id>/`, using letters, digits, `-` and `_` only (e.g. `data/MathematicsBSc/`).
   Copy the curriculum PDF (and, optionally, `.txt` notes such as an FAQ) into it.
2. Add an entry to `data/programmes.json`:
   ```json
   {"id": "MathematicsBSc", "name": "Technical Mathematics (Bachelor)",
    "short_name": "Mathematics", "examples": ["How many ECTS is the Bachelor's thesis?"]}
   ```
   `examples` are the clickable sample questions in the UI (up to 3, optional).
3. Run the checks (section 4). `test_programmes.py` fails if a folder or an entry is missing.

**Study planner for a programme (optional).** The *Plan my studies* tab appears for every
programme with a `data/<Id>/requirements.json` (see `data/AIandCybersecurity/requirements.json`).
Each subject lists its credits, the curriculum courses that belong to it, and at least one
`evidence` quote copied from a curriculum page. `Code/tests/test_planner.py` checks that every
quote is on its page, that every credit number is in a quote, and that the subjects add up to
the programme total, so a mistyped number fails the checks. When the curriculum changes, update
the quotes and numbers together.

**German-only curricula.** English questions are matched to German pages through two
mechanisms. First, the AI step translates the question's terms. Second, a built-in
English↔German glossary (`_RAW_GLOSSARY` in `Code/text_tools.py`) does the same in free mode.
If a common term is missing from the glossary, add a line in the same format, for example
`"internship": ("praktikum",),`.

## 3. Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | – | Key for the model server. With no key the app runs in free mode. Use any non-empty value for Ollama/vLLM. |
| `API_KEYS` | – | Comma-separated API keys for the HTTP API (`uvicorn Code.main:app`). When set, every endpoint except `/health` needs an `X-API-Key` header (401 otherwise). When unset the API is open and logs a startup warning. |
| `OPENAI_BASE_URL` | OpenAI | URL of an OpenAI-compatible server, e.g. `http://gpu-host:8000/v1` |
| `UNIVERSITY_CHAT_MODEL` | `gpt-4o-mini` | Model that understands questions and writes answers |
| `UNIVERSITY_REVIEW_MODEL` | `gpt-4.1-mini` | Second model that checks answers (ideally a different model family) |
| `UNIVERSITY_FALLBACK_MODEL` | – | Model to try once if the main one fails |
| `UNIVERSITY_EMBEDDING_MODEL` | `text-embedding-3-small` | Optional semantic re-ranking |
| `UNIVERSITY_TIMEOUT_S` | `30` | Timeout per model call. Raise it for slow hardware. |
| `DAILY_BUDGET_USD` | `2` | Daily spending cap for paid APIs (`unlimited` turns it off). With local models the cost is 0. |
| `SESSION_AI_LIMIT` | `25` | AI answers per browser session |
| `UNIVERSITY_DATA_DIR` | `./data` | Document folder, if mounted elsewhere |
| `UNIVERSITY_CACHE_DIR` | `./.cache` | Embedding cache. Safe to delete; it is rebuilt automatically. |
| `UNIVERSITY_API_URL` | – | Makes the UI call the FastAPI service instead of running in-process |
| `UNIVERSITY_TABLE_WEIGHT` | `0.6` | Ranking weight of passages flattened from PDF tables (1 = no preference for running text) |
| `UNIVERSITY_TABLE_CHECK` | `1` | Re-read cited table pages from the page image. Set `0` for models without image input (e.g. small local models) |

### Run on university hardware (no external AI provider)

On a GPU server (recommended: vLLM; a 7–8B model fits on one 24–48 GB GPU):

```bash
vllm serve Qwen/Qwen2.5-7B-Instruct --port 8001 --max-model-len 8192
# second reader from a different family, e.g. on port 8002: meta-llama/Llama-3.1-8B-Instruct
```

Ollama is the simpler option (CPU or GPU):

```bash
OLLAMA_CONTEXT_LENGTH=8192 ollama serve &
ollama pull qwen2.5:7b-instruct && ollama pull llama3.1:8b && ollama pull nomic-embed-text
```

Then start Course Compass with:

```bash
OPENAI_BASE_URL=http://127.0.0.1:11434/v1 OPENAI_API_KEY=local \
UNIVERSITY_CHAT_MODEL=qwen2.5:7b-instruct UNIVERSITY_REVIEW_MODEL=llama3.1:8b \
UNIVERSITY_EMBEDDING_MODEL=nomic-embed-text streamlit run streamlit_app.py
```

The context window must be at least 8,192 tokens. With Ollama's default (smaller) context,
prompts are cut off silently. A managed OpenAI-compatible endpoint, such as DHInfra.at
LLM inference, works the same way: set its URL, key and model names.

## 4. Checks before every release

```bash
python -m pip install -r requirements.txt
python -m pytest Code/tests -q          # offline, about 10 s
python scripts/evaluate.py              # offline retrieval evaluation; fails below the quality floors
```

* **Optional live check**, a few cents with OpenAI or free with local models:
  `python scripts/evaluate_llm.py --quick`.
* **The same checks run automatically** on GitHub for every push (`.github/workflows/ci-cd.yml`).
* **Local open-model evaluation:** `.github/workflows/local-llm-eval.yml`. Run it from the
  Actions tab, or push to the branch `run/local-llm-eval`.

## 5. Deploy

| Target | How |
|---|---|
| Single server | `docker build -t course-compass . && docker run -p 8000:8000 --env-file .env course-compass` (API). For the UI: `streamlit run streamlit_app.py --server.port 8501`, or use the image in `deploy/huggingface/Dockerfile` (port 8501). |
| Kubernetes | `deploy/kubernetes/`. Put the key in the secret `openai-secret`, then `kubectl apply -f deploy/kubernetes/`. |
| Public demo (free) | Streamlit Community Cloud: share.streamlit.io → *Create app* → this repo, branch `main`, file `streamlit_app.py`, Python 3.12; under *Secrets* add `OPENAI_API_KEY = "..."` (or the local-model variables from section 3). It redeploys automatically on every push to `main`. |
| Hugging Face Space | `deploy/huggingface/`, run by hand from the Actions tab; needs a paid Hugging Face plan for Docker Spaces, plus `HF_TOKEN` (secret) and `HF_SPACE` (variable). |

* **Resources:** 1 vCPU and 1–2 GB RAM per instance is enough. Searching takes milliseconds.
* **Rollback:** redeploy the previous image tag. `scripts/rehearse_offline_release.sh`
  shows a tested rollout and rollback.
* **Behind the campus login (recommended for production):** put the app behind the existing
  reverse proxy with Shibboleth/SSO. The app needs no user accounts of its own and stores
  no personal data. Questions are kept only in a short in-memory cache.

## 6. Monitoring

* `GET /health` should return `{"status": "ok"}`.
* `GET /stats` shows the active models and counters: questions refused before any model
  call, cache hits, model calls and tokens used.
* Model errors appear to students as "Answer generation is temporarily unavailable" and
  are counted in `/stats`. Check the model server first.

## 7. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Every answer says "not in the documents" | The PDF has no text layer (run OCR), or the folder name doesn't match `programmes.json` |
| "temporarily unavailable" | The model server is down or the key is wrong. `python scripts/check_provider.py` tests it without printing the key. |
| Answers time out on local hardware | Raise `UNIVERSITY_TIMEOUT_S`, use a smaller model, or check that the GPU is being used |
| Local model answers ignore the excerpts | The context is too short. Set `OLLAMA_CONTEXT_LENGTH=8192` or `--max-model-len 8192`. |
| "Today's AI budget is used up" | `DAILY_BUDGET_USD` was reached. The app continues in free mode until midnight. |
| App fails to start: "Invalid programme id" | Fix the `id` in `data/programmes.json` (letters, digits, `-`, `_`) |

## 8. Routine upkeep

* **Each semester:** update dependencies (`pip install -U -r requirements.txt`), run section
  4, and rebuild the image.
* **When OpenAI retires a model:** change `UNIVERSITY_CHAT_MODEL` / `UNIVERSITY_REVIEW_MODEL`
  and add its price to `PRICES` in `Code/course_core.py`. The price is used only for the
  cost display; unknown models show no cost.
* **Data protection:** curricula are public documents. Questions may contain personal data.
  With local models nothing leaves the university; with a cloud provider, use an EU-hosted
  contract (e.g. the Academic AI / Azure EU tenant) and mention it in the privacy notice.

## 9. Where things are in the code

| File | What it does |
|---|---|
| `data/programmes.json` | List of programmes (the only file most maintainers edit) |
| `Code/course_core.py` | Loading documents, search, evidence gate, answering, caching, budget |
| `Code/ai_steps.py` | The prompts for the AI steps (understand, answer, second reader, table re-read, compare) |
| `Code/grounding.py` | Deterministic check of citations and numbers |
| `Code/text_tools.py` | Tokeniser, stemming, English↔German glossary |
| `Code/page_view.py` | Highlighted PDF page images |
| `Code/planner.py` / `Code/privacy.py` / `Code/safe_ai.py` | Study planner / personal-data removal and send check / safe copy for any AI |
| `data/<Id>/requirements.json` | A programme's subjects and credits for the planner, each quoted from its page |
| `Code/main.py` / `streamlit_app.py` | JSON API / web interface |
| `eval/`, `scripts/` | Question sets, evaluation and benchmark scripts |
