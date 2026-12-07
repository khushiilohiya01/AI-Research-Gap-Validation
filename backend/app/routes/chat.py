from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas.chat import ChatRequest, ChatResponse
from backend.app.agents.chat_agent import conversational_agent

router = APIRouter(prefix="", tags=["Research Chatbot"])

@router.post("/chat", response_model=ChatResponse)
def chat_with_research_corpus(req: ChatRequest, db: Session = Depends(get_db)):
    """
    Conversational research assistant answering queries grounded in the whole indexed paper dataset,
    providing passage-level citations and explicit missing evidence handling.
    """
    if not req.question or len(req.question.strip()) < 2:
        raise HTTPException(status_code=400, detail="Chat 'question' cannot be empty.")
    
    return conversational_agent.run(
        db=db,
        question=req.question.strip(),
        conversation_id=req.conversation_id,
        context_paper_ids=req.context_paper_ids
    )
