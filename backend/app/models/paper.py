from datetime import datetime
from sqlalchemy import Column, String, Integer, Text, Boolean, DateTime, JSON
from sqlalchemy.orm import relationship
from backend.app.database import Base

class Paper(Base):
    __tablename__ = "papers"

    paper_id = Column(String(64), primary_key=True, index=True)
    title = Column(String(512), nullable=False, index=True)
    normalized_title = Column(String(512), nullable=False, index=True)
    authors = Column(Text, nullable=True)  # Comma-separated or serialized list
    publication_year = Column(Integer, nullable=True, index=True)
    abstract = Column(Text, nullable=True)
    doi = Column(String(256), nullable=True)
    publisher_source_url = Column(String(1024), nullable=True)
    local_file_path = Column(String(1024), nullable=False)
    file_name = Column(String(256), nullable=False)
    full_text_available = Column(Boolean, default=True)
    access_status = Column(String(64), default="verified_local_pdf")
    methodology_summary = Column(Text, nullable=True)
    metadata_provenance = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    chunks = relationship("PaperSectionChunk", back_populates="paper", cascade="all, delete-orphan")
    analysis = relationship("PaperAnalysis", back_populates="paper", uselist=False, cascade="all, delete-orphan")
