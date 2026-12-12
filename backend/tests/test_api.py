import pytest
from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_list_papers():
    response = client.get("/api/papers?limit=10")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) > 0
    assert "paper_id" in data[0]
    assert "title" in data[0]

def test_get_paper_detail():
    list_res = client.get("/api/papers?limit=1")
    paper_id = list_res.json()[0]["paper_id"]
    
    response = client.get(f"/api/papers/{paper_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["paper_id"] == paper_id
    assert "local_file_path" not in data  # the PDF is served by /api/papers/{id}/pdf

def test_stream_pdf():
    list_res = client.get("/api/papers?limit=1")
    paper_id = list_res.json()[0]["paper_id"]
    
    response = client.get(f"/api/papers/{paper_id}/pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "inline" in response.headers["content-disposition"]
    assert len(response.content) > 1000

def test_research_search_exact_match():
    list_res = client.get("/api/papers?limit=5")
    sample_paper = list_res.json()[0]

    response = client.post("/api/research/search", json={"query": sample_paper["title"]})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "matched"
    assert data["results"][0]["paper_id"] == sample_paper["paper_id"]
    assert data["results"][0]["exact_title_match"] is True
    for rel in data["results"]:
        assert "title" in rel
        assert "methodology_summary" in rel
        assert "publication_year" in rel
        assert rel["pdf_url"] == f"/api/papers/{rel['paper_id']}/pdf"


def test_research_search_topic_needs_no_seed_paper():
    response = client.post("/api/research/search", json={"query": "Deep Learning Intrusion Detection System"})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "matched"
    assert "seed_paper" not in data and "ambiguous_candidates" not in data
    assert len(data["results"]) > 1

def test_paper_summary():
    list_res = client.get("/api/papers?limit=1")
    paper_id = list_res.json()[0]["paper_id"]
    
    response = client.get(f"/api/papers/{paper_id}/summary")
    assert response.status_code == 200
    data = response.json()
    assert data["paper_id"] == paper_id
    assert "summary" in data
    summary = data["summary"]
    assert "research_problem" in summary
    assert "methodology" in summary
    assert "dataset" in summary
    assert "reported_results" in summary
    assert "limitations" in summary
    assert "future_scope" in summary
    assert isinstance(data["evidence_references"], list)

def test_paper_comparison():
    list_res = client.get("/api/papers?limit=3")
    papers = list_res.json()
    p_ids = [p["paper_id"] for p in papers[:3]]
    
    response = client.post("/api/comparisons", json={"paper_ids": p_ids})
    assert response.status_code == 200
    data = response.json()
    assert len(data["matrix"]) == 3
    assert [g["key"] for g in data["findings"]] == ["datasets", "methods", "results", "limitations_future"]
    for group in data["findings"]:
        assert group["findings"] or group["empty_note"]  # every category says something
    assert len(data["comparability_notes"]) > 0

def test_paper_comparison_two_papers():
    # Verify Change 3: Allow comparison of minimum 2 papers
    list_res = client.get("/api/papers?limit=2")
    papers = list_res.json()
    p_ids = [p["paper_id"] for p in papers[:2]]
    
    response = client.post("/api/comparisons", json={"paper_ids": p_ids})
    assert response.status_code == 200
    data = response.json()
    assert len(data["matrix"]) == 2
    assert len(data["findings"]) == 4


def test_old_prototypes_are_gone_but_their_data_is_kept():
    # the old dataset-wide chatbot and gap validation endpoints no longer exist
    assert client.post("/api/chat", json={"question": "What is IDS?"}).status_code in (404, 405)
    assert client.post("/api/gap-validations", json={"source_paper_id": "paper_001", "gap_statement": "x"}).status_code in (404, 405)
    # the paper chatbot is still there
    assert client.get("/api/chat/status").status_code == 200

    # starting the app (create_all, add_missing_columns) leaves the old tables and their rows alone
    from sqlalchemy import inspect, text
    from backend.app.database import Base, add_missing_columns, engine
    with engine.connect() as conn:
        before = {t: conn.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar()
                  for t in ("research_chat_messages", "gap_validation_runs")}
    Base.metadata.create_all(bind=engine)
    add_missing_columns(engine)
    assert {"research_chat_messages", "gap_validation_runs"} <= set(inspect(engine).get_table_names())
    with engine.connect() as conn:
        after = {t: conn.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar() for t in before}
    assert after == before and before["research_chat_messages"] > 0
