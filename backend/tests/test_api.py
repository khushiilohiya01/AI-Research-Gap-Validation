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
    assert "local_file_path" in data

def test_stream_pdf():
    list_res = client.get("/api/papers?limit=1")
    paper_id = list_res.json()[0]["paper_id"]
    
    response = client.get(f"/api/papers/{paper_id}/pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "inline" in response.headers["content-disposition"]
    assert len(response.content) > 1000

def test_research_search_exact_match():
    # Use exact title from paper_001
    list_res = client.get("/api/papers?limit=5")
    sample_paper = list_res.json()[0]
    
    response = client.post("/api/research/search", json={"paperTitle": sample_paper["title"]})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "matched"
    assert data["seed_paper"]["paper_id"] == sample_paper["paper_id"]
    assert "related_papers" in data
    # Verify required table columns
    if data["related_papers"]:
        rel = data["related_papers"][0]
        assert "title" in rel
        assert "methodology_summary" in rel
        assert "publication_year" in rel
        assert "full_paper_url" in rel

def test_research_search_ambiguous_handling():
    # Generic short query that matches multiple papers closely
    response = client.post("/api/research/search", json={"paperTitle": "Deep Learning Intrusion Detection System"})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ["matched", "ambiguous"]
    if data["status"] == "ambiguous":
        assert len(data["ambiguous_candidates"]) > 1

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
    assert "synthesis" in data
    synth = data["synthesis"]
    assert len(synth["similarities"]) > 0
    assert len(synth["differences"]) > 0
    assert len(synth["trade_offs"]) > 0
    assert len(synth["potential_gaps"]) > 0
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
    assert "synthesis" in data
    assert len(data["synthesis"]["similarities"]) > 0

def test_chat_dataset_wide():
    response = client.post("/api/chat", json={
        "question": "What neural network architectures are commonly used for intrusion detection?"
    })
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    assert len(data["citations"]) > 0
    assert data["searched_scope"] == "entire_dataset"
    assert "full_paper_url" in data["citations"][0]

def test_chat_limitation_validation_and_followup():
    # Verify Change 4: Validate limitations through chatbot with classifications and follow-up
    response = client.post("/api/chat", json={
        "question": "Has the limitation of high computational overhead and latency in CNN-LSTM been overcome in later research?"
    })
    assert response.status_code == 200
    data = response.json()
    assert "conversation_id" in data
    assert data["is_limitation_validation"] is True
    assert data["classification"] in [
        "Overcome",
        "Partially Overcome",
        "Not Demonstrated as Overcome in the Available Dataset",
        "Insufficient Evidence"
    ]
    assert len(data["citations"]) > 0
    assert "Dataset Scope Note" in data["answer"]

    # Test follow-up question with same conversation_id
    conv_id = data["conversation_id"]
    followup_res = client.post("/api/chat", json={
        "conversation_id": conv_id,
        "question": "Which specific architectures or techniques partially addressed this limitation?"
    })
    assert followup_res.status_code == 200
    followup_data = followup_res.json()
    assert followup_data["conversation_id"] == conv_id
    assert followup_data["is_limitation_validation"] is True
    assert "answer" in followup_data

def test_gap_validation():
    list_res = client.get("/api/papers?limit=10")
    # Pick a paper with earlier year if possible
    earlier_paper = None
    for p in list_res.json():
        if p.get("publication_year") and p["publication_year"] <= 2023:
            earlier_paper = p
            break
    if not earlier_paper:
        earlier_paper = list_res.json()[-1]
    
    response = client.post("/api/gap-validations", json={
        "source_paper_id": earlier_paper["paper_id"],
        "gap_statement": "High computational overhead and latency in processing high-dimensional packet flows for zero-day attack detection."
    })
    assert response.status_code == 200
    data = response.json()
    assert data["source_paper_id"] == earlier_paper["paper_id"]
    assert "overall_status" in data
    assert data["overall_status"] in [
        "Overcome",
        "Partially Overcome",
        "Not Demonstrated as Overcome in the Available Dataset",
        "Insufficient Evidence",
        "Addressed", 
        "Partially addressed", 
        "Not demonstrated in the available papers", 
        "Insufficient/contradictory evidence"
    ]
    assert "rationale" in data
    assert "corpus_scope_disclaimer" in data

