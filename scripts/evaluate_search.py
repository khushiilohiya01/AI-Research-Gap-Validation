"""
Evaluate paper search against hand-made relevance labels.

    python scripts/evaluate_search.py
    python scripts/evaluate_search.py --baseline-v1 PATH   (also score the old code checked out at PATH)
    python scripts/evaluate_search.py --pool FILE          (write the papers to label for each query, then stop)

Reads evaluation/search/queries.csv and evaluation/search/labels.csv, runs every query through
each search system and writes evaluation/search/results.csv (one row per system and query).

Systems:
  current      the app's search (same code path as the web page: retrieval_agent.run)
  bm25         plain BM25 over title + keywords + abstract + authors, simple word matching,
               no synonyms, no embeddings; it "rejects" a query only when no paper shares a word with it
  baseline-v1  the old search at git tag baseline-v1 (only with --baseline-v1), run unchanged in a
               separate checkout: a title query finds a seed paper plus related papers, a topic query
               returns up to 5 candidate papers, a query outside the collection is rejected

Metrics (IDS queries only; a paper counts as relevant when its label is 2, unlabelled papers count as 0):
  P@5, P@10    share of the first 5 / 10 results that are relevant (missing results count as not relevant)
  R@10         share of all relevant papers found in the first 10
  nDCG@10      ranking quality using the 2/1/0 grades
  MRR          title queries: 1 / position of the requested paper (0 if not returned)
Off-topic queries are scored by whether the system rejected them.
"""
import argparse
import csv
import json
import math
import os
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rank_bm25 import BM25Okapi  # noqa: E402

from backend.app.agents.retrieval_agent import retrieval_agent  # noqa: E402
from backend.app.config import settings  # noqa: E402
from backend.app.database import SessionLocal  # noqa: E402
from backend.app.models.paper import Paper  # noqa: E402
from backend.app.schemas.search import SearchRequest  # noqa: E402
from backend.app.services.vector_index import ENGLISH_STOPWORDS  # noqa: E402

FOLDER = ROOT / "evaluation" / "search"
QUERIES = FOLDER / "queries.csv"
LABELS = FOLDER / "labels.csv"
RESULTS = FOLDER / "results.csv"
MANIFEST = ROOT / "data" / "manifest.csv"
POOL_DEPTH = 20


# ------------------------------------------------------------------ systems
def plain_words(text: str) -> list:
    """Lowercase words without stopwords: no stemming, no pairs, no synonyms."""
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in ENGLISH_STOPWORDS]


class PlainBM25:
    def __init__(self, papers):
        self.ids = [p.paper_id for p in papers]
        self.bm25 = BM25Okapi([plain_words(f"{p.title} {' '.join(p.keywords or [])} {p.abstract or ''} {p.authors or ''}")
                               for p in papers])

    def run(self, query: str):
        words = plain_words(query)
        scores = self.bm25.get_scores(words) if words else [0.0] * len(self.ids)
        ranked = sorted(((s, pid) for pid, s in zip(self.ids, scores) if s > 0), key=lambda x: (-x[0], x[1]))
        return {"rejected": not ranked, "ranking": [pid for _, pid in ranked]}


def run_current(db, query: str):
    r = retrieval_agent.run(db, SearchRequest(query=query))
    return {"rejected": r.status == "no_match", "ranking": [p.paper_id for p in r.results]}


def title_keyword_match(query: str, rows) -> list:
    """Pool source (c): papers whose manifest title, keywords, datasets or authors share the query's words."""
    q = set(plain_words(query))
    scored = []
    for r in rows:
        words = set(plain_words(" ".join([r["title"], r["keywords"], r["datasets_used"], r["authors"]])))
        hit = len(q & words)
        if hit:
            scored.append((-hit / len(q), r["paper_id"]))
    return [pid for _, pid in sorted(scored)]


# Runs inside the baseline-v1 checkout (its own code, unchanged) and prints JSON rankings.
BASELINE_RUNNER = r"""
import json, sys
from backend.app.database import SessionLocal
from backend.app.services.vector_index import hybrid_index
from backend.app.config import settings
queries = json.loads(sys.stdin.read())
db = SessionLocal()
hybrid_index.build_index(db)
out = {}
for qid, q in queries.items():
    seed = hybrid_index.find_seed_paper(q)
    if seed["status"] == "no_match":
        out[qid] = {"rejected": True, "ranking": []}
    elif seed["status"] == "ambiguous":
        out[qid] = {"rejected": False, "ranking": [c["paper_id"] for c in seed["candidates"]]}
    else:
        related = hybrid_index.retrieve_related_papers(seed["seed"]["paper_id"], threshold=settings.RELEVANCE_THRESHOLD, top_k=15)
        out[qid] = {"rejected": False, "ranking": [seed["seed"]["paper_id"]] + [r["paper_id"] for r in related]}
print("RESULTS" + json.dumps(out))
"""


def run_baseline_v1(checkout: Path, queries) -> dict:
    """Run the old code in its own checkout against a temporary copy of today's database."""
    tmp = Path(tempfile.mkdtemp(prefix="search_eval_"))
    try:
        db_copy = tmp / "papers.db"
        src = sqlite3.connect(ROOT / "backend" / "research_gap.db")
        dst = sqlite3.connect(db_copy)
        src.backup(dst)
        src.close()
        dst.close()
        env = {**os.environ, "PYTHONPATH": str(checkout), "DATABASE_URL": f"sqlite:///{db_copy.as_posix()}",
               "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.run([sys.executable, "-c", BASELINE_RUNNER], cwd=checkout, env=env, capture_output=True,
                              text=True, encoding="utf-8", input=json.dumps({q["query_id"]: q["query"] for q in queries}))
        marker = [line for line in proc.stdout.splitlines() if line.startswith("RESULTS")]
        if proc.returncode != 0 or not marker:
            raise SystemExit(f"baseline-v1 did not run:\n{proc.stderr[-3000:]}")
        return json.loads(marker[-1][len("RESULTS"):])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ metrics
def dcg(gains) -> float:
    return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(gains))


def score_query(q, run, labels) -> dict:
    graded = labels.get(q["query_id"], {})
    top10 = run["ranking"][:10]
    row = {"rejected": run["rejected"], "returned": len(run["ranking"]),
           "unjudged_in_top10": sum(1 for pid in top10 if pid not in graded)}
    if q["kind"] == "off_topic":
        return row
    relevant = {pid for pid, g in graded.items() if g == 2}
    rel = [1 if pid in relevant else 0 for pid in run["ranking"]]
    ideal = dcg(sorted(graded.values(), reverse=True)[:10])
    row.update({
        "p@5": sum(rel[:5]) / 5,
        "p@10": sum(rel[:10]) / 10,
        "r@10": sum(rel[:10]) / len(relevant) if relevant else None,
        "ndcg@10": dcg([graded.get(pid, 0) for pid in top10]) / ideal if ideal else None,
    })
    if q["kind"] == "title":
        target = q["target_paper"]
        row["rr"] = 1 / (run["ranking"].index(target) + 1) if target in run["ranking"] else 0.0
    return row


def mean(values):
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def fmt(v, pct=False):
    if v is None:
        return "-"
    return f"{v:.0%}" if pct else f"{v:.2f}"


# ------------------------------------------------------------------ main
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--baseline-v1", type=Path, help="path to a checkout of git tag baseline-v1")
    parser.add_argument("--pool", type=Path, help="write the pool of papers to label to this CSV and stop")
    args = parser.parse_args()

    queries = list(csv.DictReader(QUERIES.open(encoding="utf-8")))
    db = SessionLocal()
    try:
        papers = db.query(Paper).order_by(Paper.paper_id).all()
        bm25 = PlainBM25(papers)
        runs = {"current": {q["query_id"]: run_current(db, q["query"]) for q in queries},
                "bm25": {q["query_id"]: bm25.run(q["query"]) for q in queries}}
    finally:
        db.close()

    if args.pool:
        # top 20 from each source, merged and sorted by paper id so the judge does not see any rank
        manifest = list(csv.DictReader(MANIFEST.open(encoding="utf-8")))
        with args.pool.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["query_id", "kind", "query", "paper_id"])
            for q in queries:
                if q["kind"] == "off_topic":
                    continue
                pool = set(runs["current"][q["query_id"]]["ranking"][:POOL_DEPTH])
                pool |= set(runs["bm25"][q["query_id"]]["ranking"][:POOL_DEPTH])
                pool |= set(title_keyword_match(q["query"], manifest)[:POOL_DEPTH])
                for pid in sorted(pool):
                    w.writerow([q["query_id"], q["kind"], q["query"], pid])
        print(f"Saved pool to {args.pool}")
        return

    if args.baseline_v1:
        runs["baseline-v1"] = run_baseline_v1(args.baseline_v1.resolve(), queries)

    labels = {}
    for r in csv.DictReader(LABELS.open(encoding="utf-8")):
        labels.setdefault(r["query_id"], {})[r["paper_id"]] = int(r["label"])

    out = []
    for system, by_query in runs.items():
        for q in queries:
            row = {"system": system, "query_id": q["query_id"], "kind": q["kind"], "query": q["query"]}
            row.update(score_query(q, by_query[q["query_id"]], labels))
            row["top5"] = " ".join(by_query[q["query_id"]]["ranking"][:5])
            out.append(row)

    fields = ["system", "query_id", "kind", "query", "rejected", "returned", "p@5", "p@10", "r@10", "ndcg@10", "rr",
              "unjudged_in_top10", "top5"]
    with RESULTS.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in out:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()})

    print(f"\n{'system':<12} {'P@5':>5} {'P@10':>5} {'R@10':>5} {'nDCG@10':>8} {'MRR':>5} "
          f"{'off-topic rejected':>19} {'IDS wrongly rejected':>21}")
    for system in runs:
        rows = [r for r in out if r["system"] == system]
        ids = [r for r in rows if r["kind"] != "off_topic"]
        off = [r for r in rows if r["kind"] == "off_topic"]
        print(f"{system:<12} {fmt(mean(r['p@5'] for r in ids)):>5} {fmt(mean(r['p@10'] for r in ids)):>5} "
              f"{fmt(mean(r['r@10'] for r in ids)):>5} {fmt(mean(r['ndcg@10'] for r in ids)):>8} "
              f"{fmt(mean(r['rr'] for r in ids if r['kind'] == 'title')):>5} "
              f"{sum(r['rejected'] for r in off):>12}/{len(off)} ({fmt(sum(r['rejected'] for r in off) / len(off), True)})"
              f"{sum(r['rejected'] for r in ids):>14}/{len(ids)}")
    print("\nnDCG@10 by query kind:")
    kinds = ["topic", "method", "dataset", "title", "author"]
    print(f"{'system':<12} " + " ".join(f"{k:>8}" for k in kinds))
    for system in runs:
        print(f"{system:<12} " + " ".join(
            f"{fmt(mean(r['ndcg@10'] for r in out if r['system'] == system and r['kind'] == k)):>8}" for k in kinds))
    print(f"\nSaved {RESULTS.relative_to(ROOT)}  (search min score {settings.SEARCH_MIN_SCORE})")


if __name__ == "__main__":
    main()
