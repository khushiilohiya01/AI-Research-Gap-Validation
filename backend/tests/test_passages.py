"""Passage text cleaning, splitting, section-filtered passage search and corpus versions."""
import re
from collections import Counter

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base, SessionLocal
from backend.app.main import app
from backend.app.models.chunk import PaperSectionChunk
from backend.app.models.paper import Paper
from backend.app.models.corpus_version import CorpusVersion
from backend.app.services.ingestion import (
    PASSAGE_TARGET_CHARS,
    PaperIngestionService,
    build_passages,
    split_passage_spans,
    strip_running_headers,
)
from backend.app.services.vector_index import hybrid_index

client = TestClient(app)


TOPICS = ["convolutional networks", "recurrent models", "autoencoders", "random forests", "graph networks",
          "federated training", "transformers", "feature selection"]


def body(page_no):
    """Ten lines of page-specific text, like a real page body."""
    topic = TOPICS[page_no % len(TOPICS)]
    return "\n".join([
        f"Section {page_no} opens with {topic} applied to network traffic.",
        f"Prior work on {topic} reported mixed detection rates.",
        "The page number 7 inside a sentence is real content." if page_no == 2 else f"We tune {topic} carefully.",
        f"Table {page_no} lists the {topic} settings.",
        "2019" if page_no == 3 else f"Training {topic} took {page_no} hours.",
        f"Results for {topic} are discussed next.",
        f"The {topic} baseline is compared with ours.",
        f"Errors of {topic} come mostly from rare classes.",
        f"In short, {topic} help on this benchmark.",
        f"Page {page_no} ends with a remark on {topic}.",
    ])


def journal_pages(n=6):
    return [
        "\n".join([f"Electronics 2019, 8, {1200 + p}", "Smith et al.: Deep Intrusion Detection",
                   body(p), f"{p}"])
        for p in range(1, n + 1)
    ]


def words(text):
    return re.sub(r"\s+", "", text)


# ---------------------------------------------------------------- headers / footers
def test_running_headers_and_page_numbers_are_removed():
    cleaned, removed = strip_running_headers(journal_pages())
    for p, page in enumerate(cleaned[1:], start=2):
        assert "Electronics 2019" not in page
        assert "Smith et al." not in page
        assert not re.search(rf"^\s*{p}\s*$", page, re.M), "page number left"
    assert "Electronics 2019, 8, 1205" in removed
    assert "5" in removed


def test_real_content_is_kept():
    pages = journal_pages()
    cleaned, _ = strip_running_headers(pages)
    for p, page in enumerate(cleaned, start=1):
        # every body line survives, including first/last lines and a lone number in the text
        for line in body(p).split("\n"):
            assert line in page.split("\n"), (p, line)


def test_first_page_keeps_its_title_line():
    pages = ["Deep Intrusion Detection\n" + body(1)] + [f"Deep Intrusion Detection\n{body(p)}" for p in range(2, 6)]
    cleaned, _ = strip_running_headers(pages)
    assert cleaned[0].startswith("Deep Intrusion Detection")
    assert "Deep Intrusion Detection" not in cleaned[1]


def test_short_documents_are_left_alone():
    pages = ["Header\nText one.\n1", "Header\nText two.\n2"]
    assert strip_running_headers(pages)[0] == pages


# ---------------------------------------------------------------- splitting
LONG_TEXT = " ".join(
    f"Sentence {i} describes the intrusion detection experiment, e.g. the CNN model of Smith et al. in Fig. {i}."
    for i in range(1, 80)
)


def test_split_covers_all_text_and_ends_at_sentences():
    spans = split_passage_spans(LONG_TEXT)
    assert len(spans) > 3
    assert spans[0][0] == 0 and spans[-1][1] == len(LONG_TEXT)
    for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
        assert s2 <= e1, "gap between passages"
        assert s2 < e1, "consecutive passages should overlap"
    for s, e in spans:
        piece = LONG_TEXT[s:e].strip()
        assert piece.startswith("Sentence ") and piece.endswith("."), piece[-40:]
        assert len(piece) <= PASSAGE_TARGET_CHARS + 300


def test_no_text_lost_when_splitting_pages():
    pages = [body(p) + "\n" + LONG_TEXT.replace("Sentence ", f"P{p} sentence ") for p in range(1, 4)]
    passages, _ = build_passages(pages)
    cleaned, _ = strip_running_headers(pages)
    joined = " ".join(p["text"] for p in passages)
    # every sentence and line of the cleaned text is in some passage
    for page in cleaned:
        for line in page.split("\n"):
            for sentence in re.split(r"(?<=\.) (?=P\d sentence)", line):
                assert sentence.strip() in joined, sentence
    # character for character, passages hold at least the whole cleaned text (overlap repeats a little)
    have, want = Counter(words(joined)), Counter(words("".join(cleaned)))
    assert not want - have
    assert sum(have.values()) < 1.3 * sum(want.values())
    assert all(len(p["text"]) <= 2000 for p in passages)


def test_passages_keep_section_and_page():
    pages = ["Abstract\nWe study intrusion detection.\n1. Introduction\nNetworks face attacks.",
             "3. Methodology\nWe train a CNN. It has three layers.",
             "The CNN continues on this page.\n4. Results\nAccuracy is 99%."]
    passages, _ = build_passages(pages)
    by_section = {p["section_name"]: p for p in passages}
    assert by_section["Abstract"]["page_number"] == 1
    assert by_section["Methodology"]["page_number"] == 2
    assert "continues on this page" in by_section["Methodology"]["text"]  # runs on over the page break
    assert by_section["Results"]["page_number"] == 3
    assert "Accuracy is 99%." in by_section["Results"]["text"]


def test_stored_passages_are_not_truncated():
    db = SessionLocal()
    try:
        assert db.query(PaperSectionChunk).filter(PaperSectionChunk.chunk_text.like("%")).count() > 0
        longest = max(len(t) for (t,) in db.query(PaperSectionChunk.chunk_text).all())
        assert longest < 4000
    finally:
        db.close()


# ---------------------------------------------------------------- section filter
def test_section_filter():
    db = SessionLocal()
    try:
        wanted = ["Methodology", "Experiments", "Results"]
        hits = hybrid_index.search_chunks_across_dataset(db, "CNN accuracy on NSL-KDD", top_k=30, sections=wanted)
        assert hits
        assert {h["section_name"] for h in hits} <= set(wanted)
        lower = hybrid_index.search_chunks_across_dataset(db, "CNN accuracy on NSL-KDD", top_k=30, sections=["results"])
        assert lower and {h["section_name"] for h in lower} == {"Results"}
    finally:
        db.close()


def test_paper_and_year_filters_on_passages():
    db = SessionLocal()
    try:
        hits = hybrid_index.search_chunks_across_dataset(db, "intrusion detection", top_k=50, year_from=2018, year_to=2019)
        assert hits
        ids = {h["paper_id"] for h in hits}
        years = {y for (y,) in db.query(Paper.publication_year).filter(Paper.paper_id.in_(ids)).all()}
        assert years <= {2018, 2019}
        some = sorted({h["paper_id"] for h in hits})[:2]
        only = hybrid_index.search_chunks_across_dataset(db, "intrusion detection", top_k=50, target_paper_ids=some,
                                                         sections=["Introduction"])
        assert only and {h["paper_id"] for h in only} <= set(some)
        assert {h["section_name"] for h in only} == {"Introduction"}
    finally:
        db.close()


# ---------------------------------------------------------------- corpus versions
@pytest.fixture
def tmp_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def make_pdf(path, title):
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate([title, "Abstract", "We propose an intrusion detection system for networks.",
                              "1. Introduction", "Intrusion detection protects networks, published 2020."]):
        page.insert_text((72, 72 + 18 * i), line, fontsize=11)
    doc.save(str(path))


def test_corpus_version_created_when_papers_are_added(tmp_path, tmp_db):
    data_dir = tmp_path / "input"
    data_dir.mkdir()
    make_pdf(data_dir / "a.pdf", "A Deep Learning Intrusion Detection Study")
    service = PaperIngestionService(data_dir=data_dir)

    first = service.ingest_dataset(tmp_db)
    assert first["ingested"] == 1
    v1 = tmp_db.query(CorpusVersion).order_by(CorpusVersion.version_id.desc()).first()
    assert v1.version_id == first["corpus_version"]
    assert v1.paper_count == 1 and v1.passage_count > 0 and v1.created_at

    # nothing new: no new version
    again = service.ingest_dataset(tmp_db)
    assert again["corpus_version"] == v1.version_id
    assert tmp_db.query(CorpusVersion).count() == 1

    make_pdf(data_dir / "b.pdf", "Federated Intrusion Detection for Networks")
    second = service.ingest_dataset(tmp_db)
    assert second["ingested"] == 1
    assert second["corpus_version"] > v1.version_id
    assert tmp_db.query(CorpusVersion).get(second["corpus_version"]).paper_count == 2


def test_status_shows_current_corpus_version():
    data = client.get("/api/ingestion/status").json()
    version = data["corpus_version"]
    assert version["version_id"] >= 1
    assert version["paper_count"] == data["indexed_papers"]
    assert version["passage_count"] == data["indexed_chunks"]
    assert len(version["manifest_sha256"]) == 64


# ---------------------------------------------------------------- section labels (shared with summaries)
from backend.app.services.ingestion import PaperIngestionService, label_lines, section_heading


def test_improved_headings_label_passages():
    assert section_heading("III. EVALUATION OF THE RESULTS") == "Results"
    assert section_heading("Experiments and discussion") == "Experiments"
    assert section_heading("5 \x07Conclusion and\xa0future work") == "Future Scope"  # Springer control characters
    pages = ["II.\nMODELING AND PROBLEM SOLVING\nWe apply two techniques to the data in this work.\n"
             "V. EVALUATION\nThe model reaches 99% accuracy on the test data set.\n"
             "References\n[1] A. Author, Some title, 2019.\nApproach\n[2] B. Author, A framework approach, 2020."]
    labels = [label for label, _ in label_lines(pages)[0]]
    assert labels[2] == "Methodology" and labels[4] == "Results"
    # everything after the last reference-list heading is References, even a wrapped "Approach" line
    assert labels[-3:] == ["References"] * 3


def _labels_of(text: str) -> dict:
    """{line: label} for a one-page paper."""
    return {line: label for line, (label, _) in zip(text.split("\n"), label_lines([text])[0])}


def test_top_level_headings_with_extra_words_open_their_section():
    text = ("1. Introduction\nIntro text.\n"
            "2. Background and Motivation\nOlder work.\n"
            "3. The Proposed Methodology\nOur method.\n"
            "4. Experimental Results and Discussion\nThe numbers.\n"
            "IV.Methodology\nnot a heading in this arabic-numbered paper.")
    labels = _labels_of(text)
    assert labels["Older work."] == "Related Work"
    assert labels["Our method."] == "Methodology"
    assert labels["The numbers."] == "Results"


def test_numbered_list_items_are_not_headings():
    text = ("3. Methodology\nWe train the model in steps:\n"
            "2. Create a Sequential Model\n"          # number does not continue 1, 2, 3
            "1. Data Pre-processing: After data collection, the input is scaled\n"  # sentence after a colon
            "Step text.")
    labels = _labels_of(text)
    assert labels["Step text."] == "Methodology"


def test_heading_without_space_after_number():
    assert section_heading("4.Methodology") == "Methodology"


def test_unrecognised_sub_heading_returns_to_its_chapter_label():
    # paper_022: "4.1 Data Preprocessing" (Dataset) must not swallow the rest of "4. Methodology"
    text = ("4.Methodology\nOverview.\n"
            "4.1 Data Preprocessing\nScaling.\n"
            "4.2 Data Splitting\nTrain and test split.\n"
            "4.3 Autoencoder Design and Training\nLayers.\n"
            "4.4 Data Preprocessing\nMore scaling.\n"
            "4.5 Limitation of the Study\nOnly one dataset.\n"   # its own title names the topic
            "4.6 Threshold Selection\nThe cut-off.")
    labels = _labels_of(text)
    assert labels["Scaling."] == "Dataset"
    assert labels["Train and test split."] == "Methodology"
    assert labels["Layers."] == "Methodology"
    assert labels["Only one dataset."] == "Limitations"
    assert labels["The cut-off."] == "Methodology"


def test_extract_abstract_stops_at_keywords_and_ignores_the_word_in_a_sentence():
    from backend.app.services.ingestion import extract_abstract
    page = ("A Title\nThis gives an abstract representation of traffic.\n"
            "Abstract\nReceived 3 May 2021\n"
            "Intrusion detection matters. We propose a hybrid model that works well.\n"
            "Keywords: IDS, deep learning\n1. Introduction\nBody.")
    assert extract_abstract(page) == "Intrusion detection matters. We propose a hybrid model that works well."


def test_relabelling_keeps_passage_text_and_follows_the_new_labels():
    pages = ["Intro text that is long enough to be a passage of its own here.\n"
             "III. EVALUATION OF THE RESULTS\nThe detector reaches 99% accuracy on every test split we tried.\n"
             "References\n[1] A. Author, A paper, 2019.\nApproach\n[2] B. Author, Another paper, 2020."]
    texts = ["Intro text that is long enough to be a passage of its own here.",
             "III. EVALUATION OF THE RESULTS\nThe detector reaches 99% accuracy on every test split we tried.",
             "References\n[1] A. Author, A paper, 2019.\nApproach\n[2] B. Author, Another paper, 2020."]
    assert PaperIngestionService.passage_labels(pages, texts) == ["General Content", "Results", "References"]


def test_section_filtered_search_returns_no_reference_entries():
    import re
    entry = re.compile(r'(?:^|\n)\s*(?:\[\d{1,3}\]|\d{1,3}\.)\s+[A-Z][^\n]{0,120}?'
                       r'(?:\b(?:19|20)\d\d\b|vol\.|pp\.|doi|Proc\.|Proceedings|Journal|Trans\.|arXiv)', re.M)
    db = SessionLocal()
    try:
        for query in ["et al. IEEE Transactions vol pp", "approach", "proceedings conference journal 2019"]:
            for sections in (["Methodology"], ["Results"]):
                hits = hybrid_index.search_chunks_across_dataset(db, query, top_k=50, sections=sections)
                for h in hits:
                    text = h.get("chunk_text") or h.get("text") or ""
                    assert len(entry.findall(text)) < 3, (query, sections, h.get("chunk_id"))
    finally:
        db.close()
