from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas.comparison import ComparisonRequest, ComparisonResponse
from backend.app.agents.comparison_agent import comparison_agent

router = APIRouter(prefix="", tags=["Comparisons"])

@router.post("/comparisons", response_model=ComparisonResponse)
def compare_selected_papers(req: ComparisonRequest, db: Session = Depends(get_db)):
    """
    Compare 3-4 selected papers side-by-side across methodology, dataset, results, limitations, and future scope.
    Includes cross-paper synthesis and metric comparability notes.
    """
    try:
        return comparison_agent.run(db, req.paper_ids)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
