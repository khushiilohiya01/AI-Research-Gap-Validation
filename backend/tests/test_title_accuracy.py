import pytest
import re
from backend.app.database import SessionLocal
from backend.app.models.paper import Paper
from backend.app.services.ingestion import VERIFIED_TITLES, clean_extracted_title, to_smart_title_case

def test_all_dataset_titles_accurate():
    db = SessionLocal()
    papers = db.query(Paper).all()
    from backend.app.config import settings
    pdf_count = len(list(settings.DATA_INPUT_DIR.glob("*.pdf")))
    assert len(papers) == pdf_count, f"Expected {pdf_count} papers in database (one per PDF), found {len(papers)}"

    for p in papers:
        t = p.title
        # 1. No arXiv identifiers as titles
        assert not re.search(r'arxiv:\s*\d+\.\d+', t, re.IGNORECASE), f"Paper {p.paper_id} has arXiv ID in title: {t}"
        # 2. No raw file stems as titles
        assert not re.search(r'^\d+\.\d+v\d+', t), f"Paper {p.paper_id} has raw stem as title: {t}"
        # 3. No author or affiliation concatenated
        assert "National Technical University" not in t, f"Paper {p.paper_id} has affiliation in title: {t}"
        assert "Kharkiv Polytechnic" not in t, f"Paper {p.paper_id} has affiliation in title: {t}"
        # 4. No Turkish secondary title appended
        assert "DERİN ÖĞRENME" not in t, f"Paper {p.paper_id} has secondary Turkish title: {t}"
        # 5. No duplicated title strings or journal banners
        assert "Iraqi Journal" not in t, f"Paper {p.paper_id} has journal name in title: {t}"
        assert "System in IoMT System in IoMT" not in t, f"Paper {p.paper_id} has duplicated title: {t}"
        assert "Ingénierie des Systèmes" not in t, f"Paper {p.paper_id} has journal name in title: {t}"
        assert "Computers Security Towards" not in t, f"Paper {p.paper_id} has journal prepended: {t}"
        assert "Theoretical Computer Science anomaly" not in t, f"Paper {p.paper_id} has journal prepended: {t}"
        # 6. No section headers in title
        assert not t.endswith("ABSTRACT"), f"Paper {p.paper_id} ends with ABSTRACT: {t}"
        assert "Introduction 1." not in t, f"Paper {p.paper_id} contains section header in title: {t}"
        # 7. No broken ligatures
        assert "Ef cient" not in t, f"Paper {p.paper_id} has broken ligature: {t}"
        # 8. Reasonable length
        assert len(t.split()) >= 3, f"Paper {p.paper_id} has too few words: {t}"

def test_clean_extracted_title_utility():
    assert clean_extracted_title("Computers & Security Towards DDoS attack detection using deep learning approach") == "Towards DDoS attack detection using deep learning approach"
    assert clean_extracted_title("A REVIEW STUDY ON THE DEVELOPMENT OF LSTM-BASED INTRUSION DETECTION SYSTEM IN CLOUD COMPUTING ENVIRONMENTS ABSTRACT") == "A Review Study on the Development of LSTM-Based Intrusion Detection System in Cloud Computing Environments"
    assert clean_extracted_title("Hybrid Deep Learning: An Ef cient Reconnaissance and Surveillance Detection Mechanism in SDN") == "Hybrid Deep Learning: An Efficient Reconnaissance and Surveillance Detection Mechanism in SDN"
