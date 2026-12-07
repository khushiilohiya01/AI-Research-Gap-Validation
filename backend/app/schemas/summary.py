from pydantic import BaseModel
from typing import Optional, List, Dict, Any

class SectionEvidence(BaseModel):
    section_name: str
    page_number: int
    quote: str

class StructuredSummary(BaseModel):
    research_problem: str
    methodology: str
    dataset: str
    experimental_setup: str
    reported_results: str
    limitations: str
    future_scope: str

class SummaryResponse(BaseModel):
    paper_id: str
    title: str
    publication_year: Optional[int] = None
    summary: StructuredSummary
    evidence_references: List[SectionEvidence] = []
    extraction_source: str = "verified_paper_text"
    model_version: str = "grounded-v1"
