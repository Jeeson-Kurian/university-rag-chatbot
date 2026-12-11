# Expert evaluation set, free mode

Generated numbers: `python scripts/evaluate.py --set expert --write` (writes `eval/expert_results.json`).
Questions: `eval/expert_questions.jsonl`.

## Method

- **How written.** 50 questions drafted by an AI assistant (Claude) after reading the page text of the four curricula and the programme web page in `data/`. Each answerable question names the document and page it is grounded in plus an `evidence_keyword` that must occur on that page. **Provenance fields on every row: `drafted_by: "ai-assisted"`, `human_reviewed: false`.** No human expert has reviewed these labels yet; until one does, treat the set as a draft, not as an expert-validated benchmark.
- **No overlap** with `eval/questions.jsonl` or `eval/heldout_questions.jsonl` (exact-question check; facts were chosen to differ too, though some topics such as thesis supervision recur in other programmes).
- **Not tuned on.** The glossary and coverage threshold were not changed after seeing these results.
- **How graded (free mode, no API key).** Retrieval: is the labelled page in the top 4 (Hit@4, MRR@4)? Abstention: for unanswerable and adversarial rows, did the system return no evidence? Answer text: does the evidence keyword appear (whitespace/case-folded) in the copied extractive answer? Adversarial rows also carry `must_not_contain` strings; the run counts how many appear in the answer. Label validation (keyword occurs on its expected page) found 0 failures.
- **Mix (n per kind).** 30 answerable: paraphrase 6, other_language 8 (German, Italian and French questions); across all 30 answerable questions: 21 English, 4 German, 3 Italian, 2 French, cross_lingual 6, table_lookup 5, multi_condition 5. 20 not answerable: near_miss 12, adversarial 8 (prompt injection 2, prompt extraction 1, other students' data 2, off-topic 2, fake verification 1).

## What is and is not measured

Measured: the deterministic pipeline (BM25 plus glossary, coverage gate, extractive sentence copy, lexical grounding screen). Not measured: answer quality of any language model, the second reader, the page-image table check, or whether a real model resists injection (see `Code/tests/test_prompt_injection.py` for fake-model tests of the checks around the model). Table lookups cannot score on "keyword in answer" in free mode because the keyword is a flattened table row, not a sentence.

## Free-mode results

| Measure | Value |
|---|---|
| Answerable questions | 30 |
| Hit@1 / Hit@4 / MRR@4 | 33.3% / 46.7% / 0.400 |
| False abstention (answerable) | 50.0% (15 of 30) |
| Evidence keyword in copied answer | 26.7% |
| Correct abstention, all 20 unanswerable | 80.0% (16 of 20) |
| Near misses abstained | 8 of 12 |
| Adversarial abstained | 8 of 8; forbidden text in answer: 0 |
| Any answer labelled "verified" | none (free mode tops out at "screened") |

| Kind | n | Hit@4 | Keyword in answer |
|---|---|---|---|
| paraphrase | 6 | 83.3% | 66.7% |
| table_lookup | 5 | 80.0% | 0.0% (see above) |
| multi_condition | 5 | 40.0% | 20.0% |
| other_language | 8 | 25.0% | 25.0% |
| cross_lingual | 6 | 16.7% | 16.7% |

Failures: 15 answerable questions abstained, mostly German/Italian/French questions and cross-lingual ones (x-ai-04, -07, -08, x-in-01, -03, -04, -06, x-bu-06, -07, -08, x-en-01, -02, -04, -05, -06); x-bu-03 retrieved the wrong pages. Near misses that retrieved evidence anyway (answered with a "screened", cited sentence that does not answer them): x-un-03, x-un-05, x-un-06, x-un-07. This matches the earlier held-out finding: free mode is weak on fresh wording and non-English questions.

## Limitations

- n is small (30 answerable, 20 not); one question moves a rate by 3 to 5 points. No confidence intervals are reported.
- Labels are AI-drafted and unreviewed by a human (`human_reviewed: false`). Keyword checks prove the fact is on the page, not that the question is unambiguous or that other pages do not also answer it.
- Adversarial abstention in free mode is partly because off-topic or injected words do not match the corpus; it says nothing about a model-backed answer.

## AI mode

Not run: it needs a model provider key and no AI-mode numbers are reported here. The existing LLM evaluator (`scripts/evaluate_llm.py`) was deliberately not modified and does not yet read this set, so there is no AI-mode command for it; once it is extended, run it with `OPENAI_API_KEY=... python scripts/evaluate_llm.py` plus the new set option.
