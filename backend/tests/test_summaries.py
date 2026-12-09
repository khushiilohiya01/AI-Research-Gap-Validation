"""Structured paper summaries: own text only, page references, missing fields, surveys."""
import re

import pytest
from fastapi.testclient import TestClient

from backend.app.database import SessionLocal
from backend.app.main import app
from backend.app.models.analysis import PaperAnalysis
from backend.app.models.paper import Paper
from backend.app.services.summary_fields import (
    FIELDS,
    MAX_FIELD_CHARS,
    NOT_APPLICABLE_SURVEY,
    NOT_REPORTED,
    build_summary,
    key_figures,
)

client = TestClient(app)
KEYS = [k for k, _ in FIELDS]

ABSTRACT = ("Intrusion detection systems struggle to detect attacks in encrypted IoT traffic. "
            "We propose a hybrid CNN-LSTM model for IoT intrusion detection. "
            "The proposed model achieves 98.2% accuracy on CIC-IDS2017.")

PAPER = [
    # page 1
    "A Hybrid CNN-LSTM Intrusion Detector\nAbstract\n" + ABSTRACT + "\n1. Introduction\n"
    "Networks of IoT devices face a growing number of attacks that existing detectors miss. "
    "The main contributions of this paper are as follows. "
    "We design a hybrid CNN-LSTM architecture for flow-level detection. "
    "We evaluate the model on a public benchmark dataset.",
    # page 2
    "2. Related Work\nSmith et al. [4] reached 99.1% accuracy on NSL-KDD with a random forest. "
    "A limitation of their model is severe overfitting on rare classes.\n"
    "3. Methodology\nThe proposed model stacks two convolutional layers and one LSTM layer. "
    "We train the network on normalised flow features extracted from each connection.",
    # page 3
    "4. Experimental Setup\nThe experiments use Python with TensorFlow on a single NVIDIA GPU. "
    "We split the CIC-IDS2017 data into 80% training and 20% testing sets.\n"
    "5. Results\nOur model achieves an accuracy of 98.2% on CIC-IDS2017 with an F1-score of 97.5%. "
    "The proposed model detects rare attack classes more reliably than the baselines.",
    # page 4
    "6. Conclusion\nThis work showed that a hybrid model detects IoT attacks accurately. "
    "A limitation of this study is that it was evaluated on a single dataset only. "
    "In future work, we plan to evaluate the model on encrypted traffic captures.\n"
    "References\n[1] A. Author, Deep learning for intrusion detection, IEEE Trans. vol. 3, pp. 1-9, 2020.\n"
    "Approach\n[2] B. Author, A framework approach to anomaly detection using graph learning, 2019.",
]


def summary(**kwargs):
    args = {"pages": PAPER, "abstract": ABSTRACT, "paper_type": "experimental", "datasets_used": ["CIC-IDS2017"]}
    args.update(kwargs)
    return build_summary(**args)


# ---------------------------------------------------------------- own text only
def test_nothing_taken_from_related_work_or_references():
    fields = summary()
    joined = " ".join(f["text"] for f in fields.values())
    assert "Smith" not in joined and "99.1" not in joined and "overfitting" not in joined  # related work
    assert "IEEE Trans" not in joined and "graph learning" not in joined  # reference list
    for f in fields.values():
        assert not any(r["section"] in ("Related Work", "References") for r in f["refs"])


def test_heading_like_line_inside_reference_list_does_not_start_a_section():
    # "Approach" inside the reference list must not turn reference entries into methodology
    fields = summary(pages=PAPER[:1] + ["Some text.\n", "References\n[1] X. Y., Title, 2020.\nApproach\n"
                                        "[2] A. B., A framework approach to anomaly detection using graph learning, 2019."])
    assert "graph learning" not in fields["methodology"]["text"]


# ---------------------------------------------------------------- fields and page references
def test_fields_are_filled_from_matching_sections_with_pages():
    fields = summary()
    assert set(fields) == set(KEYS)
    assert "encrypted IoT traffic" in fields["research_problem"]["text"]
    assert "hybrid CNN-LSTM architecture" in fields["contribution"]["text"]
    assert "two convolutional layers" in fields["methodology"]["text"]
    assert {"page": 2, "section": "Methodology"} in fields["methodology"]["refs"]
    assert "TensorFlow" in fields["experimental_setup"]["text"]
    assert {"page": 3, "section": "Experiments"} in fields["experimental_setup"]["refs"]
    assert "single dataset" in fields["limitations"]["text"]
    assert "encrypted traffic captures" in fields["future_work"]["text"]
    assert fields["datasets"]["text"] == "CIC-IDS2017"
    assert not any(f["needs_review"] for f in fields.values())


def test_every_filled_field_has_a_page_reference():
    for key, f in summary().items():
        if f["text"] not in (NOT_REPORTED, NOT_APPLICABLE_SURVEY):
            assert f["refs"], key
            assert all(isinstance(r["page"], int) and r["section"] for r in f["refs"])


def test_results_keep_metric_value_and_dataset_together():
    results = summary()["results"]["text"]
    assert results.startswith("Key figures: ")
    assert "98.2% accuracy on CIC-IDS2017" in results
    assert "97.5% F1-score on CIC-IDS2017" in results


def test_key_figures_skip_differences_and_other_models():
    sents = [
        {"text": "Our model has a difference of only 2% in F1-score across classes.", "page": 5, "section": "Results"},
        {"text": "LUCID reaches an accuracy of 0.99 on ISCX2012 for all profiles.", "page": 5, "section": "Results"},
        {"text": "The proposed model reaches 96.1% accuracy on UNSW-NB15.", "page": 5, "section": "Results"},
    ]
    assert key_figures(sents, ["UNSW-NB15"]) == ["96.1% accuracy on UNSW-NB15"]


def test_missing_fields_say_not_reported():
    pages = ["Abstract\nIntrusion detection is hard for large networks today.\n"
             "1. Introduction\nNetworks keep growing and attackers keep adapting their tools."]
    fields = build_summary(pages, abstract="", paper_type="experimental", datasets_used=[])
    for key in ("experimental_setup", "results", "limitations", "future_work", "datasets"):
        assert fields[key]["text"] == NOT_REPORTED, key
        assert fields[key]["refs"] == []


def test_loose_sentences_are_flagged_for_review():
    pages = ["Abstract\nAttacks are increasing in industrial networks every year.\n"
             "1. Introduction\nIndustrial networks face many attacks that current tools miss.",
             "6. Conclusion\nWe proposed a detector that achieves 95.0% accuracy on our test data. "
             "We will explore other deployment scenarios later."]
    fields = build_summary(pages, abstract="", paper_type="experimental", datasets_used=[])
    assert fields["results"]["needs_review"]
    assert fields["results"]["review_reason"]
    assert "95.0% accuracy" in fields["results"]["text"]


def test_fields_keep_whole_sentences_up_to_the_limit():
    long_method = " ".join(f"The proposed model applies transformation step number {i} to every flow record." for i in range(80))
    pages = ["Abstract\nWe propose a detector.\n3. Methodology\n" + long_method]
    method = build_summary(pages, paper_type="experimental", datasets_used=[])["methodology"]["text"]
    assert 2000 < len(method) <= MAX_FIELD_CHARS
    assert method.endswith("flow record.")


# ---------------------------------------------------------------- surveys
def test_surveys_fill_what_fits_and_mark_the_rest_not_applicable():
    pages = ["Abstract\nIntrusion detection research is fragmented across many venues and methods.\n"
             "1. Introduction\nThis survey reviews deep learning methods for intrusion detection published since 2016. "
             "The main contributions of this survey are a taxonomy and a comparison of public datasets.",
             "7. Conclusion\nA limitation of this survey is that it covers only English-language papers. "
             "Future research should study explainable detectors for encrypted traffic."]
    fields = build_summary(pages, abstract="", paper_type="survey", datasets_used=["NSL-KDD"])
    for key in ("methodology", "datasets", "experimental_setup", "results"):
        assert fields[key]["text"] == NOT_APPLICABLE_SURVEY, key
    assert "taxonomy" in fields["contribution"]["text"]
    assert "English-language" in fields["limitations"]["text"]
    assert "explainable detectors" in fields["future_work"]["text"]
    assert fields["research_problem"]["text"] != NOT_REPORTED


# ---------------------------------------------------------------- the stored summaries of the collection
@pytest.fixture(scope="module")
def stored():
    db = SessionLocal()
    try:
        rows = db.query(PaperAnalysis, Paper.paper_type).join(Paper, Paper.paper_id == PaperAnalysis.paper_id).all()
        yield [(a, t) for a, t in rows]
    finally:
        db.close()


COLUMNS = {"research_problem": "research_problem", "contribution": "contribution", "methodology": "methodology",
           "datasets": "dataset", "experimental_setup": "experimental_setup", "results": "findings_results",
           "limitations": "limitations", "future_work": "future_scope"}


def test_collection_summaries_never_cite_related_work_or_references(stored):
    reference_like = re.compile(r'\bvol\.\s*\d|\bpp\.\s*\d|\bIn Proceedings\b|https?://|\bdoi\b', re.IGNORECASE)
    assert len(stored) == 164
    for a, _ in stored:
        for key, col in COLUMNS.items():
            assert not reference_like.search(getattr(a, col) or ""), (a.paper_id, key)
            if key != "datasets":  # dataset names may only be locatable in the reference list (flagged)
                refs = a.field_sources[key]["refs"]
                assert not any(r["section"] in ("Related Work", "References") for r in refs), (a.paper_id, key)


def test_collection_filled_fields_have_page_references(stored):
    for a, _ in stored:
        for key, col in COLUMNS.items():
            text = getattr(a, col)
            assert text, (a.paper_id, key)
            if text not in (NOT_REPORTED, NOT_APPLICABLE_SURVEY):
                assert a.field_sources[key]["refs"], (a.paper_id, key)
            assert len(text) <= MAX_FIELD_CHARS + 10


def test_collection_surveys(stored):
    surveys = [a for a, t in stored if t == "survey"]
    assert surveys
    for a in surveys:
        for col in ("methodology", "dataset", "experimental_setup", "findings_results"):
            assert getattr(a, col) == NOT_APPLICABLE_SURVEY
        assert a.research_problem != NOT_REPORTED


def test_summary_api_returns_fields_with_pages_and_flags():
    data = client.get("/api/papers/paper_050/summary").json()
    assert [f["key"] for f in data["fields"]] == KEYS
    assert data["summary"]["contribution"]
    for f in data["fields"]:
        assert f["status"] in ("reported", "not_reported", "not_applicable")
        if f["status"] == "reported":
            assert f["page_refs"] and "page_number" in f["page_refs"][0]
        if f["needs_review"]:
            assert f["review_reason"]
