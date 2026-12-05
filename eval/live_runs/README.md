# Live run history (16 Nov and 5 Dec 2026)

Every live AI run is kept, including the ones that exposed bugs. The held-out set was frozen
before run 1; the fixes after runs 1 and 2 were made **after seeing held-out misses**, so the
held-out numbers of runs 2 and 3 are no longer fully blind. Run 1 is the first-contact result.

| Run | Source commit | What changed before it | Held-out, AI, correct on right page (strict / any language) |
|---|---|---|---|
| 1 | 3b64904 | first run with a working key | 40% / not measured |
| 2 | cfe3377 | answer language made explicit; German inflections for model terms; graded column | 50% / 80% |
| 3 | b999549 | AI-mode gate considers the top four passages; function words damped in ranking | 50% / 80% |
| 4 | 8afe8d8 | second reader decides meaning across languages (numbers/citations stay strict); compare contrast only from double-checked answers | 45% / 75% |
| 5 | 9f21d89 | answer prompt forbids sums and unrequested totals | 50% / 80% |
| 6 | ee50cac | table-aware answers: passages flattened from PDF tables are marked and ranked below running text; cited table pages re-read from the page image | 55% / 85% |
| 7 | a575963 | table re-read prompt: a semester figure, subtotal or bundled row does not answer a question about one item | 55% / 85% (unchanged: the reader still confirmed the semester-plan row) |
| 8 | daffdb3 | an answer resting only on table pages gets one wider search; running text replaces it when found | 60% / 90% |
| 9 | 591c9f1 | that wider look reads running text only; a table row nothing in running text confirms is never *checked twice* | 60% / 90%; development: the last wrong *checked twice* answer (`in-08`) fixed, 41 of 41 checked answers right (current `../LLM_RESULTS.md`) |

Runs 6–9 were made after the held-out misses of runs 1–5 were known (the Informatics thesis
answered "30" from the semester plan was a documented failure), so they are not blind
either. In run 8 all 16 held-out answers labelled *checked twice* were right (graded); in
run 5 it was 12 of 13. On the development set, two answers changed for the worse between
runs 5 and 8: `in-01` is now refused (it was wrong before: 22 instead of 34) and `bu-11`
now cites another page. Free mode is deterministic since 5 Dec (it varied by one question
with Python's hash seed before).

Earlier, on 13 Nov, the v3 live run failed with `AuthenticationError` for every question
(`docs/submission/archive_v3/`); on 16 Nov the first v4 attempt failed with `expired_secret_key`.
