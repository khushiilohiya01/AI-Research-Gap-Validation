"""Comparison of 2-4 papers: limits, findings built from the selected papers, shared-dataset results, surveys."""
import re
import pytest
from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.database import SessionLocal
from backend.app.main import app
from backend.app.models.comparison import ComparisonRun
from backend.app.models.paper import Paper
from backend.app.services.ingestion import current_corpus_version

client = TestClient(app)


def _papers(**filters):
    db = SessionLocal()
    try:
        q = db.query(Paper).order_by(Paper.paper_id)
        if "paper_type" in filters:
            q = q.filter(Paper.paper_type == filters["paper_type"])
        return q.all()
    finally:
        db.close()


def _norm(name):
    return name.lower().replace("-", "").replace(" ", "")


def _pair(shared: bool):
    """Two experimental papers that share a dataset (shared=True) or share none."""
    papers = [p for p in _papers(paper_type="experimental") if p.datasets_used]
    for i, a in enumerate(papers):
        for b in papers[i + 1:]:
            common = {_norm(d) for d in a.datasets_used} & {_norm(d) for d in b.datasets_used}
            if bool(common) == shared:
                return [a.paper_id, b.paper_id]
    pytest.skip("no suitable pair in the collection")


def compare(ids):
    return client.post("/api/comparisons", json={"paper_ids": ids})


def all_text(data):
    return [f["text"] for g in data["findings"] for f in g["findings"]] + [g["empty_note"] or "" for g in data["findings"]]


# ---------------------------------------------------------------- limits
def test_limits_come_from_config():
    data = client.get("/api/comparisons/limits").json()
    assert data == {"min_papers": settings.MIN_COMPARISON_PAPERS, "max_papers": settings.MAX_COMPARISON_PAPERS}


def test_five_papers_are_refused():
    ids = [p.paper_id for p in _papers()[:settings.MAX_COMPARISON_PAPERS + 1]]
    assert len(ids) == 5
    assert compare(ids).status_code == 422


def test_one_paper_and_repeated_papers_are_refused():
    first = _papers()[0].paper_id
    assert compare([first]).status_code == 422
    assert compare([first, first]).status_code == 422


def test_four_papers_are_accepted():
    ids = [p.paper_id for p in _papers()[:settings.MAX_COMPARISON_PAPERS]]
    data = compare(ids).json()
    assert [c["paper_id"] for c in data["matrix"]] == ids


def test_agent_enforces_the_limit_too():
    from backend.app.agents.comparison_agent import comparison_agent
    db = SessionLocal()
    try:
        with pytest.raises(ValueError):
            comparison_agent.run(db, [p.paper_id for p in _papers()[:5]])
    finally:
        db.close()


# ---------------------------------------------------------------- side-by-side fields
def test_columns_have_metadata_and_fields_with_pages():
    data = compare(_pair(shared=True)).json()
    for col in data["matrix"]:
        assert {"publication_year", "venue", "paper_type", "short_name"} <= set(col)
        for key in ("methodology", "datasets", "key_figures", "limitations", "future_work"):
            field = col[key]
            assert field["text"]
            # the preview is whole sentences from the start of the text, never cut mid-word
            assert field["text"].startswith(field["preview"])
            if field["status"] == "reported" and key in ("methodology", "limitations", "future_work"):
                assert field["page_refs"], (col["paper_id"], key)


# ---------------------------------------------------------------- findings
def test_findings_differ_for_different_paper_sets():
    a = compare(_pair(shared=True)).json()
    b = compare(_pair(shared=False)).json()
    assert all_text(a) != all_text(b)
    for data in (a, b):
        names = {c["short_name"] for c in data["matrix"]}
        ids = set(data["paper_ids"])
        for group in data["findings"]:
            for f in group["findings"]:
                assert set(f["paper_ids"]) <= ids  # every finding names the selected papers it applies to
                assert any(n in f["text"] for n in names)


def test_no_fixed_text_from_the_old_synthesis():
    data = compare(_pair(shared=False)).json()
    text = " ".join(all_text(data))
    for phrase in ["gigabit wire-speed", "spatio-temporal features vs. Autoencoders", "All 2 papers focus on"]:
        assert phrase not in text


def test_shared_dataset_is_reported_and_results_lined_up():
    ids = _pair(shared=True)
    data = compare(ids).json()
    assert data["compatibility"]["comparable"]
    shared = data["compatibility"]["shared_datasets"]
    assert shared and all(set(v) <= set(ids) and len(v) >= 2 for v in shared.values())
    assert [b["dataset"] for b in data["results_side_by_side"]] == list(shared)
    datasets = next(g for g in data["findings"] if g["key"] == "datasets")
    assert any(" is used by " in f["text"] for f in datasets["findings"])


def test_results_are_not_compared_without_a_shared_dataset():
    data = compare(_pair(shared=False)).json()
    assert not data["compatibility"]["comparable"]
    assert data["results_side_by_side"] == []
    results = next(g for g in data["findings"] if g["key"] == "results")
    assert results["findings"] == [] and "not compared" in results["empty_note"]
    assert any("can't be compared directly" in n for n in data["compatibility"]["notes"])


def test_datasets_are_matched_by_list_items_not_whole_strings():
    # two papers with different full lists that share one dataset are still comparable
    papers = [p for p in _papers(paper_type="experimental") if p.datasets_used]
    for i, a in enumerate(papers):
        for b in papers[i + 1:]:
            sa, sb = {_norm(d) for d in a.datasets_used}, {_norm(d) for d in b.datasets_used}
            if sa & sb and sa != sb:
                data = compare([a.paper_id, b.paper_id]).json()
                assert data["compatibility"]["comparable"]
                return
    pytest.skip("no pair with partly overlapping dataset lists")


def test_surveys_are_labelled_and_their_results_not_compared():
    survey = _papers(paper_type="survey")[0]
    ids = [survey.paper_id] + _pair(shared=True)
    data = compare(ids).json()
    col = next(c for c in data["matrix"] if c["paper_id"] == survey.paper_id)
    assert col["is_survey"] and col["key_figures"]["status"] == "not_applicable"
    assert survey.paper_id in data["compatibility"]["survey_ids"]
    assert any("is a survey" in n for n in data["compatibility"]["notes"])
    for block in data["results_side_by_side"]:
        assert survey.paper_id not in [r["paper_id"] for r in block["rows"]]


def test_empty_categories_say_so():
    data = compare(_pair(shared=False)).json()
    for group in data["findings"]:
        assert group["findings"] or (group["empty_note"] and len(group["empty_note"]) > 20)


# ---------------------------------------------------------------- saved with the corpus version
def test_saved_comparison_records_the_corpus_version():
    data = compare(_pair(shared=True)).json()
    db = SessionLocal()
    try:
        run = db.query(ComparisonRun).filter(ComparisonRun.comparison_id == data["comparison_id"]).one()
        version = current_corpus_version(db)
        assert run.corpus_version == data["corpus_version"] == version.version_id
        assert run.model_version == "comparison-v2"
    finally:
        db.close()


def test_method_list_covers_classic_ml_and_reads_title_and_abstract():
    from backend.app.agents.comparison_agent import methods_in
    found = methods_in("We use XGBoost, AdaBoost and gradient boosting with J48 decision trees.",
                       "An SVM, KNN and naive Bayes baseline with logistic regression",
                       "k-means and isolation forest after PCA; features chosen by a genetic algorithm and PSO",
                       "A BiLSTM and a GRU with attention, plus a GNN, combined by stacking")
    for name in ["XGBoost", "Gradient boosting", "AdaBoost", "Decision tree", "J48", "SVM", "KNN", "Naive Bayes",
                 "Logistic regression", "k-means", "Isolation forest", "PCA", "Genetic algorithm", "PSO",
                 "GRU", "BiLSTM", "GNN", "Attention", "Ensemble / stacking"]:
        assert any(name.lower() in f.lower() for f in found), name
    assert not any(f == "LSTM" for f in methods_in("A BiLSTM model"))  # a BiLSTM is not also counted as a plain LSTM
    # a method named only in the title is still detected
    assert any("xgboost" in f.lower() for f in methods_in("", "Intrusion detection with XGBoost", ""))


def test_results_findings_point_to_the_table_without_repeating_figures():
    data = compare(_pair(shared=True)).json()
    results = next(g for g in data["findings"] if g["key"] == "results")
    for f in results["findings"]:
        assert not re.search(r'\d+(?:\.\d+)?\s?%', f["text"]), f["text"]
    assert results["findings"] or results["empty_note"]
    for f in results["findings"]:
        assert "table above" in f["text"] or "no figures were extracted" in f["text"] or "different metrics" in f["text"]
