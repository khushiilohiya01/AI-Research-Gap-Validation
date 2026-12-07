import pytest
from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)


def search(query):
    response = client.post("/api/research/search", json={"paperTitle": query})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize("query", [
    "deep learning for medical image segmentation",
    "sentiment analysis of tweets using deep learning",
    "crop disease detection with CNN",
    "fake news detection using machine learning",
    "quantum computing for drug discovery",
    "stock price prediction with LSTM",
])
def test_off_topic_query_returns_no_match(query):
    # Sharing generic words like "deep learning" or "detection" must not count as a match
    data = search(query)
    assert data["status"] == "no_match"
    assert data["ambiguous_candidates"] == []
    assert data["related_papers"] == []
    assert data["message"]


@pytest.mark.parametrize("query", [
    "CNN LSTM intrusion detection",
    "anomaly detection network traffic autoencoder",
    "zero-day attack detection",
    "federated intrusion detection",
])
def test_on_topic_query_still_finds_papers(query):
    data = search(query)
    assert data["status"] in ("matched", "ambiguous")


def test_misspelled_title_still_matches():
    data = search("Towards DDoS atack detecton using deep learning approach")
    assert data["status"] == "matched"
    assert data["seed_paper"]["title"] == "Towards DDoS attack detection using deep learning approach"


def related_for(title):
    data = search(title)
    assert data["status"] == "matched"
    return data["seed_paper"], data["related_papers"]


def test_related_papers_drop_weak_tail_and_duplicates():
    from backend.app.config import settings
    from backend.app.services.vector_index import RELATED_RELATIVE_MIN

    seed, related = related_for("A Hybrid Random Forest and LSTM-Based Intrusion Detection System Using CICIDS2017 Network Traffic Data")
    assert related
    titles = [r["title"].lower() for r in related]
    assert seed["title"].lower() not in titles
    assert len(titles) == len(set(titles))  # duplicate PDFs of one paper appear once
    top = related[0]["relevance_score"]
    for r in related:
        assert r["relevance_score"] >= settings.RELEVANCE_THRESHOLD
        assert r["relevance_score"] >= RELATED_RELATIVE_MIN * top - 1e-4


def test_related_papers_share_the_seed_topic():
    _, related = related_for("A Hybrid CNN-LSTM Deep Learning Model for Intrusion Detection in Smart Grid")
    assert "grid" in related[0]["title"].lower()
