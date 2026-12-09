from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, JSON, ForeignKey
from sqlalchemy.orm import relationship
from backend.app.database import Base

class PaperAnalysis(Base):
    __tablename__ = "paper_analyses"

    analysis_id = Column(String(64), primary_key=True, index=True)
    paper_id = Column(String(64), ForeignKey("papers.paper_id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    model_version = Column(String(64), default="grounded-v1")
    research_problem = Column(Text, nullable=True)
    contribution = Column(Text, nullable=True)
    methodology = Column(Text, nullable=True)
    dataset = Column(Text, nullable=True)
    experimental_setup = Column(Text, nullable=True)
    findings_results = Column(Text, nullable=True)
    limitations = Column(Text, nullable=True)
    future_scope = Column(Text, nullable=True)
    citations_evidence = Column(JSON, nullable=True)  # References with page/chunk links
    # per field: {"refs": [{"page", "section"}], "needs_review": bool, "review_reason": str}
    field_sources = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    paper = relationship("Paper", back_populates="analysis")
