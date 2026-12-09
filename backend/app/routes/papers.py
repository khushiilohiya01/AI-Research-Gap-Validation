import os
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import List, Optional

from backend.app.database import get_db
from backend.app.models.paper import Paper
from backend.app.models.chunk import PaperSectionChunk
from backend.app.schemas.paper import PaperListItem, PaperDetail
from backend.app.services.ingestion import PaperIngestionService, current_corpus_version
from backend.app.services.vector_index import hybrid_index
from backend.app.config import settings

router = APIRouter(prefix="", tags=["Papers"])

@router.get("/papers", response_model=List[PaperListItem])
def list_papers(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db)
):
    """Retrieve indexed papers with metadata."""
    papers = db.query(Paper).order_by(Paper.publication_year.desc().nullslast()).offset(skip).limit(limit).all()
    return papers

@router.get("/papers/{paper_id}", response_model=PaperDetail)
def get_paper(paper_id: str, db: Session = Depends(get_db)):
    """Retrieve complete metadata and extracted sections for a specific paper."""
    paper = db.query(Paper).filter(Paper.paper_id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper with ID '{paper_id}' not found.")
    return paper

@router.get("/papers/{paper_id}/pdf")
def get_paper_pdf(paper_id: str, db: Session = Depends(get_db)):
    """Stream locally stored PDF with inline content disposition for in-app / browser viewing."""
    paper = db.query(Paper).filter(Paper.paper_id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper '{paper_id}' not found in database.")

    file_path = Path(paper.local_file_path).resolve()
    
    # Path traversal protection: Ensure path is within DATA_INPUT_DIR
    data_dir_resolved = settings.DATA_INPUT_DIR.resolve()
    try:
        file_path.relative_to(data_dir_resolved)
    except ValueError:
        raise HTTPException(status_code=403, detail="Access denied: invalid file path.")

    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(
            status_code=404, 
            detail=f"Full text PDF unavailable on filesystem for paper '{paper_id}'."
        )

    return FileResponse(
        path=str(file_path),
        media_type="application/pdf",
        filename=paper.file_name,
        headers={
            "Content-Disposition": f"inline; filename=\"{paper.file_name}\""
        }
    )

@router.post("/ingestion/run")
def trigger_ingestion(
    limit: Optional[int] = Query(None, description="Optional cap on files to ingest"),
    reprocess_existing: bool = Query(False, description="Re-extract already-ingested papers (overwrites their titles and years)"),
    db: Session = Depends(get_db)
):
    """Ingest new PDFs from data/input into the database, then refresh the search index."""
    service = PaperIngestionService()
    results = service.ingest_dataset(db, limit=limit, reprocess_existing=reprocess_existing)
    hybrid_index.build_index(db)
    return results

@router.post("/ingestion/reextract")
def reextract_paper_text(db: Session = Depends(get_db)):
    """Re-run section detection and summary extraction for all papers, keeping titles, years and DOIs."""
    results = PaperIngestionService().reextract_text(db)
    hybrid_index.build_index(db)
    return results

@router.get("/ingestion/status")
def get_ingestion_status(db: Session = Depends(get_db)):
    """Get current count of indexed papers and chunks."""
    paper_count = db.query(Paper).count()
    chunk_count = db.query(PaperSectionChunk).count()
    version = current_corpus_version(db)
    return {
        "indexed_papers": paper_count,
        "indexed_chunks": chunk_count,
        "status": "ready" if paper_count > 0 else "empty",
        "corpus_version": None if version is None else {
            "version_id": version.version_id,
            "created_at": version.created_at.isoformat(),
            "paper_count": version.paper_count,
            "passage_count": version.passage_count,
            "manifest_sha256": version.manifest_sha256,
        },
    }
