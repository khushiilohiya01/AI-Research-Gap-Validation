from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas.summary import SummaryResponse
from backend.app.agents.summarization_agent import summarization_agent

router = APIRouter(prefix="", tags=["Summaries"])

@router.get("/papers/{paper_id}/summary", response_model=SummaryResponse)
def get_paper_summary(paper_id: str, db: Session = Depends(get_db)):
    """Retrieve structured summary of a single paper with source evidence references."""
    try:
        return summarization_agent.run(db, paper_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.post("/papers/{paper_id}/summary", response_model=SummaryResponse)
def post_paper_summary(paper_id: str, db: Session = Depends(get_db)):
    """Generate or retrieve structured summary of a single paper with source evidence references."""
    try:
        return summarization_agent.run(db, paper_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
