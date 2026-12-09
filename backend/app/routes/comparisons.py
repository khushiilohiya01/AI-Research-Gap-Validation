from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.agents.comparison_agent import comparison_agent
from backend.app.config import settings
from backend.app.database import get_db
from backend.app.schemas.comparison import ComparisonLimits, ComparisonRequest, ComparisonResponse

router = APIRouter(prefix="", tags=["Comparisons"])


@router.get("/comparisons/limits", response_model=ComparisonLimits)
def comparison_limits():
    """How many papers a comparison takes (MIN_COMPARISON_PAPERS to MAX_COMPARISON_PAPERS)."""
    return ComparisonLimits(min_papers=settings.MIN_COMPARISON_PAPERS, max_papers=settings.MAX_COMPARISON_PAPERS)


@router.post("/comparisons", response_model=ComparisonResponse)
def compare_selected_papers(req: ComparisonRequest, db: Session = Depends(get_db)):
    """
    Compare MIN_COMPARISON_PAPERS to MAX_COMPARISON_PAPERS papers side by side, with findings
    built from those papers only (datasets, methods, results on shared datasets, shared themes)
    and a note on whether their numbers can be compared.
    """
    try:
        return comparison_agent.run(db, req.paper_ids)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
