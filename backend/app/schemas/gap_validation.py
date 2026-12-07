from pydantic import BaseModel
from typing import Optional, List, Dict, Any

class GapValidationRequest(BaseModel):
    source_paper_id: str
    gap_statement: str
    source_section: Optional[str] = "Limitations / Future Work"
    source_page: Optional[int] = 1

class FollowUpPaperEvaluation(BaseModel):
    paper_id: str
    title: str
    publication_year: Optional[int] = None
    outcome_status: str  # "Overcome", "Partially Overcome", "Not Demonstrated as Overcome in the Available Dataset", "Insufficient Evidence"
    evidence_quote: str
    evidence_page: int
    evidence_section: str
    evidence_for: str
    evidence_against: Optional[str] = None
    full_paper_url: str

class GapValidationResponse(BaseModel):
    validation_id: str
    source_paper_id: str
    source_paper_title: str
    source_paper_year: Optional[int] = None
    original_gap_statement: str
    source_evidence: Dict[str, Any]
    candidate_follow_up_papers: List[FollowUpPaperEvaluation] = []
    overall_status: str  # "Overcome", "Partially Overcome", "Not Demonstrated as Overcome in the Available Dataset", "Insufficient Evidence"
    rationale: str
    corpus_scope_disclaimer: str = (
        "Dataset Scope Note: This evaluation is grounded exclusively in the indexed Intrusion Detection System papers. "
        "A status of 'Not Demonstrated as Overcome in the Available Dataset' indicates no evidence was found within this specific dataset, "
        "and does not prove the gap has not been addressed in the wider academic literature."
    )
