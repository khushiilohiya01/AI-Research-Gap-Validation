# Search evaluation notes

## A design fix was made after seeing the first results

The first run (`results_before_fix.csv`) showed that the current search ranked papers well but
often listed only 1–4 papers, because the 0.40 score cutoff did two jobs at once: it decided
whether a query is on-topic **and** it hid every paper below 0.40, including relevant ones.

The fix, made after seeing those numbers, splits the two jobs:

- **Rejection:** a query is rejected only if its *best* paper scores below `SEARCH_MIN_SCORE` (0.40).
  This gives exactly the same accept/reject decision as before (checked on all 55 queries).
- **Showing results:** an accepted query shows **every** paper at or above 0.40 (strong matches).
  If there are fewer than `SEARCH_MAX_RESULTS` (20), the list is filled up to 20 with the next-best
  papers, marked "Lower match". Broad queries with more than 20 strong matches show all of them
  (e.g. 39 for "IoT intrusion detection with deep learning").

The queries and the other systems were not changed. Because the fix was chosen after looking at
the results, the "after" numbers are somewhat optimistic; a new set of queries would give a
fairer test.

## Extra labels after the fix

The fixed search put 40 never-labelled papers into its top 10 (the original labels were pooled
from the first run). They were labelled the same way before the final run: 24 topic/method/dataset
pairs by a blind judge who saw only the labelling guide and each paper's title, keywords and
abstract (result: 1 × label 2, 3 × label 1, 20 × label 0), and 16 title-query pairs by the
title rule (not the requested paper → 0). `labels.csv` now has 1,132 labels, and no IDS query
has an unlabelled paper in the current search's or BM25's top 10 (baseline-v1 has one, in a
title query, where it would be 0 by the rule).

## Final numbers (40 IDS queries, 15 off-topic)

| | P@5 | P@10 | R@10 | nDCG@10 | MRR | Off-topic rejected | IDS wrongly rejected |
|---|---|---|---|---|---|---|---|
| Current, before fix (`results_before_fix.csv`) | 0.58 | 0.40 | 0.77 | 0.83 | 1.00 | 14/15 | 0/40 |
| **Current, after fix (`results.csv`)** | **0.65** | **0.47** | **0.87** | **0.93** | 1.00 | 14/15 | 0/40 |
| Plain BM25 | 0.65 | 0.45 | 0.85 | 0.90 | 0.83 | 0/15 | 0/40 |
| baseline-v1 | 0.47 | 0.24 | 0.50 | 0.57 | 1.00 | 14/15 | 5/40 |

`results_before_fix.csv` was scored with the labels of that time (1,092); `results.csv` with all
1,132. The extra labels did not change BM25's or baseline-v1's numbers except BM25's R@10 and
nDCG@10 by 0.01 (one new label-2 paper raised the ideal ranking for one query).

nDCG@10 by query kind:

| | Topic | Method | Dataset | Title | Author |
|---|---|---|---|---|---|
| Current, before fix | 0.76 | 0.90 | 0.65 | 1.00 | 1.00 |
| Current, after fix | 0.92 | 0.96 | 0.78 | 1.00 | 1.00 |
| Plain BM25 | 0.89 | 0.95 | 0.81 | 0.87 | 1.00 |
| baseline-v1 | 0.54 | 0.80 | 0.46 | 1.00 | 0.00 |

## Things to know when reading these numbers

- P@10 is low for every system because many queries have fewer than 10 clearly relevant papers.
- The one off-topic query still accepted is "object detection in images" (it finds a paper on
  network traffic converted to images). After the fix it shows that paper plus 19 lower matches.
- BM25 rejects nothing: every off-topic query shares a word such as "detection" with some paper.
