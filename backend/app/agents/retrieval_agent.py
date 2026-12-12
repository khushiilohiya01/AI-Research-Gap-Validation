import logging
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.services.vector_index import hybrid_index
from backend.app.schemas.search import SearchRequest, SearchResponse, PaperSearchResult, SearchFiltersResponse

logger = logging.getLogger(__name__)

NO_RESULTS_MESSAGE = "No relevant papers found in this collection."


def _topic_message(total: int, lower: int) -> str:
    strong = total - lower
    if not lower:
        return f"{total} papers match this topic."
    return f"{strong} papers match this topic, followed by {lower} lower matches."


class RetrievalAgent:
    """
    Agent 1 — Retrieval Agent.
    Searches the user's topic (or a title, or an author) directly over every paper's
    title, abstract and keywords, after applying the filters. A topic query is accepted when
    its best paper scores at least settings.SEARCH_MIN_SCORE; it then returns every paper at
    or above that score, filled up to settings.SEARCH_MAX_RESULTS with lower matches.
    """

    def _ensure_index(self, db: Session):
        if not hybrid_index.is_fitted:
            hybrid_index.build_index(db)

    def run(self, db: Session, req: SearchRequest) -> SearchResponse:
        self._ensure_index(db)
        query = (req.query or "").strip()
        found = hybrid_index.search(
            query=query,
            year_from=req.year_from,
            year_to=req.year_to,
            author=req.author,
            dataset=req.dataset,
            paper_type=req.paper_type,
            sort=req.sort,
            min_score=settings.SEARCH_MIN_SCORE,
            max_results=settings.SEARCH_MAX_RESULTS,
        )
        results = []
        for pid, score in found["results"]:
            p = hybrid_index.papers_cache[pid]
            results.append(PaperSearchResult(
                paper_id=pid,
                title=p["title"],
                authors=p["authors"],
                publication_year=p["year"],
                venue=p["venue"],
                methodology_summary=p["methodology_summary"],
                snippet=p["snippet"],
                datasets_used=p["datasets_used"],
                paper_type=p["paper_type"],
                relevance_score=score,
                exact_title_match=pid in found["exact_ids"],
                lower_match=pid in found["lower_ids"],
                pdf_url=f"/api/papers/{pid}/pdf",
            ))

        if not results:
            return SearchResponse(status="no_match", match_type="none", query=query, total=0,
                                  min_score=settings.SEARCH_MIN_SCORE, message=NO_RESULTS_MESSAGE)

        messages = {
            "exact": f"Exact title match, followed by {len(results) - len(found['exact_ids'])} related papers.",
            "topic": _topic_message(len(results), len(found["lower_ids"])),
            "author": f"{len(results)} papers by this author.",
            "browse": f"{len(results)} papers match the filters.",
        }
        return SearchResponse(status="matched", match_type=found["match_type"], query=query, total=len(results),
                              min_score=settings.SEARCH_MIN_SCORE, results=results,
                              message=messages[found["match_type"]])

    def filters(self, db: Session) -> SearchFiltersResponse:
        self._ensure_index(db)
        return SearchFiltersResponse(**hybrid_index.filter_options())


retrieval_agent = RetrievalAgent()
