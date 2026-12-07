from pydantic import BaseModel
from typing import Optional, List, Any

class SearchRequest(BaseModel):
    paperTitle: str

class SeedMatchCandidate(BaseModel):
    paper_id: str
    title: str
    publication_year: Optional[int] = None
    similarity_score: float

class SeedPaperInfo(BaseModel):
    paper_id: str
    title: str
    publication_year: Optional[int] = None
    abstract: Optional[str] = None
    methodology_summary: Optional[str] = None
    match_type: str  # "exact", "high_confidence", "user_selected"

class RelatedPaperRecord(BaseModel):
    paper_id: str
    title: str
    authors: Optional[str] = None
    publication_year: Optional[int] = None
    abstract: Optional[str] = None
    methodology_summary: str  # Concise 1-3 sentences evidence-grounded
    doi: Optional[str] = None
    source_url: Optional[str] = None
    full_text_available: bool = True
    access_status: str = "verified_local_pdf"
    relevance_score: float
    evidence_references: List[str] = []
    full_paper_url: str  # e.g. "/api/papers/{paper_id}/pdf"

class SearchResponse(BaseModel):
    status: str  # "matched", "ambiguous", "no_match"
    query: str
    seed_paper: Optional[SeedPaperInfo] = None
    ambiguous_candidates: List[SeedMatchCandidate] = []
    related_papers: List[RelatedPaperRecord] = []
    message: Optional[str] = None
