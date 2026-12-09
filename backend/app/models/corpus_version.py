from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime
from backend.app.database import Base


class CorpusVersion(Base):
    """A snapshot of the paper collection, recorded whenever its papers or passages change."""
    __tablename__ = "corpus_versions"

    version_id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    paper_count = Column(Integer, nullable=False)
    passage_count = Column(Integer, nullable=False)
    manifest_sha256 = Column(String(64), nullable=True)
