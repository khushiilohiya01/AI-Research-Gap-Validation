import logging
from typing import Dict, Any, List
from sqlalchemy.orm import Session

from backend.app.services.vector_index import hybrid_index
from backend.app.schemas.search import (
    SearchResponse,
    SeedPaperInfo,
    SeedMatchCandidate,
    RelatedPaperRecord
)
from backend.app.config import settings

logger = logging.getLogger(__name__)

class RetrievalAgent:
    """
    Agent 1 — Retrieval Agent
    Identifies seed paper via exact/fuzzy matching, handles ambiguity,
    and returns ranked related paper records with full-paper endpoints.
    """
    def __init__(self):
        pass

    def run(self, db: Session, paper_title: str) -> SearchResponse:
        # Ensure index is built
        if not hybrid_index.is_fitted:
            hybrid_index.build_index(db)

        # 1. Match seed paper
        seed_result = hybrid_index.find_seed_paper(paper_title)

        if seed_result["status"] == "no_match":
            return SearchResponse(
                status="no_match",
                query=paper_title,
                message=f"No relevant papers found for '{paper_title}'. This topic isn't covered by the indexed dataset, which focuses on network intrusion detection research. Try a different title, or browse the available papers list."
            )

        if seed_result["status"] == "ambiguous":
            candidates = [
                SeedMatchCandidate(
                    paper_id=c["paper_id"],
                    title=c["title"],
                    publication_year=c["publication_year"],
                    similarity_score=c["similarity_score"]
                )
                for c in seed_result["candidates"]
            ]
            return SearchResponse(
                status="ambiguous",
                query=paper_title,
                ambiguous_candidates=candidates,
                message="Multiple candidate papers closely match your title query. Please select the specific paper you want to explore."
            )

        # Seed paper matched
        seed_data = seed_result["seed"]
        seed_info = SeedPaperInfo(
            paper_id=seed_data["paper_id"],
            title=seed_data["title"],
            publication_year=seed_data["year"],
            abstract=seed_data["abstract"],
            methodology_summary=seed_data["methodology_summary"],
            match_type=seed_result["match_type"]
        )

        # 2. Retrieve related papers
        related_raw = hybrid_index.retrieve_related_papers(
            seed_paper_id=seed_data["paper_id"],
            threshold=settings.RELEVANCE_THRESHOLD,
            top_k=15
        )

        related_records = [
            RelatedPaperRecord(
                paper_id=r["paper_id"],
                title=r["title"],
                authors=r["authors"],
                publication_year=r["publication_year"],
                abstract=r["abstract"],
                methodology_summary=r["methodology_summary"],
                doi=r["doi"],
                source_url=r["source_url"],
                full_text_available=r["full_text_available"],
                access_status=r["access_status"],
                relevance_score=r["relevance_score"],
                evidence_references=r["evidence_references"],
                full_paper_url=r["full_paper_url"]
            )
            for r in related_raw
        ]

        return SearchResponse(
            status="matched",
            query=paper_title,
            seed_paper=seed_info,
            related_papers=related_records,
            message=f"Found seed paper '{seed_info.title}' ({seed_info.publication_year or 'Year N/A'}) and {len(related_records)} related papers meeting relevance threshold {settings.RELEVANCE_THRESHOLD}."
        )

retrieval_agent = RetrievalAgent()
