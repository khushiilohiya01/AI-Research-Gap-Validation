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


# ---------------------------------------------------------------- table text, snippets, wider detection
from backend.app.services.summary_fields import card_snippet, looks_like_table, looks_like_table_line, stands_alone


def test_table_rows_and_column_headers_are_not_prose():
    assert looks_like_table_line("Class TP Rate FP Rate F-Measure")
    assert looks_like_table_line("Normal 0.852 0 0.920")
    assert looks_like_table("Class TP Rate FP Rate F-Measure Normal 0.852 0 0.920 Intrusion 1 0.148 0.935")
    assert not looks_like_table_line("achieved 99.2% and 98.1%")
    assert not looks_like_table("The proposed model achieved 99.2% accuracy and 98.1% recall on NSL-KDD.")


def test_table_text_never_reaches_a_field():
    pages = list(PAPER)
    pages[2] = pages[2].replace("5. Results\n", "5. Results\nClass TP Rate FP Rate F-Measure\nNormal 0.852 0 0.920\n"
                                                "Intrusion 1 0.148 0.935\n")
    for f in summary(pages=pages).values():
        assert "0.852" not in f["text"] and "TP Rate" not in f["text"]


def test_snippet_uses_contribution_then_abstract_and_never_opens_without_context():
    assert card_snippet("We propose X for IoT intrusion detection using graphs.", "Ignored abstract sentence here.") \
        .startswith("We propose X")
    snip = card_snippet("Not found in the paper.",
                        "The latter is particularly important for real-time detection systems. "
                        "Intrusion detection in SDN controllers is hard to scale to large networks. "
                        "We propose a lightweight detector for the controller.")
    assert snip.startswith("Intrusion detection in SDN")
    assert not stands_alone("It improves the detection rate of the classifier considerably.")
    assert stands_alone("This paper proposes an autoencoder for zero-day detection.")


def test_methodology_falls_back_to_proposed_method_when_section_reports_results():
    pages = list(PAPER)
    pages[1] = pages[1].replace(
        "3. Methodology\nThe proposed model stacks two convolutional layers and one LSTM layer. "
        "We train the network on normalised flow features extracted from each connection.",
        "3. Methodology\nThe results show a similar detection trend across all attack classes. "
        "Accuracy reached 97.1% on the held-out data in every run of the experiment.")
    field = summary(pages=pages)["methodology"]
    assert "We propose a hybrid CNN-LSTM model" in field["text"]
    assert "similar detection trend" not in field["text"]
    assert field["needs_review"]


def test_missing_wording_is_not_found():
    assert NOT_REPORTED == "Not found in the paper."


def test_unlisted_dataset_named_in_the_paper_is_detected():
    pages = [p.replace("CIC-IDS2017", "S7Comm-Plant") for p in PAPER]
    pages[2] = pages[2].replace("4. Experimental Setup\n", "4. Experimental Setup\nWe use the S7Comm-Plant dataset captured from a real plant. ")
    field = summary(pages=pages, abstract=ABSTRACT.replace("CIC-IDS2017", "our plant traffic"), datasets_used=[])["datasets"]
    assert "S7Comm-Plant" in field["text"]
    assert field["needs_review"]


def test_loose_limitation_and_future_cues_in_conclusion_are_flagged():
    pages = list(PAPER)
    pages[3] = pages[3].replace(
        "A limitation of this study is that it was evaluated on a single dataset only. "
        "In future work, we plan to evaluate the model on encrypted traffic captures.",
        "However, the detector was trained only on wired traffic from one network. "
        "The model will be extended to wireless sensor networks and edge gateways.")
    fields = summary(pages=pages)
    assert "trained only on wired traffic" in fields["limitations"]["text"] and fields["limitations"]["needs_review"]
    assert "will be extended" in fields["future_work"]["text"] and fields["future_work"]["needs_review"]


# ---------------------------------------------------------------- tables, headings, background, protocols
from backend.app.services.summary_fields import is_background, is_protocol_name, summary_heading, table_key_figures

TABLE_PAGE = ("TABLE V.\nEVALUATION CRITERIA DERIVED FROM METHODS APPLIED\nmethod\nRandom\nforest\nNeural\nnetwork\n"
              "CA Accuracy\n99.65\n99.88\nPrecision\n99.6\n99.9\nEA error classifier\n0.35\n0.12\n"
              "DR Accuracy of\ndetection\n96.93\n97.91\nFAR, False alert rate\n0.0042\n0.0031\nAUC\n99.8\n99.99\n"
              "Time of building\nmodel\n0.78\n0.74\nFig. 3. Accuracy obtained.\n")


def test_table_key_figures_take_the_best_value_per_metric():
    figs = {f["metric"]: f for f in table_key_figures(["intro", TABLE_PAGE])}
    assert figs["accuracy"]["value"] == "99.88%" and figs["accuracy"]["table"] == "Table V" and figs["accuracy"]["page"] == 2
    assert figs["precision"]["value"] == "99.9%"
    assert figs["detection rate"]["value"] == "97.91%"
    assert figs["FAR"]["value"] == "0.0031"  # lower is better
    assert figs["AUC"]["value"] == "99.99%"
    assert "error" not in figs and all(f["value"] != "0.74" for f in figs.values())  # error and time rows skipped


def test_results_found_only_in_tables_are_key_figures_flagged_for_checking():
    pages = list(PAPER)
    pages[2] = ("4. Experimental Setup\nThe experiments use Python with TensorFlow on a single NVIDIA GPU.\n"
                "5. Evaluation\nThe proposed model is compared with three classifiers on every attack class.\n" + TABLE_PAGE)
    field = summary(pages=pages, abstract="Intrusion detection systems struggle to detect attacks in encrypted IoT traffic. "
                                         "We propose a hybrid CNN-LSTM model for IoT intrusion detection.")["results"]
    assert field["text"].startswith("Key figures: 99.88% accuracy, 99.9% precision")
    assert "(Table V, p. 3)" in field["text"]
    assert "Normal" not in field["text"] and "0.0042" not in field["text"]  # no raw table text
    assert field["needs_review"] and {"page": 3, "section": "Table V"} in field["refs"]


def test_more_heading_names_open_results_and_experiment_sections():
    for line in ["III. EVALUATION OF THE RESULTS", "V. EVALUATION", "Performance evaluation", "4 Simulation",
                 "6.2 Comparison with existing methods", "B. Results of classifier algorithms", "EVALUATION"]:
        assert summary_heading(line) == "Results", line
    assert summary_heading("Experiments and discussion") == "Experiments"
    for line in ["The results", "Analysis", "and the results", "COMPARISON OF NUMERICAL ACCURACY OF OBTAINED"]:
        assert summary_heading(line) is None, line


def test_methodology_prefers_own_work_over_textbook_background():
    assert is_background("The Gini index is a suitable selection criterion for decision trees.")
    assert is_background("This algorithm was designed for qualitative variables in the original work.")
    assert not is_background("In this paper, we applied Pearson correlation and mutual information.")
    pages = list(PAPER)
    pages[1] = pages[1].replace(
        "3. Methodology\n",
        "3. Methodology\nThe random forest is an ensemble of decision trees built on bootstrap samples. "
        "The Gini index is a common splitting criterion for such trees [12]. ")
    text = summary(pages=pages)["methodology"]["text"]
    assert text.startswith("The proposed model stacks two convolutional layers")
    assert "Gini index" not in text


def test_protocol_names_are_not_datasets():
    for name in ["Modbus-RTU", "S7", "HTTP", "TCP", "MQTT", "Modbus TCP", "DNS"]:
        assert is_protocol_name(name), name
    assert not is_protocol_name("S7Comm-Plant") and not is_protocol_name("CIC-IDS2017")
    pages = [p.replace("CIC-IDS2017", "Modbus-RTU") for p in PAPER]
    pages[2] = pages[2].replace("4. Experimental Setup\n", "4. Experimental Setup\nWe use the Modbus-RTU dataset and the HTTP dataset. ")
    field = summary(pages=pages, abstract=ABSTRACT.replace("CIC-IDS2017", "industrial traffic"), datasets_used=[])["datasets"]
    assert "Modbus-RTU," not in field["text"] and field["text"] != "Modbus-RTU, HTTP"


# ---- sentence filters and fallbacks used for every paper ----
from backend.app.services.summary_fields import about_other_work, bad_sentence, table_key_figures  # noqa: E402


@pytest.mark.parametrize("text, field", [
    ("In this section, we discuss the proposed architecture in detail.", "methodology"),
    ("The rest of the paper is organized as follows.", "contribution"),
    ("The proposed model combines the following components:", "methodology"),
    ("Prior studies [3], [4], [7] used deep autoencoders for anomaly detection.", "methodology"),
    ("The proposed model achieved 99.1% accuracy and 0.98 F1-score on the test set.", "methodology"),
    ("False positives (FP) refer to normal records classified as attacks.", "experimental_setup"),
])
def test_bad_sentences_are_dropped(text, field):
    assert bad_sentence(text, field)


@pytest.mark.parametrize("text, field", [
    ("We train the proposed CNN with TensorFlow on an NVIDIA RTX 3080 GPU for 50 epochs.", "experimental_setup"),
    ("The proposed model stacks two convolutional layers and one LSTM layer.", "methodology"),
    ("Our model reaches 98.2% accuracy on CIC-IDS2017.", "results"),
])
def test_good_sentences_are_kept(text, field):
    assert bad_sentence(text, field) is None


def test_own_work_with_a_citation_is_not_other_work():
    assert not about_other_work("We use the CICFlowMeter tool [12] to extract 80 flow features.")
    assert about_other_work("Smith et al. [4] reached 99.1% accuracy with a random forest.")


def _paper_with_closing(closing):
    return [
        "A Lightweight IDS\nAbstract\nWe propose a lightweight CNN for IoT intrusion detection.\n1. Introduction\n"
        "IoT networks face attacks that existing detectors miss. We propose a lightweight CNN.",
        "2. Methodology\nThe proposed CNN uses three convolutional layers on flow features.\n"
        "3. Results\nThe proposed CNN reaches 97.5% accuracy on CIC-IDS2017.",
        "4. Conclusion\nWe presented a lightweight CNN for IoT intrusion detection. " + closing + "\nReferences\n[1] A. B. Paper.",
    ]


def test_limitation_from_conclusion_is_used_and_flagged():
    s = build_summary(_paper_with_closing(
        "However, our model was only tested on a single dataset, so its generality is not yet known."),
        "We propose a lightweight CNN for IoT intrusion detection.", "experimental", "CIC-IDS2017")
    assert "only tested on a single dataset" in s["limitations"]["text"]
    assert s["limitations"]["needs_review"] and s["limitations"]["review_reason"]


def test_future_work_cues_in_conclusion():
    for closing in ["Future works include testing on encrypted traffic.",
                    "Further analysis is required to handle encrypted traffic."]:
        s = build_summary(_paper_with_closing(closing), "We propose a lightweight CNN.", "experimental", "CIC-IDS2017")
        assert "encrypted traffic" in s["future_work"]["text"], closing


def test_other_papers_limitations_are_not_ours():
    s = build_summary(_paper_with_closing(
        "Existing detectors suffer from a lack of labelled data and perform poorly on rare attacks."),
        "We propose a lightweight CNN.", "experimental", "CIC-IDS2017")
    assert s["limitations"]["text"] == NOT_REPORTED


def test_table_with_one_cell_per_line_takes_the_proposed_row():
    page = ("Table 1. Comparison of models.\nModel\nAccuracy (%)\nPrecision (%)\nFAR (%)\n"
            "Traditional ML\n91.2\n89.5\n6.8\nCNN\n94.6\n93.1\n4.9\nProposed Hybrid CNN-RNN\n98.9\n98.2\n1.6\n"
            "The proposed model clearly outperforms the baselines in every metric shown above.")
    figs = {f["metric"]: f["value"] for f in table_key_figures([page])}
    assert figs.get("accuracy") == "98.9%" and figs.get("FAR") == "1.6%", figs
