# Summary quality evaluation

This folder records how well the structured paper summaries match the papers. Each summary has 8 fields: research problem, contribution, methodology, datasets, experimental setup, results, limitations and future work. It covers the 164 papers in the collection.

## Files

| file | contents |
|---|---|
| `audit_before_after.csv` | Automatic audit of all 164 summaries, one row per field, with each column before and after the rebuild |
| `grading_20_papers.csv` | Manual grade of every field of 20 papers (160 rows), round 1 and final, with the grader's note for the final grade |
| `grading_totals.csv` | Grade counts per field for round 1 and the final round |

## How it was done

**1. Automatic audit (all papers).** A script read every stored summary and counted the following per field:
- `not_found`: the field says "Not found in the paper."
- `not_found_but_stated`: the abstract, introduction or conclusion has an own-work sentence for that field even though the field says "Not found". The check uses cue words such as "we used", "only tested on" and "in future".
- `flagged`: marked "check" because a fallback source was used.
- bad patterns:
  - `structure`: announcements such as "In this section…" or "The rest of the paper…".
  - `results_in_methodology`: results sentences inside methodology.
  - `background`: textbook definitions in methodology, setup or contribution.
  - `citations`: sentences that are mostly citations.
  - `mid_thought`: sentences that start mid-thought ("This…", "The latter…").
  - `table_or_reference`: table text or reference-list text.
- `any_bad`: the field has at least one of the bad patterns.

Survey fields marked "Not applicable (survey)" are not counted. That is why `n` is lower for methodology, datasets, setup and results.

The table rows are pattern matches, so a few hits are false alarms. Most remaining `table_or_reference` hits are formulas like "k = 12" or "AUC= 0.985". The 6 remaining `citations` hits in research problem are gap statements that cite examples, which are allowed on purpose.

**2. Fixes.** Each field now uses a fixed fallback order, and every fallback pick is flagged "check" with the reason. The bad patterns above are dropped from every field.

| field | fallback order |
|---|---|
| methodology | methodology section → abstract on the proposed method → introduction contributions → the method named in the title |
| experimental setup | experiment sections → any sentence with tools, splits or parameters |
| results | results/evaluation sections → numbers in the abstract → numbers in the conclusion → tables |
| limitations | limitation section → conclusion sentences about the paper's own work → "Not found" |
| future work | future-work section → conclusion sentences ("in future", "we plan", "further … is required") |
| contribution, research problem | abstract and introduction; the research problem prefers stated gaps in existing work |

All summaries were rebuilt with passages and metadata unchanged, checked by hashing both tables before and after.

**3. Manual grading (20 papers).** The 20 papers were picked at random, spanning 2016–2026, with both experimental papers and surveys. For each paper, a grader compared every field with the full PDF text and gave one grade: correct, partly, wrong, wrongly "Not found", correctly "Not found", or not applicable (survey).
- Round 1 graded the summaries before the fixes.
- Patterns that caused several wrong grades were then fixed and the summaries rebuilt.
- In the final round, all 20 papers were graded again, and fields that changed after later fixes were graded once more.
- paper_075 is a SoK that runs its own experiments, but it was typed `survey`. It was changed to `experimental` in `data/manifest.csv`, and its four affected fields were graded again.
- Graders were AI subagents working from the extracted PDF text, not human experts. For 4 fields in the last re-grade, the grade was based on the summary alone, without checking the PDF.

## Final numbers

Automatic audit, before → after (164 papers):

| field | not found | not found but stated | any bad pattern |
|---|---|---|---|
| research problem | 0 → 0 | 0 → 0 | 7 → 6 |
| contribution | 3 → 2 | 2 → 1 | 28 → 0 |
| methodology | 1 → 0 | 0 → 0 | 36 → 6 |
| datasets | 16 → 16 | 0 → 0 | 1 → 1 |
| experimental setup | 17 → 12 | 5 → 1 | 77 → 7 |
| results | 10 → 7 | 0 → 0 | 26 → 9 |
| limitations | 81 → 56 | 0 → 0 | 15 → 2 |
| future work | 39 → 33 | 4 → 1 | 6 → 2 |

Manual grading, 20 papers × 8 fields = 160 grades, round 1 → final:

| grade | round 1 | final |
|---|---|---|
| correct | 47 | 67 |
| partly | 65 | 60 |
| wrong | 23 | 11 |
| wrongly "Not found" | 8 | 4 |
| correctly "Not found" | 9 | 10 |
| not applicable (survey) | 8 | 8 |

## Known weak spots

- **Mislabelled sections in the PDF text.** Setup pages labelled "Related Work" (paper_077) and results pages labelled "Methodology" (paper_160) put sentences in the wrong field.
- **Future work without cue words.** Plans stated without "in future" or "we plan" are missed (paper_125, paper_141).
- **Research problem.** When a paper never states a gap in plain words, background can still be picked (paper_023, paper_048, paper_112, paper_141).
- **Experimental setup.** It is usually only partly complete: the split and tools are found, but optimizer, epochs and other hyperparameters are often missed.
- **Datasets of a SoK.** Datasets named only in its tables and appendix are not picked up (paper_075).
- **Limitations.** 56 papers have none. The audit found no own-work limitation sentences in their abstract, introduction or conclusion.
