# Labelling guide (search evaluation)

These labels say which papers a good search *should* return for each query in
`evaluation/search/queries.csv`. They are stored in `evaluation/search/labels.csv`
(`query_id, paper_id, label, reason`).

## How a paper is judged

Read the paper's **title, keywords and abstract**. Judge the paper, not where a search put it:
the papers to judge are listed by paper id, with no ranks or scores.

| Label | Meaning | Example for "federated learning intrusion detection" |
|---|---|---|
| **2** | Clearly about the query: it is the paper's main topic, method or dataset. | "FedPrIDS: Privacy-Preserving Federated Learning for Collaborative Network Intrusion Detection" |
| **1** | Partly related: the query is a real but secondary part of the paper (one of several methods compared, one of several datasets, a survey section, a close neighbour topic). | A general IDS survey with a section on federated learning |
| **0** | Not relevant: the paper only mentions the words in passing, or is about something else. | "Hybrid CNN-LSTM for Smart Grid Intrusion Detection" (no federated learning) |

Per query kind:

- **Topic / method queries:** 2 if the paper's main contribution is that topic or method. A paper
  that only lists the method as a baseline gets 1 at most.
- **Dataset queries** (e.g. "CICIDS2017 deep learning"): 2 if the paper runs its experiments on that
  dataset *and* matches the rest of the query. 1 if it uses the dataset but the rest does not fit,
  or the dataset is one of many. 0 if the dataset is only cited. CICIDS2017 and CIC-IDS2017 are the same.
  In practice: the dataset is the only one or one of two used → 2; one of three or more → 1;
  listed in the paper's "datasets used" but the abstract names other datasets → 1; not used → 0.
- **Title queries:** the requested paper is 2; every other paper is 0 (the user wants one paper).
- **Author queries:** 2 if the person is in the paper's author list; otherwise 0.

Write a short reason (under 15 words), e.g. "FL-based IDS for IIoT is the main contribution".

## What counts as off-topic

The collection is about **intrusion detection**: detecting attacks or misuse in computer networks
and connected systems (IoT, SDN, cloud, industrial control). A query is **off-topic** when it asks
about something else, even if it shares words like *detection*, *traffic*, *anomaly* or *deep
learning*. Examples: "credit card fraud detection", "object detection in images", "fake news
detection", "road traffic accident prediction", "fault detection in wind turbines".
The search should answer these with "no relevant papers" instead of a list.
Off-topic queries have no labels; they are scored only on whether they were rejected.

## Re-checking the labels (a second person)

1. Pick a random 20% of the rows of `labels.csv` (for example, in Python:
   `rows.sample(frac=0.2, random_state=1)` with pandas). Hide the `label` and `reason` columns.
2. Label each row yourself with this guide, looking only at the paper's title, keywords and abstract.
3. Compare with the original labels:
   - **Agreement** = share of rows with the same label. Above 80% is good.
   - Also count how often one person said 2 and the other 0; those are real disagreements
     (1 vs 2 differences are normal).
   - For a fairer number, compute Cohen's kappa (`sklearn.metrics.cohen_kappa_score`);
     above 0.6 is good.
4. Talk through every 2-vs-0 disagreement, fix the label that was wrong, and note any rule in this
   guide that caused it.
