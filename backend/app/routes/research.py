from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas.search import SearchRequest, SearchResponse, SearchFiltersResponse
from backend.app.agents.retrieval_agent import retrieval_agent

router = APIRouter(prefix="", tags=["Research Retrieval"])


@router.post("/research/search", response_model=SearchResponse)
def search_research_papers(req: SearchRequest, db: Session = Depends(get_db)):
    """
    Search papers by topic, title or author, with optional filters (year range, author,
    dataset, paper type) and sort (relevance, newest, oldest). An empty query lists every
    paper that passes the filters.
    """
    if req.year_from is not None and req.year_to is not None and req.year_from > req.year_to:
        raise HTTPException(status_code=400, detail="year_from must not be after year_to.")
    return retrieval_agent.run(db, req)


@router.get("/research/filters", response_model=SearchFiltersResponse)
def search_filters(db: Session = Depends(get_db)):
    """Available years, datasets (with paper counts) and paper types for the filter menus."""
    return retrieval_agent.filters(db)
