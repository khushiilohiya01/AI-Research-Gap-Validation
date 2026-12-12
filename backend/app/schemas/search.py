from pydantic import BaseModel, Field
from typing import Optional, List, Literal


class SearchRequest(BaseModel):
    query: str = ""  # a topic, a paper title or an author name; empty = browse with filters
    year_from: Optional[int] = None
    year_to: Optional[int] = None
    author: Optional[str] = None  # partial name match
    dataset: Optional[str] = None  # one of the values in datasets_used
    paper_type: Optional[Literal["experimental", "survey", "dataset"]] = None
    sort: Literal["relevance", "newest", "oldest"] = "relevance"


class PaperSearchResult(BaseModel):
    paper_id: str
    title: str
    authors: Optional[str] = None
    publication_year: Optional[int] = None
    venue: Optional[str] = None
    methodology_summary: Optional[str] = None
    snippet: Optional[str] = None  # contribution or abstract opening, whole sentences
    datasets_used: List[str] = []
    paper_type: Optional[str] = None
    relevance_score: Optional[float] = None  # None when browsing or listing an author's papers
    exact_title_match: bool = False
    lower_match: bool = False  # scored below the search's min_score; shown after the stronger matches
    pdf_url: str  # "/api/papers/{paper_id}/pdf"


class SearchResponse(BaseModel):
    status: Literal["matched", "no_match"]
    match_type: Literal["exact", "topic", "author", "browse", "none"]
    query: str
    total: int
    min_score: float
    results: List[PaperSearchResult] = []
    message: Optional[str] = None


class FilterOption(BaseModel):
    value: str | int
    count: int


class SearchFiltersResponse(BaseModel):
    years: List[FilterOption]
    datasets: List[FilterOption]
    paper_types: List[FilterOption]
    sort_options: List[str] = Field(default_factory=lambda: ["relevance", "newest", "oldest"])
