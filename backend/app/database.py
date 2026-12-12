from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from backend.app.config import settings

# Create engine for SQLite
# check_same_thread=False is needed for SQLite when used across multiple threads in FastAPI
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def rename_legacy_tables(bind=None) -> list:
    """
    Before create_all: the dataset-wide chatbot used to store its messages in "chat_messages";
    that name now belongs to the paper chatbot, so the old table (recognised by its
    conversation_id column) is renamed to "research_chat_messages", keeping its rows.
    """
    bind = bind or engine
    inspector = inspect(bind)
    renamed = []
    if inspector.has_table("chat_messages") and not inspector.has_table("research_chat_messages"):
        columns = {c["name"] for c in inspector.get_columns("chat_messages")}
        if "conversation_id" in columns and "session_id" not in columns:
            old_indexes = [i["name"] for i in inspector.get_indexes("chat_messages")]
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE chat_messages RENAME TO research_chat_messages"))
                # indexes keep their old names after a rename; give them names of the new table
                for name in old_indexes:
                    conn.execute(text(f'DROP INDEX IF EXISTS "{name}"'))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_research_chat_messages_conversation_id "
                                  "ON research_chat_messages (conversation_id)"))
            renamed.append("chat_messages -> research_chat_messages")
    return renamed


def add_missing_columns(bind=None) -> list:
    """
    Add columns that models define but an existing SQLite table lacks (create_all only
    creates missing tables). Returns the "table.column" names added.
    """
    bind = bind or engine
    inspector = inspect(bind)
    added = []
    with bind.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not inspector.has_table(table.name):
                continue
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in existing:
                    conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {column.name} {column.type.compile(bind.dialect)}'))
                    added.append(f"{table.name}.{column.name}")
    return added
