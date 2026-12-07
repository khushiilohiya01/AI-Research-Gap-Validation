from pydantic import BaseModel
from typing import Optional, List, Dict, Any

class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    question: str
    context_paper_ids: Optional[List[str]] = None

class CitationItem(BaseModel):
    paper_id: str
    title: str
    page_number: int
    section_name: str
    quote: str
    full_paper_url: str
    year: Optional[int] = None
    outcome_status: Optional[str] = None

class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    citations: List[CitationItem] = []
    has_sufficient_evidence: bool = True
    insufficient_evidence_reason: Optional[str] = None
    searched_scope: str = "entire_dataset"
    classification: Optional[str] = None
    addressed_aspects: Optional[List[str]] = None
    unresolved_aspects: Optional[List[str]] = None
    is_limitation_validation: bool = False
