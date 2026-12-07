from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas.search import SearchRequest, SearchResponse
from backend.app.agents.retrieval_agent import retrieval_agent

router = APIRouter(prefix="", tags=["Research Retrieval"])

@router.post("/research/search", response_model=SearchResponse)
def search_research_papers(req: SearchRequest, db: Session = Depends(get_db)):
    """
    Search seed paper by title and retrieve ranked related papers meeting relevance threshold.
    Returns ambiguous match options if multiple papers closely match the title.
    """
    if not req.paperTitle or len(req.paperTitle.strip()) < 2:
        raise HTTPException(status_code=400, detail="Search query 'paperTitle' cannot be empty.")
    
    return retrieval_agent.run(db, req.paperTitle.strip())
