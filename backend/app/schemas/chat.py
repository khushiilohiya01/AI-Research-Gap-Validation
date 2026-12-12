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


# ---------------------------------------------------------------- paper chatbot (one paper)
class ChatStatus(BaseModel):
    provider: str
    model: str
    reachable: bool
    model_available: bool
    ready: bool
    message: str = ""


class PaperChatSessionCreate(BaseModel):
    paper_id: str


class PaperChatQuestion(BaseModel):
    question: str


class PaperChatCitation(BaseModel):
    page: int
    section: str
    passage_id: str
    snippet: str


class PaperChatMessage(BaseModel):
    id: int
    role: str
    text: str
    citations: List[PaperChatCitation] = []
    checks: Optional[Dict[str, Any]] = None
    created_at: Optional[str] = None


class PaperChatSession(BaseModel):
    session_id: str
    paper_id: str
    paper_title: str
    corpus_version: Optional[int] = None
    created_at: Optional[str] = None
    messages: List[PaperChatMessage] = []


class PaperChatAnswer(BaseModel):
    session_id: str
    question: PaperChatMessage
    answer: PaperChatMessage
    time_seconds: float
