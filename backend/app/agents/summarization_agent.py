import logging
from typing import List
from sqlalchemy.orm import Session

from backend.app.models.paper import Paper
from backend.app.models.analysis import PaperAnalysis
from backend.app.schemas.summary import (
    SummaryResponse,
    StructuredSummary,
    SectionEvidence,
    SummaryField,
    PageReference,
)
from backend.app.services.summary_fields import FIELDS, NOT_APPLICABLE_SURVEY, NOT_REPORTED

logger = logging.getLogger(__name__)

# summary field key -> PaperAnalysis column
_COLUMNS = {
    "research_problem": "research_problem",
    "contribution": "contribution",
    "methodology": "methodology",
    "datasets": "dataset",
    "experimental_setup": "experimental_setup",
    "results": "findings_results",
    "limitations": "limitations",
    "future_work": "future_scope",
}


class SummarizationAgent:
    """
    Agent 2 — Summarization Agent
    Returns a paper's structured summary, built at ingestion from the paper's own text
    (never its related work or reference list). Every field carries the pages and sections
    it came from, and a review flag when the extraction is uncertain.
    """

    def run(self, db: Session, paper_id: str) -> SummaryResponse:
        paper = db.query(Paper).filter(Paper.paper_id == paper_id).first()
        if not paper:
            raise ValueError(f"Paper '{paper_id}' not found.")

        analysis = db.query(PaperAnalysis).filter(PaperAnalysis.paper_id == paper_id).first()
        sources = (analysis.field_sources if analysis else None) or {}

        fields: List[SummaryField] = []
        for key, label in FIELDS:
            text = (getattr(analysis, _COLUMNS[key]) if analysis else None) or NOT_REPORTED
            src = sources.get(key, {})
            status = ("not_applicable" if text == NOT_APPLICABLE_SURVEY
                      else "not_reported" if text == NOT_REPORTED else "reported")
            fields.append(SummaryField(
                key=key,
                label=label,
                text=text,
                status=status,
                page_refs=[PageReference(page_number=r["page"], section_name=r["section"]) for r in src.get("refs", [])],
                needs_review=bool(src.get("needs_review")),
                review_reason=src.get("review_reason", ""),
            ))
        by_key = {f.key: f.text for f in fields}

        evidence = [
            SectionEvidence(section_name=item.get("section_name", "General"), page_number=item.get("page_number", 1),
                            quote=item.get("quote", ""))
            for item in ((analysis.citations_evidence if analysis else None) or [])
        ]

        return SummaryResponse(
            paper_id=paper.paper_id,
            title=paper.title,
            publication_year=paper.publication_year,
            paper_type=paper.paper_type,
            summary=StructuredSummary(
                research_problem=by_key["research_problem"],
                contribution=by_key["contribution"],
                methodology=by_key["methodology"],
                dataset=by_key["datasets"],
                experimental_setup=by_key["experimental_setup"],
                reported_results=by_key["results"],
                limitations=by_key["limitations"],
                future_scope=by_key["future_work"],
            ),
            fields=fields,
            evidence_references=evidence,
            extraction_source="verified_paper_text",
            model_version=analysis.model_version if analysis else "none",
        )


summarization_agent = SummarizationAgent()
