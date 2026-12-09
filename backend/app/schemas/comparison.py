from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from backend.app.config import settings


class ComparisonRequest(BaseModel):
    # MIN_COMPARISON_PAPERS to MAX_COMPARISON_PAPERS distinct papers (2-4 by default)
    paper_ids: List[str] = Field(..., min_length=settings.MIN_COMPARISON_PAPERS,
                                 max_length=settings.MAX_COMPARISON_PAPERS)

    @field_validator("paper_ids")
    @classmethod
    def distinct_papers(cls, ids: List[str]) -> List[str]:
        if len(set(ids)) != len(ids):
            raise ValueError("Each paper can be picked only once.")
        return ids


class ComparisonLimits(BaseModel):
    min_papers: int
    max_papers: int


class PageRef(BaseModel):
    page_number: int
    section_name: str


class ComparedField(BaseModel):
    """One summary field of one paper: full text, a whole-sentence preview and its pages."""
    text: str
    preview: str  # the first whole sentences; equals text when the field is short
    status: Literal["reported", "not_reported", "not_applicable"]
    page_refs: List[PageRef] = []
    needs_review: bool = False
    review_reason: str = ""


class PaperComparisonColumn(BaseModel):
    paper_id: str
    title: str
    short_name: str  # used in findings: "Author et al. (2020)"
    publication_year: Optional[int] = None
    venue: Optional[str] = None
    paper_type: Optional[str] = None
    is_survey: bool = False
    datasets_used: List[str] = []
    methods: List[str] = []  # method families found in the methodology field
    methodology: ComparedField
    datasets: ComparedField
    key_figures: ComparedField
    limitations: ComparedField
    future_work: ComparedField


class Finding(BaseModel):
    text: str
    paper_ids: List[str]  # the papers the finding applies to


class FindingGroup(BaseModel):
    key: Literal["datasets", "methods", "results", "limitations_future"]
    title: str
    findings: List[Finding] = []
    empty_note: Optional[str] = None  # said instead of findings when there is nothing to report


class ResultRow(BaseModel):
    paper_id: str
    figures: str
    figures_on_dataset: bool  # the paper states the figures for this dataset
    page_refs: List[PageRef] = []


class SharedDatasetResults(BaseModel):
    dataset: str
    rows: List[ResultRow]


class Compatibility(BaseModel):
    comparable: bool  # at least two non-survey papers share a dataset
    shared_datasets: Dict[str, List[str]] = {}  # dataset -> paper_ids that use it
    survey_ids: List[str] = []
    notes: List[str] = []


class ComparisonResponse(BaseModel):
    comparison_id: str
    paper_ids: List[str]
    corpus_version: Optional[int] = None
    matrix: List[PaperComparisonColumn]
    findings: List[FindingGroup]
    results_side_by_side: List[SharedDatasetResults] = []
    compatibility: Compatibility
    comparability_notes: List[str] = []  # same as compatibility.notes (kept for older clients)
