from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

class ComparisonRequest(BaseModel):
    paper_ids: List[str] = Field(..., min_length=2, max_length=5)

class PaperComparisonColumn(BaseModel):
    paper_id: str
    title: str
    publication_year: Optional[int] = None
    methodology: str
    dataset: str
    reported_results: str
    limitations: str
    future_scope: str

class CrossPaperSynthesis(BaseModel):
    similarities: List[str]
    differences: List[str]
    trade_offs: List[str]
    potential_gaps: List[str]

class ComparisonResponse(BaseModel):
    comparison_id: str
    paper_ids: List[str]
    matrix: List[PaperComparisonColumn]
    synthesis: CrossPaperSynthesis
    comparability_notes: List[str] = []
    evidence_references: List[Dict[str, Any]] = []
