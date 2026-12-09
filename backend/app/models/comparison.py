from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, JSON, Integer
from backend.app.database import Base

class ComparisonRun(Base):
    __tablename__ = "comparison_runs"

    comparison_id = Column(String(64), primary_key=True, index=True)
    selected_paper_ids = Column(JSON, nullable=False)  # MIN_COMPARISON_PAPERS..MAX_COMPARISON_PAPERS paper IDs
    model_version = Column(String(64), default="comparison-v1")
    comparison_matrix = Column(JSON, nullable=False)  # Table rows: title, year, methodology, dataset, results, limitations, future scope
    cross_paper_synthesis = Column(JSON, nullable=False)  # findings built from the selected papers (datasets, methods, results, themes)
    comparability_notes = Column(JSON, nullable=True)  # comparability warnings/flags
    evidence_references = Column(JSON, nullable=True)  # source chunk/page links
    corpus_version = Column(Integer, nullable=True)  # corpus_versions.version_id the comparison was made on
    timestamp = Column(DateTime, default=datetime.utcnow)
