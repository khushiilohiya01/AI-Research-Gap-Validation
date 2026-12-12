import csv

import pymupdf
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models.paper import Paper
from backend.app.services import ingestion
from backend.app.services.ingestion import (
    MANIFEST_FIELDS,
    PaperIngestionService,
    file_sha256,
    find_publication_year,
)

BODY = [
    "Abstract",
    "We propose a deep learning intrusion detection system and evaluate it on network traffic.",
    "1. Introduction",
    "Intrusion detection protects computer networks from attacks.",
]


def make_pdf(path, lines):
    doc = pymupdf.open()
    page = doc.new_page()
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=11)
        y += 18
    doc.save(str(path))
    return path


@pytest.fixture
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "input"
    d.mkdir()
    return d


def write_manifest(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in MANIFEST_FIELDS})


def test_manifest_values_win_over_pdf_extraction(db, data_dir, monkeypatch):
    pdf = make_pdf(data_dir / "paper.pdf", [
        "An Extracted Heading That Is Not The Real Title",
        "Published: 2019",
        "DOI: 10.1234/extracted.1",
    ] + BODY)
    write_manifest(data_dir.parent / "manifest.csv", [{
        "file_name": "paper.pdf", "title": "Verified Manifest Title", "authors": "Ada Author; Bo Author",
        "doi": "10.9999/manifest.1", "venue": "Test Journal", "publication_year": "2024",
        "publication_month": "5", "paper_type": "survey", "datasets_used": "NSL-KDD; UNSW-NB15",
        "keywords": "intrusion detection; deep learning", "sha256": file_sha256(pdf), "verified_by": "doi",
    }])

    results = PaperIngestionService(data_dir=data_dir).ingest_dataset(db)

    assert results["ingested"] == 1 and results["from_manifest"] == 1
    p = db.query(Paper).one()
    assert p.title == "Verified Manifest Title"
    assert p.authors == "Ada Author; Bo Author"
    assert p.doi == "10.9999/manifest.1"
    assert (p.venue, p.publication_year, p.publication_month, p.paper_type) == ("Test Journal", 2024, 5, "survey")
    assert p.datasets_used == ["NSL-KDD", "UNSW-NB15"]
    assert p.keywords == ["intrusion detection", "deep learning"]
    assert p.file_hash == file_sha256(pdf)
    assert p.metadata_provenance["metadata_source"] == "manifest"


def test_manifest_row_is_ignored_when_the_file_content_changed(db, data_dir):
    pdf = make_pdf(data_dir / "paper.pdf", ["A Real Paper Title About Intrusion Detection", "Published: 2021"] + BODY)
    write_manifest(data_dir.parent / "manifest.csv", [{
        "file_name": "paper.pdf", "title": "Title Of A Different File", "publication_year": "2024", "sha256": "0" * 64,
    }])

    results = PaperIngestionService(data_dir=data_dir).ingest_dataset(db)

    assert results["from_manifest"] == 0 and results["manifest_mismatches"]
    assert db.query(Paper).one().publication_year == 2021
    assert db.query(Paper).one().file_hash == file_sha256(pdf)


def test_downloaded_accessed_and_retrieved_dates_are_ignored():
    assert find_publication_year(
        "Downloaded from orbit.dtu.dk on: Sep 15, 2026\n"
        "Hybrid Deep Learning: An Efficient Reconnaissance Detection Mechanism\n"
        "Published in: IEEE Access\nPublication date: 2020\n") == 2020
    assert find_publication_year("Accessed: 12 March 2026\nJournal of Testing, Vol. 4, 2019\n") == 2019
    assert find_publication_year("Retrieved 2025-01-02 from https://example.org\n© 2021 The Authors\n") == 2021
    # a date that only appears on a "Downloaded on" line gives no year at all
    assert find_publication_year("Downloaded on 2026\nA Title Without Any Date\n") is None


def test_reference_list_and_citation_years_are_ignored():
    text = ("Deep Intrusion Detection\n"
            "Prior work (Smith, 2014) used KDD Cup 99 [3].\n"
            "Received: 3 March 2022 Accepted: 9 June 2022\n"
            "REFERENCES\n"
            "[1] A. Author, Old paper, 2009.\n")
    assert find_publication_year(text) == 2022
    assert find_publication_year("Intro text by Smith et al., 2015 only\nREFERENCES\n[1] 2018 paper\n") is None


def test_downloaded_on_2026_banner_does_not_become_the_saved_year(db, data_dir):
    make_pdf(data_dir / "dtu.pdf", [
        "Downloaded from orbit.dtu.dk on: Sep 15, 2026",
        "A Hybrid Deep Learning Detection Mechanism For Software Defined Networks",
        "Published in: IEEE Access",
        "Publication date: 2020",
    ] + BODY)

    PaperIngestionService(data_dir=data_dir).ingest_dataset(db)

    assert db.query(Paper).one().publication_year == 2020


def test_years_outside_2016_2026_are_rejected_and_reported(db, data_dir):
    make_pdf(data_dir / "old.pdf", ["A Hybrid Intrusion Detection Method From Long Ago", "© 2014 Elsevier B.V."] + BODY)

    results = PaperIngestionService(data_dir=data_dir).ingest_dataset(db)

    assert db.query(Paper).count() == 0
    assert results["ingested"] == 0
    assert results["rejected_years"][0]["file"] == "old.pdf" and results["rejected_years"][0]["year"] == 2014


def test_duplicate_file_content_is_refused_by_sha256(db, data_dir):
    lines = ["A Convolutional Intrusion Detection System For IoT", "Published: 2023"] + BODY
    make_pdf(data_dir / "a_original.pdf", lines)
    (data_dir / "b_copy.pdf").write_bytes((data_dir / "a_original.pdf").read_bytes())

    results = PaperIngestionService(data_dir=data_dir).ingest_dataset(db)

    assert results["ingested"] == 1
    assert [p.file_name for p in db.query(Paper)] == ["a_original.pdf"]
    assert results["duplicates"] == [{"file": "b_copy.pdf", "duplicate_of": "paper_001", "by": "sha256"}]


def test_duplicate_doi_is_refused_even_when_the_files_differ(db, data_dir):
    make_pdf(data_dir / "a_publisher.pdf", ["A Transformer Intrusion Detection Model", "Published: 2024",
                                            "https://doi.org/10.5555/IDS.2024.42"] + BODY)
    make_pdf(data_dir / "b_author_copy.pdf", ["A Transformer Intrusion Detection Model (Author Copy)", "Published: 2024",
                                              "DOI: 10.5555/ids.2024.42"] + BODY)

    results = PaperIngestionService(data_dir=data_dir).ingest_dataset(db)

    assert results["ingested"] == 1
    assert [p.file_name for p in db.query(Paper)] == ["a_publisher.pdf"]
    assert results["duplicates"][0]["file"] == "b_author_copy.pdf"
    assert results["duplicates"][0]["by"] == "doi" and results["duplicates"][0]["duplicate_of"] == "paper_001"


def test_skipped_papers_get_their_file_hash_backfilled(db, data_dir):
    pdf = make_pdf(data_dir / "known.pdf", ["A Known Intrusion Detection Paper Title", "Published: 2022"] + BODY)
    db.add(Paper(paper_id="paper_001", title="Known", normalized_title="known", publication_year=2022,
                 local_file_path=str(pdf), file_name="known.pdf"))
    db.commit()

    results = PaperIngestionService(data_dir=data_dir).ingest_dataset(db)

    assert results["skipped"] == 1
    assert db.query(Paper).one().file_hash == file_sha256(pdf)


def test_abstract_fixes_survive_reingesting_from_the_pdf(db, data_dir):
    # the PDF's own abstract is wrong; data/abstract_fixes.csv holds the verified one
    pdf = make_pdf(data_dir / "paper.pdf", ["A Paper Title", "Published: 2024"] + BODY)
    write_manifest(data_dir.parent / "manifest.csv", [{
        "paper_id": "paper_042", "file_name": "paper.pdf", "title": "A Paper Title",
        "publication_year": "2024", "paper_type": "experimental", "sha256": file_sha256(pdf), "verified_by": "doi",
    }])
    fixed = "The verified abstract, recovered from OpenAlex because the PDF has none."
    with open(data_dir.parent / "abstract_fixes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["paper_id", "problem", "source", "abstract"])
        w.writerow(["paper_042", "empty", "OpenAlex by DOI 10.9999/x", fixed])

    service = PaperIngestionService(data_dir=data_dir)
    service.ingest_dataset(db)
    p = db.query(Paper).one()
    assert p.abstract == fixed
    assert p.metadata_provenance["abstract_source"] == "OpenAlex by DOI 10.9999/x"

    # re-ingesting from the PDF keeps the fix
    service.ingest_dataset(db, reprocess_existing=True)
    db.refresh(p)
    assert p.abstract == fixed

    # and reloading the manifest onto an existing paper restores it
    p.abstract = "extracted text that is wrong"
    db.commit()
    results = service.apply_manifest_to_existing(db)
    db.refresh(p)
    assert p.abstract == fixed
    assert any(c["field"] == "abstract" for c in results["changes"])
