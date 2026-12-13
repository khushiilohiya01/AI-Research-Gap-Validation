# LLM summary experiment

Summaries written by the local LLM (qwen3.5:4b, through the existing `OllamaClient`), compared with the current rule-based summaries on the same 20 papers that were graded before (see `README.md`). The rule-based summaries were not changed. The app was not changed. The LLM summaries are in `llm_summaries.json` and were not saved to the database.

## Method

- Four LLM calls per paper, each with its own passages (chatbot passage selection, by section, abstract first where asked):
  (a) research problem and contribution: Abstract, Introduction;
  (b) methodology, datasets and experimental setup: Methodology, Dataset, Experiments;
  (c) results: Results;
  (d) limitations and future work: Limitations, Conclusion, Discussion, Future Scope/Work.
- Each field must cite pages as `[p. N]`, use only the passages, and say "Not found in the paper." when they lack the answer.
- Checks as in the chatbot: cited pages must be among the sent passages, and numbers and dataset names must appear in the cited passages. One retry; a field that still fails is flagged `check`.
- Result: 8 fields flagged `check` (paper_022 1, paper_023 3, paper_078 2, paper_125 1, paper_181 1). They are graded like all other fields.
- Grading: the same rubric as the rule-based grading. Graders were AI subagents working from the extracted PDF text, as before. The LLM grades were made blind: each item had an opaque ID and no method label, and the key stayed out of the graders' reach. Survey papers' four fields (methodology, datasets, experimental setup, results) are N/A by rule and were not graded (8 fields, both methods).

## Results: all 160 fields (20 papers x 8)

| grade | rule-based | LLM |
|---|---|---|
| correct | 67 | 80 |
| partly | 60 | 7 |
| wrong | 11 | 19 |
| wrongly "Not found" | 4 | 33 |
| correctly "Not found" | 10 | 13 |
| not applicable (survey) | 8 | 8 |

## Results by field type

| field | rule correct / partly / wrong / wrongly NF / correctly NF | LLM correct / partly / wrong / wrongly NF / correctly NF |
|---|---|---|
| research problem | 9 / 7 / 4 / 0 / 0 | 15 / 0 / 3 / 2 / 0 |
| contribution | 15 / 5 / 0 / 0 / 0 | 14 / 0 / 4 / 2 / 0 |
| methodology | 5 / 12 / 1 / 0 / 0 (2 N/A) | 10 / 2 / 3 / 3 / 0 (2 N/A) |
| datasets | 11 / 3 / 1 / 0 / 3 (2 N/A) | 7 / 3 / 3 / 2 / 3 (2 N/A) |
| experimental setup | 3 / 12 / 1 / 1 / 1 (2 N/A) | 4 / 1 / 2 / 10 / 1 (2 N/A) |
| results | 6 / 11 / 0 / 0 / 1 (2 N/A) | 6 / 1 / 3 / 7 / 1 (2 N/A) |
| limitations | 6 / 5 / 4 / 1 / 4 | 7 / 0 / 0 / 6 / 7 |
| future work | 12 / 5 / 0 / 2 / 1 | 17 / 0 / 1 / 1 / 1 |

## Time per paper

- LLM: 190 s to 554 s per paper, mean 293 s (4 calls; about 2 to 5 minutes per paper). Total for 20 papers: about 98 minutes.
- Rule-based: not timed in this run (deterministic build, no model calls).

## Which method is better for which fields

- **LLM better:** research problem (15 vs 9 correct), methodology (10 vs 5 correct, and far fewer "partly"), future work (17 vs 12 correct), limitations (no wrong answers; 14 correct or correctly "not found" vs 10 for rule-based, though it misses 6 limitations as "not found").
- **Rule-based better:** results (no wrongly "not found" answers; 6 correct and 11 partly, vs 7 wrongly "not found" for the LLM), experimental setup (3 correct / 12 partly with no wrongly "not found" answers, vs 10 wrongly "not found" for the LLM), datasets (11 correct and 1 wrong, vs 3 wrong and 2 wrongly "not found" for the LLM).
- **About even:** contribution. The rule-based summary is more often right (15 correct, 0 wrong); the LLM has 14 correct but 4 wrong and 2 wrongly "not found".

## Why the LLM failed

Grader notes show two causes:
1. **Numbers in tables not in the passages.** Results claims were often "Table 1 reports ..." or "Table II reports ..." and the LLM said "Not found in the paper.". The results passage selection does not include table text.
2. **Setup in sections not sent.** Setup details (split, Colab, five-fold CV, hardware) were often in sections that the setup call did not select, so the LLM said "Not found in the paper.".
3. Wrong numbers or pages: a few fields cited the wrong page, or used a training-set count for the test set, or reported a figure from the wrong metric (for example a prediction time as a false alarm rate).

## Caveats

- 20 papers, one model, one prompt set. Results are indicative.
- The rule-based grades were made in an earlier round by different AI graders. The LLM grades were made in this round by new AI graders. Grader variation is not measured.
- The LLM grades use "partly" rarely (7 vs 60). Graders may have been stricter about "partly" in the LLM round, or the LLM text may be more binary. This shift makes the rule-based vs LLM comparison less direct for the "partly" column.
- Blinding was partial. The graders did not see the method, but the two methods differ in style, so they could still tell some apart.

## Files

- `llm_summary_experiment.py`: the pipeline (reads the app's database and passage index, does not write to it).
- `llm_summaries.json`: the 20 LLM summaries with fields, flags, cited and sent pages, and timings.
- `llm_grades_20_papers.csv`: all 160 fields with the rule-based grade, the LLM grade, and the grader note.

## Fair re-grade (one blind round, 320 fields)

The first comparison above graded the rule-based fields in an earlier round, with different graders and a different calibration. It is superseded by this section. In this round, all 320 fields (20 papers x 8 fields x 2 methods) were shuffled into one list with the method hidden, and graded in one round with the same rubric (16 survey N/A fields set by rule, 304 graded). Grader groups were split by paper (5 papers each), so the method was hidden within each group too. Grades are in `fair_grades_320.csv`.

Hybrid A: use the LLM field, unless the LLM said "Not found in the paper." or the field is flagged "check" (then the rule-based field). Uses LLM text for 103 fields, rule-based for 57.
Hybrid B: per field type, the method with the higher score in this re-grade (score = correct + correctly not found + 0.5 partly - wrong - wrongly not found). Chosen: rule-based for seven field types, LLM for future work. Hybrid B is selected on the same grades it is scored on, so its numbers are optimistic.

### Overall (160 graded + 8 N/A per method, 20 papers)

| grade | rule-based | LLM | Hybrid A | Hybrid B |
|---|---|---|---|---|
| correct | 102 | 86 | 107 | 104 |
| partly | 29 | 5 | 21 | 28 |
| wrong | 8 | 15 | 13 | 8 |
| wrongly "Not found" | 3 | 34 | 1 | 2 |
| correctly "Not found" | 10 | 12 | 10 | 10 |
| N/A (survey) | 8 | 8 | 8 | 8 |

### Per field type (correct / partly / wrong / wrongly NF / correctly NF)

| field | rule-based | LLM | Hybrid A | Hybrid B |
|---|---|---|---|---|
| research problem | 19 / 1 / 0 / 0 / 0 | 17 / 0 / 1 / 2 / 0 | 19 / 1 / 0 / 0 / 0 | 19 / 1 / 0 / 0 / 0 |
| contribution | 19 / 1 / 0 / 0 / 0 | 16 / 0 / 2 / 2 / 0 | 18 / 1 / 1 / 0 / 0 | 19 / 1 / 0 / 0 / 0 |
| methodology (2 N/A) | 16 / 2 / 0 / 0 / 0 | 14 / 0 / 1 / 3 / 0 | 17 / 0 / 1 / 0 / 0 | 16 / 2 / 0 / 0 / 0 |
| datasets (2 N/A) | 7 / 7 / 1 / 0 / 3 | 7 / 1 / 5 / 2 / 3 | 8 / 2 / 5 / 0 / 3 | 7 / 7 / 1 / 0 / 3 |
| experimental setup (2 N/A) | 10 / 6 / 1 / 0 / 1 | 3 / 2 / 2 / 10 / 1 | 9 / 7 / 1 / 0 / 1 | 10 / 6 / 1 / 0 / 1 |
| results (2 N/A) | 7 / 6 / 4 / 0 / 1 | 6 / 1 / 3 / 7 / 1 | 8 / 5 / 3 / 1 / 1 | 7 / 6 / 4 / 0 / 1 |
| limitations | 8 / 5 / 2 / 1 / 4 | 5 / 1 / 1 / 7 / 6 | 9 / 5 / 2 / 0 / 4 | 8 / 5 / 2 / 1 / 4 |
| future work | 16 / 1 / 0 / 2 / 1 | 18 / 0 / 0 / 1 / 1 | 19 / 0 / 0 / 0 / 1 | 18 / 0 / 0 / 1 / 1 |

### Time to generate LLM summaries for 164 papers

Per-paper LLM time from the 20-paper run: about 293 s for all four calls (mean per call: a 85 s, b 103 s, c 61 s, d 44 s).
- LLM for all fields (Hybrid A, or the LLM alone): about 293 s x 164 = 13.4 hours. This is an overnight run at the upper end.
- Hybrid B only needs call d (future work): about 44 s x 164 = 2.0 hours.
- The rule-based build needs no model and runs in seconds.

### Recommendation

Keep the rule-based summaries.

- The fair re-grade reverses the first comparison: rule-based has more correct fields than the LLM (102 vs 86), and the LLM has far more "wrongly not found" (34 vs 3) and more wrong (15 vs 8).
- Hybrid A gains 5 correct, but it also adds 5 wrong fields and loses 8 partly-correct ones. That is a trade of partly for wrong, not a clear improvement. It also needs 13.4 hours of LLM work per run.
- Hybrid B is 2 correct fields above rule-based, all from future work (18 vs 16 correct). On 20 papers that is within noise, and the selection is optimistic. It adds a model dependency and about 2 hours per run for a tiny gain.

If the team wants an LLM for future work later, test it on a larger sample first.

### Grader calibration changed between rounds

Rule-based grades moved from 67 correct and 60 partly in the first round to 102 correct and 29 partly in this round. The grading pass changes the picture, so single-round comparisons across grading rounds are not reliable. The fair re-grade is the only comparison here where both methods were graded in the same round.
