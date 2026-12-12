import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.app.config import settings
from backend.app.database import engine, Base, SessionLocal, add_missing_columns, rename_legacy_tables
from backend.app.models import *
from backend.app.services.vector_index import hybrid_index
from backend.app.services.ingestion import PaperIngestionService, record_corpus_version
from backend.app.routes import (
    papers_router,
    research_router,
    summaries_router,
    comparisons_router,
    chat_router,
    gap_validations_router
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("ai_research_gap")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize DB tables
    logger.info("Initializing database tables...")
    for change in rename_legacy_tables(engine):
        logger.info(f"Renamed table {change}")
    Base.metadata.create_all(bind=engine)
    for column in add_missing_columns(engine):
        logger.info(f"Added column {column}")
    logger.info("Database tables initialized.")
    
    # Pre-warm hybrid vector index
    db = SessionLocal()
    try:
        version = record_corpus_version(db, PaperIngestionService().manifest_path)
        logger.info(f"Corpus version {version.version_id}: {version.paper_count} papers, {version.passage_count} passages.")
        logger.info("Building hybrid vector index from database...")
        hybrid_index.build_index(db)
        logger.info(f"Hybrid vector index loaded with {len(hybrid_index.paper_ids)} papers.")
    finally:
        db.close()
    yield

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="Dataset-grounded research assistant for Intrusion Detection System literature with research-gap validation.",
    lifespan=lifespan
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers under /api
app.include_router(papers_router, prefix="/api")
app.include_router(research_router, prefix="/api")
app.include_router(summaries_router, prefix="/api")
app.include_router(comparisons_router, prefix="/api")
app.include_router(chat_router, prefix="/api")
app.include_router(gap_validations_router, prefix="/api")

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "system": settings.PROJECT_NAME,
        "version": "1.0.0"
    }
