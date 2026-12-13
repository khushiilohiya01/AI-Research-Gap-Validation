"""
Run the paper-chatbot evaluation questions through the real chatbot (the local LLM must be running).

    python scripts/evaluate_chatbot.py
    python scripts/evaluate_chatbot.py --only q05,q06   (re-ask some questions, keep the other rows)
    python scripts/evaluate_chatbot.py --questions evaluation/chatbot/test_questions.csv --output evaluation/chatbot/test_results.csv

Reads evaluation/chatbot/questions.csv, asks each question in a fresh chat session about its
paper (through the same API the web page uses) and writes evaluation/chatbot/results.csv with the
answer, citations, check results and time per answer. The evaluation chat sessions are removed
from the database afterwards.
"""
import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.agents.paper_chat_agent import NO_LIMITATIONS, NOT_COVERED  # noqa: E402
from backend.app.database import SessionLocal  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.models.conversation import ChatMessage, ChatSession  # noqa: E402

QUESTIONS = ROOT / "evaluation" / "chatbot" / "questions.csv"
RESULTS = ROOT / "evaluation" / "chatbot" / "results.csv"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--only", help="comma-separated question ids to re-ask; other rows of the output file are kept")
    parser.add_argument("--questions", type=Path, default=QUESTIONS, help="questions CSV (default: questions.csv)")
    parser.add_argument("--output", type=Path, default=RESULTS, help="results CSV (default: results.csv)")
    args = parser.parse_args()
    questions_path, results_path = args.questions, args.output
    rows = list(csv.DictReader(questions_path.open(encoding="utf-8")))
    only = {q.strip() for q in args.only.split(",")} if args.only else None
    if only:
        unknown = only - {r["id"] for r in rows}
        if unknown:
            raise SystemExit(f"Unknown question id(s): {', '.join(sorted(unknown))}")
        rows = [r for r in rows if r["id"] in only]
    out, sessions = [], []
    with TestClient(app) as client:
        status = client.get("/api/chat/status").json()
        if not status["ready"]:
            raise SystemExit(status["message"])
        for row in rows:
            sid = client.post("/api/chat/sessions", json={"paper_id": row["paper_id"]}).json()["session_id"]
            sessions.append(sid)
            r = client.post(f"/api/chat/sessions/{sid}/messages", json={"question": row["question"]})
            if r.status_code != 200:
                answer, citations, checks, seconds = f"ERROR {r.status_code}: {r.json().get('detail')}", [], {}, None
            else:
                a = r.json()["answer"]
                answer, citations, checks, seconds = a["text"], a["citations"], a["checks"], r.json()["time_seconds"]
            refused = answer.strip() == NOT_COVERED
            no_limitations = answer.strip() == NO_LIMITATIONS
            out.append({
                "id": row["id"], "paper_id": row["paper_id"], "kind": row["kind"], "question": row["question"],
                "expected_answer": row["expected_answer"], "expected_page": row["expected_page"],
                "answer": answer,
                "cited_pages": " ".join(str(c["page"]) for c in citations),
                "citations": json.dumps(citations, ensure_ascii=False),
                "checks_passed": checks.get("passed"), "retried": checks.get("retried"),
                "check_problems": "; ".join(checks.get("problems", [])),
                "table_notice": bool(checks.get("table_notice")),
                "refused": refused, "no_limitations_reply": no_limitations, "time_seconds": seconds,
            })
            print(f"{row['id']} {seconds}s passed={checks.get('passed')} refused={refused} | {answer[:110]}", flush=True)
    if only and results_path.exists():
        # keep the earlier rows, replace the re-asked ones, in question order
        new = {r["id"]: r for r in out}
        order = [r["id"] for r in csv.DictReader(questions_path.open(encoding="utf-8"))]
        old = {r["id"]: r for r in csv.DictReader(results_path.open(encoding="utf-8"))}
        merged = {**old, **new}
        out = [merged[i] for i in order if i in merged]
    with results_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    db = SessionLocal()
    db.query(ChatMessage).filter(ChatMessage.session_id.in_(sessions)).delete(synchronize_session=False)
    db.query(ChatSession).filter(ChatSession.id.in_(sessions)).delete(synchronize_session=False)
    db.commit()
    db.close()
    times = [float(r["time_seconds"]) for r in out if r["time_seconds"] not in (None, "")]
    failed = sum(1 for r in out if str(r["checks_passed"]) == "False")
    refused = sum(1 for r in out if str(r["refused"]) == "True")
    errors = sum(1 for r in out if str(r["answer"]).startswith("ERROR"))
    print(f"\n{len(out)} questions; checks failed: {failed}; refused: {refused}; errors: {errors}")
    if times:
        print(f"average {statistics.mean(times):.1f}s, slowest {max(times):.1f}s")
    print(f"Saved {results_path.resolve().relative_to(ROOT)}")


if __name__ == "__main__":
    main()
