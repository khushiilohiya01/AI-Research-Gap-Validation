from pydantic import BaseModel
from typing import Optional, List


class SectionEvidence(BaseModel):
    section_name: str
    page_number: int
    quote: str


class PageReference(BaseModel):
    page_number: int
    section_name: str


class SummaryField(BaseModel):
    key: str
    label: str
    text: str
    status: str  # reported / not_reported / not_applicable
    page_refs: List[PageReference] = []
    needs_review: bool = False
    review_reason: str = ""


class StructuredSummary(BaseModel):
    research_problem: str
    contribution: str = ""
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
    paper_type: Optional[str] = None
    summary: StructuredSummary
    fields: List[SummaryField] = []
    evidence_references: List[SectionEvidence] = []
    extraction_source: str = "verified_paper_text"
    model_version: str = "grounded-v1"
