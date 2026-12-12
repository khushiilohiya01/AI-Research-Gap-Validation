from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, JSON, Integer, ForeignKey
from backend.app.database import Base

# The old dataset-wide chatbot's table "research_chat_messages" stays in the database with its rows,
# but no model or code uses it any more (SQLAlchemy never drops a table that has no model).


class ChatSession(Base):
    """A conversation with the paper chatbot about one paper."""
    __tablename__ = "chat_sessions"

    id = Column(String(64), primary_key=True, index=True)
    paper_id = Column(String(64), ForeignKey("papers.paper_id", ondelete="CASCADE"), nullable=False, index=True)
    corpus_version = Column(Integer, nullable=True)  # corpus_versions.version_id when the chat started
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class ChatMessage(Base):
    """One question or answer in a paper chat session."""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(64), ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(32), nullable=False)  # "user" or "assistant"
    text = Column(Text, nullable=False)
    citations = Column(JSON, nullable=True)  # [{page, section, passage_id, snippet}]
    checks = Column(JSON, nullable=True)  # verification results, time taken
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
