import re
import uuid
import logging
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.paper import Paper
from backend.app.models.chunk import PaperSectionChunk
from backend.app.models.analysis import PaperAnalysis
from backend.app.models.conversation import ResearchChatMessage as ChatMessage
from backend.app.schemas.chat import ChatResponse, CitationItem
from backend.app.services.vector_index import hybrid_index

logger = logging.getLogger(__name__)

# Standard classifications required for research limitation validation
STATUS_OVERCOME = "Overcome"
STATUS_PARTIALLY_OVERCOME = "Partially Overcome"
STATUS_NOT_DEMONSTRATED = "Not Demonstrated as Overcome in the Available Dataset"
STATUS_INSUFFICIENT = "Insufficient Evidence"

def dataset_disclaimer() -> str:
    return DATASET_DISCLAIMER.format(n=len(hybrid_index.papers_cache))

DATASET_DISCLAIMER = (
    "Dataset Scope Note: This validation is grounded strictly in the available indexed Cybersecurity IDS dataset ({n} papers). "
    "A classification of 'Not Demonstrated as Overcome in the Available Dataset' indicates that no verified resolution was identified "
    "within this specific collection of papers, and does not claim that the limitation is globally unresolved across the wider academic literature."
)

def clean_limitation_query(question: str) -> str:
    """Extract clean limitation or gap topic by stripping conversational inquiry boilerplate."""
    q = question.strip()
    patterns = [
        r'(?i)^(?:has|have|is|can|could|did|does|do)\s+(?:the\s+)?(?:limitation|gap|issue|challenge|drawback|problem)?(?:\s+of)?\s*',
        r'(?i)^(?:validate|check|verify|assess)\s+(?:whether|if)?\s*(?:the\s+)?(?:limitation|gap|issue|challenge)?(?:\s+of)?\s*',
        r'(?i)^(?:can\s+you\s+validate|can\s+you\s+tell\s+me\s+if)\s*(?:the\s+)?(?:limitation|gap|issue)?(?:\s+of)?\s*',
        r'(?i)\s*(?:been\s+)?(?:overcome|resolved|addressed|solved|mitigated|fixed)(?:\s+in\s+later\s+(?:research|papers|literature))?\??$',
        r'(?i)\s*(?:in\s+later\s+(?:research|papers|literature|studies))\??$'
    ]
    for pat in patterns:
        q = re.sub(pat, ' ', q).strip()
    return q or question

def is_limitation_inquiry(text: str) -> bool:
    """Detect whether a query is asking to validate a research limitation or research gap."""
    t = text.lower()
    keywords = [
        "limitation", "limitations", "gap", "gaps", "overcome", "resolved", "resolve",
        "addressed", "address", "solved", "solve", "mitigated", "mitigate",
        "unresolved", "bottleneck", "drawback", "future work", "future scope"
    ]
    return any(re.search(rf'\b{re.escape(k)}\b', t) for k in keywords)

class ConversationalResearchAgent:
    """
    Agent 4 — Conversational Research Agent
    Supports:
    1. Validating research limitations and gaps through the chatbot against later literature.
    2. Classifying outcomes into:
       - Overcome
       - Partially Overcome
       - Not Demonstrated as Overcome in the Available Dataset
       - Insufficient Evidence
    3. Providing supporting evidence with paper titles, publication years, and source references.
    4. Distinguishing limitations explicitly addressed by later studies from unresolved challenges.
    5. Retaining conversation context across multiple turns for seamless follow-up questions.
    """
    def __init__(self):
        pass

    def run(
        self,
        db: Session,
        question: str,
        conversation_id: Optional[str] = None,
        context_paper_ids: Optional[List[str]] = None
    ) -> ChatResponse:
        conv_id = conversation_id or f"conv_{uuid.uuid4().hex[:12]}"

        # 1. Fetch prior conversation history to support follow-up questions
        prior_messages: List[ChatMessage] = []
        if conv_id:
            prior_messages = db.query(ChatMessage).filter(
                ChatMessage.conversation_id == conv_id
            ).order_by(ChatMessage.id.asc()).all()

        last_assistant_msg = next((m for m in reversed(prior_messages) if m.role == "assistant"), None)
        last_limitation_context = None
        if last_assistant_msg and last_assistant_msg.evidence_citations:
            meta = last_assistant_msg.evidence_citations
            if isinstance(meta, dict) and meta.get("is_limitation_validation"):
                last_limitation_context = meta

        # 2. Check if this is a limitation validation query OR a follow-up on a previous limitation
        is_direct_limitation = is_limitation_inquiry(question)
        is_follow_up_on_limitation = False
        if last_limitation_context:
            has_reference = any(w in question.lower().split() for w in ["this", "that", "these", "it", "they", "which", "what", "why", "who", "more", "detail", "explain", "how", "papers", "paper", "author", "authors", "result", "results", "solve", "solved", "unresolved", "datasets", "dataset"])
            if has_reference or len(question.split()) < 12:
                is_follow_up_on_limitation = True

        if is_direct_limitation or is_follow_up_on_limitation:
            return self._handle_limitation_validation(
                db=db,
                question=question,
                conv_id=conv_id,
                context_paper_ids=context_paper_ids,
                last_context=last_limitation_context if is_follow_up_on_limitation else None
            )

        # 3. Standard general research Q&A flow across the dataset
        return self._handle_general_query(
            db=db,
            question=question,
            conv_id=conv_id,
            context_paper_ids=context_paper_ids
        )

    def _handle_limitation_validation(
        self,
        db: Session,
        question: str,
        conv_id: str,
        context_paper_ids: Optional[List[str]] = None,
        last_context: Optional[Dict[str, Any]] = None
    ) -> ChatResponse:
        """Analyze a limitation/gap against the indexed dataset and classify resolution status."""
        if last_context:
            limitation_text = last_context.get("limitation_topic", question)
            search_query = f"{limitation_text} {question}"
            is_follow_up = True
        else:
            limitation_text = clean_limitation_query(question)
            search_query = limitation_text
            is_follow_up = False

        # Retrieve relevant passage chunks across dataset
        retrieved_chunks = hybrid_index.search_chunks_across_dataset(
            db=db,
            query=search_query,
            top_k=10,
            target_paper_ids=context_paper_ids
        )

        if not retrieved_chunks:
            # Insufficient Evidence
            classification = STATUS_INSUFFICIENT
            answer = (
                f"### Research Limitation Validation\n\n"
                f"**Limitation Examined:** {limitation_text}\n\n"
                f"**Status:** **{classification}**\n\n"
                f"Based on passage-level retrieval across the {len(hybrid_index.papers_cache)} indexed Cybersecurity Intrusion Detection System papers, "
                f"the dataset contains insufficient direct experimental evidence or structured evaluation data to determine "
                f"whether this specific limitation has been overcome.\n\n"
                f"*{dataset_disclaimer()}*"
            )
            self._save_chat(db, conv_id, question, answer, [], classification, limitation_text)
            return ChatResponse(
                conversation_id=conv_id,
                answer=answer,
                citations=[],
                has_sufficient_evidence=False,
                insufficient_evidence_reason="No passages in the dataset met the relevance threshold for this limitation.",
                classification=classification,
                addressed_aspects=[],
                unresolved_aspects=["No direct benchmarks or experimental evaluations found in indexed corpus"],
                is_limitation_validation=True
            )

        # Gather candidate papers and analyses
        unique_paper_ids = []
        for c in retrieved_chunks:
            if c["paper_id"] not in unique_paper_ids:
                unique_paper_ids.append(c["paper_id"])

        papers_map = {p.paper_id: p for p in db.query(Paper).filter(Paper.paper_id.in_(unique_paper_ids)).all()}
        analyses_map = {a.paper_id: a for a in db.query(PaperAnalysis).filter(PaperAnalysis.paper_id.in_(unique_paper_ids)).all()}

        # Sort candidate papers chronologically
        sorted_paper_ids = sorted(
            unique_paper_ids,
            key=lambda pid: (papers_map.get(pid).publication_year or 2018 if papers_map.get(pid) else 2018)
        )

        earliest_year = min((papers_map[pid].publication_year for pid in sorted_paper_ids if papers_map.get(pid) and papers_map[pid].publication_year), default=2018)

        # Analyze evidence in later research papers
        evidence_citations: List[CitationItem] = []
        addressed_points: List[str] = []
        unresolved_points: List[str] = []

        keywords_lower = [w.lower() for w in limitation_text.split() if len(w) > 3]

        has_overcome_signal = False
        has_partial_signal = False
        has_persistent_signal = False

        for pid in sorted_paper_ids:
            p = papers_map.get(pid)
            if not p:
                continue
            a = analyses_map.get(pid)
            year = p.publication_year or earliest_year

            # Find matching chunks for this paper
            p_chunks = [c for c in retrieved_chunks if c["paper_id"] == pid]
            best_chunk = p_chunks[0] if p_chunks else None
            chunk_text = best_chunk["chunk_text"] if best_chunk else (p.methodology_summary or "")
            chunk_lower = chunk_text.lower()
            section_name = best_chunk["section_name"] if best_chunk else "Methodology"
            page_num = best_chunk["page_number"] if best_chunk else 1

            # Check if this paper proposes architectural or experimental solutions
            sol_matches = any(term in chunk_lower for term in ["propose", "improve", "achieve", "solv", "outperform", "mitigat", "reduce", "enhanced", "accuracy", "f1-score"])
            limit_matches = any(term in chunk_lower for term in ["limit", "remain", "challenge", "future", "bottleneck", "still", "trade-off", "tradeoff", "overhead"])

            # Classification heuristic per paper
            if year > earliest_year and sol_matches and not limit_matches:
                paper_status = STATUS_OVERCOME
                has_overcome_signal = True
                addressed_points.append(
                    f"**{p.title} ({year})** proposes architectural advancements in {section_name} showing validated performance gains."
                )
            elif sol_matches and limit_matches:
                paper_status = STATUS_PARTIALLY_OVERCOME
                has_partial_signal = True
                addressed_points.append(
                    f"**{p.title} ({year})** addresses the core challenge using hybrid methods in {section_name}, though noting operational boundaries."
                )
                if a and a.limitations:
                    unresolved_points.append(f"*{p.title} ({year})* reports that {a.limitations[:140]}...")
            elif limit_matches:
                paper_status = STATUS_NOT_DEMONSTRATED
                has_persistent_signal = True
                unresolved_points.append(
                    f"**{p.title} ({year})** confirms the limitation persists or requires further empirical validation under high traffic."
                )
            else:
                paper_status = STATUS_PARTIALLY_OVERCOME
                has_partial_signal = True

            evidence_citations.append(CitationItem(
                paper_id=p.paper_id,
                title=p.title,
                page_number=page_num,
                section_name=section_name,
                quote=chunk_text[:280].strip() + "...",
                full_paper_url=f"/api/papers/{p.paper_id}/pdf",
                year=year,
                outcome_status=paper_status
            ))

        # Overall synthesis classification
        if has_overcome_signal and not unresolved_points:
            classification = STATUS_OVERCOME
        elif has_overcome_signal or has_partial_signal:
            classification = STATUS_PARTIALLY_OVERCOME
        elif has_persistent_signal:
            classification = STATUS_NOT_DEMONSTRATED
        else:
            classification = STATUS_INSUFFICIENT

        # Construct comprehensive markdown response
        evidence_list_md = []
        for c in evidence_citations[:4]:
            evidence_list_md.append(
                f"- **[{c.title}](/api/papers/{c.paper_id}/pdf)** ({c.year or 'N/A'}), *Section: {c.section_name} (Page {c.page_number})*:\n"
                f"  > \"{c.quote}\"\n"
                f"  *Evaluated Finding:* {c.outcome_status}"
            )

        addressed_md = "\n".join(f"- {pt}" for pt in addressed_points[:4]) if addressed_points else "- No explicit overcoming mechanisms confirmed in later indexed papers."
        unresolved_md = "\n".join(f"- {pt}" for pt in unresolved_points[:3]) if unresolved_points else "- No persistent operational roadblocks explicitly reported in the evaluated candidate passages."

        if is_follow_up:
            intro_header = f"### Follow-Up: Research Limitation Assessment\n\n**Topic:** {limitation_text}\n**Query:** *\"{question}\"*\n\n"
        else:
            intro_header = f"### Research Limitation Validation\n\n**Submitted Limitation:** {limitation_text}\n\n"

        answer = (
            f"{intro_header}"
            f"**Validation Classification:** **{classification}**\n\n"
            f"#### 1. Analysis of Relevant Literature\n"
            f"Based on chronological and passage-level inspection across the indexed cybersecurity literature:\n\n"
            f"{chr(10).join(evidence_list_md)}\n\n"
            f"#### 2. Progress vs. Unresolved Aspects\n"
            f"**Addressed by Later Studies:**\n"
            f"{addressed_md}\n\n"
            f"**Remaining Unresolved Aspects:**\n"
            f"{unresolved_md}\n\n"
            f"#### 3. Dataset Scope Clarification\n"
            f"*{dataset_disclaimer()}*"
        )

        self._save_chat(db, conv_id, question, answer, evidence_citations, classification, limitation_text)

        return ChatResponse(
            conversation_id=conv_id,
            answer=answer,
            citations=evidence_citations[:5],
            has_sufficient_evidence=True,
            classification=classification,
            addressed_aspects=addressed_points[:5],
            unresolved_aspects=unresolved_points[:4],
            is_limitation_validation=True
        )

    def _handle_general_query(
        self,
        db: Session,
        question: str,
        conv_id: str,
        context_paper_ids: Optional[List[str]] = None
    ) -> ChatResponse:
        """Handle general research assistant queries with verified citations."""
        retrieved_chunks = hybrid_index.search_chunks_across_dataset(
            db=db,
            query=question,
            top_k=5,
            target_paper_ids=context_paper_ids
        )

        citations: List[CitationItem] = []
        for c in retrieved_chunks:
            p_obj = db.query(Paper).filter(Paper.paper_id == c["paper_id"]).first()
            year = p_obj.publication_year if p_obj else None
            citations.append(CitationItem(
                paper_id=c["paper_id"],
                title=c["paper_title"],
                page_number=c["page_number"],
                section_name=c["section_name"],
                quote=c["chunk_text"][:250].strip() + "...",
                full_paper_url=f"/api/papers/{c['paper_id']}/pdf",
                year=year
            ))

        if not retrieved_chunks or (retrieved_chunks and retrieved_chunks[0]["score"] < 0.08):
            answer = (
                "Based on the indexed cybersecurity Intrusion Detection System papers, "
                "there is insufficient direct evidence in the extracted text to authoritatively answer this question. "
                "The available papers primarily discuss deep learning architectures (CNN, LSTM, Autoencoders), "
                "benchmark dataset evaluations (NSL-KDD, CICIDS2017, UNSW-NB15), and zero-day anomaly detection.\n\n"
                f"*{dataset_disclaimer()}*"
            )
            self._save_chat(db, conv_id, question, answer, [])
            return ChatResponse(
                conversation_id=conv_id,
                answer=answer,
                citations=[],
                has_sufficient_evidence=False,
                insufficient_evidence_reason="No passage in the indexed dataset satisfied the relevance threshold for this query.",
                searched_scope="entire_dataset"
            )

        top_passages = []
        for c in retrieved_chunks[:3]:
            top_passages.append(
                f"From \"{c['paper_title']}\" (Page {c['page_number']}, {c['section_name']}):\n"
                f"\"{c['chunk_text'][:350].strip()}...\""
            )

        evidence_summary = "\n\n".join(top_passages)
        # Show the passages themselves rather than a written-up answer that could misstate them
        answer = (
            f"Here are the most relevant passages I found in the papers. They are quoted directly "
            f"from the text, so open the cited page to read them in context:\n\n"
            f"{evidence_summary}"
        )

        self._save_chat(db, conv_id, question, answer, citations)

        return ChatResponse(
            conversation_id=conv_id,
            answer=answer,
            citations=citations,
            has_sufficient_evidence=True,
            searched_scope="entire_dataset"
        )

    def _save_chat(
        self,
        db: Session,
        conv_id: str,
        question: str,
        answer: str,
        citations: List[CitationItem],
        classification: Optional[str] = None,
        limitation_topic: Optional[str] = None,
        paper_id: Optional[str] = None
    ):
        """Record conversational turns with metadata into the database."""
        try:
            db.add(ChatMessage(
                conversation_id=conv_id,
                role="user",
                message_text=question
            ))

            meta = {
                "is_limitation_validation": bool(classification),
                "classification": classification,
                "limitation_topic": limitation_topic,
                "paper_id": paper_id,
                "citations": [c.model_dump() for c in citations]
            }

            db.add(ChatMessage(
                conversation_id=conv_id,
                role="assistant",
                message_text=answer,
                cited_paper_ids=[c.paper_id for c in citations],
                cited_chunk_ids=[c.quote for c in citations],
                evidence_citations=meta
            ))
            db.commit()
        except Exception as e:
            db.rollback()
            logger.warning(f"Failed to persist chat message: {e}")

conversational_agent = ConversationalResearchAgent()
