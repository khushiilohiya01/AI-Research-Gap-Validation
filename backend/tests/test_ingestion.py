import shutil

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.app.database import Base
from backend.app.models.chunk import PaperSectionChunk
from backend.app.models.paper import Paper
from backend.app.services.ingestion import PaperIngestionService


def test_new_pdfs_get_fresh_ids_and_existing_papers_are_untouched(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    data_dir = tmp_path / "input"
    data_dir.mkdir()
    # two different papers: an identical copy would now be refused as a duplicate
    real_pdfs = sorted(settings.DATA_INPUT_DIR.glob("*.pdf"))[:2]
    # "a_existing.pdf" sorts first, so the old position-based ids would have given the new file paper_002
    shutil.copy(real_pdfs[0], data_dir / "a_existing.pdf")
    shutil.copy(real_pdfs[1], data_dir / "b_new.pdf")

    db.add(Paper(paper_id="paper_002", title="Curated title", normalized_title="curated title",
                 publication_year=2024, local_file_path=str(data_dir / "a_existing.pdf"), file_name="a_existing.pdf"))
    db.add(PaperSectionChunk(chunk_id="paper_002_chk_0001", paper_id="paper_002", section_name="Abstract",
                             page_number=1, chunk_text="Hand-checked passage."))
    db.commit()

    results = PaperIngestionService(data_dir=data_dir).ingest_dataset(db)

    assert results["skipped"] == 1 and results["ingested"] == 1 and results["failed"] == 0
    assert results["new_papers"] == [{"paper_id": "paper_003", "file": "b_new.pdf"}]
    existing = db.query(Paper).filter(Paper.paper_id == "paper_002").one()
    assert existing.title == "Curated title" and existing.publication_year == 2024
    assert [c.chunk_text for c in db.query(PaperSectionChunk).filter(PaperSectionChunk.paper_id == "paper_002")] == ["Hand-checked passage."]
    assert db.query(PaperSectionChunk).filter(PaperSectionChunk.paper_id == "paper_003").count() > 0


def test_section_headings_are_whole_lines_not_mentions():
    from backend.app.services.ingestion import detect_section_heading as h
    assert h("4. Experimental Settings") == "Experiments"
    assert h("V. CONCLUSION AND FUTURE WORK") == "Future Scope"
    assert h("Discussion and future directions") == "Future Scope"
    assert h("3.2 Proposed Framework") == "Methodology"
    assert h("REFERENCES") == "References"
    assert h("Table 3: Dataset statistics") is None
    assert h("UNSW-NB15") is None  # a table cell, not a heading
    assert h("approach") is None  # wrapped sentence fragment
    assert h("The dataset used in this study is described below.") is None


def test_analysis_fields_never_invent_text_or_borrow_other_work():
    from backend.app.services.ingestion import NOT_FOUND
    from backend.app.services.summary_fields import build_summary
    pages = [
        "Some opening text about networks that is long enough to count.",
        "2. Related Work\nSmith et al. [4] reached 99.1% accuracy on NSL-KDD. A limitation of their model is overfitting.",
        "6. Conclusion\nTraditional IDS systems fail to detect novel attacks in practice. In future work, we plan to evaluate the model on encrypted traffic.",
    ]
    fields = build_summary(pages, abstract="", paper_type="experimental", datasets_used=[])
    assert fields["experimental_setup"]["text"] == NOT_FOUND
    assert fields["limitations"]["text"] == NOT_FOUND  # only other work's drawbacks are mentioned
    assert "encrypted traffic" in fields["future_work"]["text"]
    assert "NSL-KDD" not in fields["datasets"]["text"]  # named only in related work
    assert "99.1" not in fields["results"]["text"]
