from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, JSON
from backend.app.database import Base

class GapValidationRun(Base):
    __tablename__ = "gap_validation_runs"

    validation_id = Column(String(64), primary_key=True, index=True)
    source_paper_id = Column(String(64), nullable=False, index=True)
    gap_statement = Column(Text, nullable=False)
    candidate_paper_ids = Column(JSON, nullable=False)  # Papers published after source paper
    status = Column(String(64), nullable=False)  # Addressed, Partially addressed, Not demonstrated in the available papers, Insufficient/contradictory evidence
    rationale = Column(Text, nullable=False)
    supporting_evidence = Column(JSON, nullable=True)  # Passages from later papers
    contradictory_evidence = Column(JSON, nullable=True)
    confidence_coverage_notes = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
