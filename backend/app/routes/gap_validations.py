from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas.gap_validation import GapValidationRequest, GapValidationResponse
from backend.app.agents.gap_validation_agent import gap_validation_agent

router = APIRouter(prefix="", tags=["Research Gap Validations"])

@router.post("/gap-validations", response_model=GapValidationResponse)
def validate_research_gap(req: GapValidationRequest, db: Session = Depends(get_db)):
    """
    Validate a research gap or future work statement against chronologically later papers in the dataset.
    Returns classified outcomes (Addressed, Partially addressed, Not demonstrated in available papers,
    Insufficient/contradictory evidence) with rationale and full paper links.
    """
    if not req.source_paper_id:
        raise HTTPException(status_code=400, detail="'source_paper_id' is required.")
    if not req.gap_statement or len(req.gap_statement.strip()) < 5:
        raise HTTPException(status_code=400, detail="'gap_statement' must be at least 5 characters.")

    try:
        return gap_validation_agent.run(
            db=db,
            source_paper_id=req.source_paper_id,
            gap_statement=req.gap_statement.strip(),
            source_section=req.source_section or "Limitations / Future Scope",
            source_page=req.source_page or 1
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
