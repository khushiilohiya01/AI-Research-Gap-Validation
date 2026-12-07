from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, JSON, Integer
from backend.app.database import Base

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(String(64), nullable=False, index=True)
    role = Column(String(32), nullable=False)  # "user" or "assistant"
    message_text = Column(Text, nullable=False)
    cited_paper_ids = Column(JSON, nullable=True)
    cited_chunk_ids = Column(JSON, nullable=True)
    evidence_citations = Column(JSON, nullable=True)  # List of {paper_id, title, page, quote}
    timestamp = Column(DateTime, default=datetime.utcnow)
