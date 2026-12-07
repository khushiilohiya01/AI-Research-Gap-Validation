from datetime import datetime
from pydantic import BaseModel, ConfigDict
from typing import Optional, List, Any

class ChunkOut(BaseModel):
    chunk_id: str
    section_name: str
    page_number: int
    chunk_text: str
    token_count: int
    extraction_status: str

    model_config = ConfigDict(from_attributes=True)

class PaperBase(BaseModel):
    paper_id: str
    title: str
    authors: Optional[str] = None
    publication_year: Optional[int] = None
    abstract: Optional[str] = None
    doi: Optional[str] = None
    publisher_source_url: Optional[str] = None
    full_text_available: bool = True
    access_status: str = "verified_local_pdf"
    methodology_summary: Optional[str] = None

class PaperListItem(PaperBase):
    file_name: str
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

class PaperDetail(PaperBase):
    normalized_title: str
    file_name: str
    local_file_path: str
    metadata_provenance: Optional[Any] = None
    chunks: List[ChunkOut] = []

    model_config = ConfigDict(from_attributes=True)
