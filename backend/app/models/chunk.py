from sqlalchemy import Column, String, Integer, Text, ForeignKey
from sqlalchemy.orm import relationship
from backend.app.database import Base

class PaperSectionChunk(Base):
    __tablename__ = "paper_chunks"

    chunk_id = Column(String(128), primary_key=True, index=True)
    paper_id = Column(String(64), ForeignKey("papers.paper_id", ondelete="CASCADE"), nullable=False, index=True)
    section_name = Column(String(128), nullable=False, index=True)
    page_number = Column(Integer, nullable=False, default=1)
    chunk_text = Column(Text, nullable=False)
    token_count = Column(Integer, default=0)
    extraction_status = Column(String(64), default="success")

    # Relationships
    paper = relationship("Paper", back_populates="chunks")
