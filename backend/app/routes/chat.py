import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models.conversation import ChatMessage, ChatSession
from backend.app.models.paper import Paper
from backend.app.schemas.chat import (
    ChatRequest, ChatResponse, ChatStatus, PaperChatAnswer, PaperChatMessage, PaperChatQuestion,
    PaperChatSession, PaperChatSessionCreate,
)
from backend.app.agents.chat_agent import conversational_agent
from backend.app.agents.paper_chat_agent import paper_chat_agent
from backend.app.services.ingestion import current_corpus_version
from backend.app.services.llm import LLMError, get_llm_client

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


# ---------------------------------------------------------------- paper chatbot (one paper)
def _message_out(m: ChatMessage) -> PaperChatMessage:
    return PaperChatMessage(id=m.id, role=m.role, text=m.text, citations=m.citations or [], checks=m.checks,
                            created_at=m.created_at.isoformat() if m.created_at else None)


def _session_or_404(db: Session, session_id: str) -> ChatSession:
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Chat session '{session_id}' not found.")
    return session


@router.get("/chat/status", response_model=ChatStatus)
def chat_status():
    """Whether the local LLM (Ollama) is running and has the configured model."""
    try:
        return get_llm_client().status()
    except LLMError as e:
        return ChatStatus(provider=settings.LLM_PROVIDER, model=settings.OLLAMA_MODEL, reachable=False,
                          model_available=False, ready=False, message=str(e))


@router.post("/chat/sessions", response_model=PaperChatSession, status_code=201)
def create_chat_session(req: PaperChatSessionCreate, db: Session = Depends(get_db)):
    """Start a chat about one paper."""
    paper = db.get(Paper, (req.paper_id or "").strip())
    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper '{req.paper_id}' not found.")
    version = current_corpus_version(db)
    session = ChatSession(id=f"chat_{uuid.uuid4().hex[:12]}", paper_id=paper.paper_id,
                          corpus_version=version.version_id if version else None)
    db.add(session)
    db.commit()
    return PaperChatSession(session_id=session.id, paper_id=paper.paper_id, paper_title=paper.title,
                            corpus_version=session.corpus_version, created_at=session.created_at.isoformat())


@router.get("/chat/sessions/{session_id}", response_model=PaperChatSession)
def get_chat_session(session_id: str, db: Session = Depends(get_db)):
    """The whole conversation of a session."""
    session = _session_or_404(db, session_id)
    paper = db.get(Paper, session.paper_id)
    messages = db.query(ChatMessage).filter(ChatMessage.session_id == session.id).order_by(ChatMessage.id).all()
    return PaperChatSession(session_id=session.id, paper_id=session.paper_id, paper_title=paper.title if paper else "",
                            corpus_version=session.corpus_version, created_at=session.created_at.isoformat(),
                            messages=[_message_out(m) for m in messages])


@router.post("/chat/sessions/{session_id}/messages", response_model=PaperChatAnswer)
def ask_paper_question(session_id: str, req: PaperChatQuestion, db: Session = Depends(get_db)):
    """Answer a question about the session's paper, with page citations and checks."""
    session = _session_or_404(db, session_id)
    question = (req.question or "").strip()
    if len(question) < 2:
        raise HTTPException(status_code=400, detail="The question cannot be empty.")
    if len(question) > settings.CHAT_MAX_QUESTION_CHARS:
        raise HTTPException(status_code=400,
                            detail=f"The question is too long (at most {settings.CHAT_MAX_QUESTION_CHARS} characters).")
    paper = db.get(Paper, session.paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper '{session.paper_id}' is no longer in the collection.")
    earlier = db.query(ChatMessage).filter(ChatMessage.session_id == session.id).order_by(ChatMessage.id).all()
    history = [{"role": m.role, "text": m.text} for m in earlier]
    try:
        result = paper_chat_agent.answer(db, paper, question, history)
    except LLMError as e:
        raise HTTPException(status_code=503, detail=str(e))
    user_msg = ChatMessage(session_id=session.id, role="user", text=question)
    bot_msg = ChatMessage(session_id=session.id, role="assistant", text=result["answer"], citations=result["citations"],
                          checks={**result["checks"], "time_seconds": result["time_seconds"]})
    db.add_all([user_msg, bot_msg])
    db.commit()
    return PaperChatAnswer(session_id=session.id, question=_message_out(user_msg), answer=_message_out(bot_msg),
                           time_seconds=result["time_seconds"])
