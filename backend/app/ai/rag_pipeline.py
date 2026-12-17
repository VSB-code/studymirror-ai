import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.embeddings.embedder import embed_query
from app.ai.generation.answer_generator import generate_grounded_answer
from app.ai.generation.prompts import NOT_FOUND_MESSAGE
from app.ai.retrieval.hybrid_search import hybrid_rrf_search
from app.ai.retrieval.reranker import filter_relevant_chunks, rerank_and_dedupe
from app.ai.retry import classify_provider_error, get_http_status_code

logger = logging.getLogger(__name__)


async def run_rag_pipeline(
    db: AsyncSession,
    *,
    document_id: int,
    question: str,
    simplify: bool = False,
) -> tuple[str, list[dict], dict | None]:
    try:
        query_vector = await embed_query(question)
    except Exception as exc:
        # Keyword retrieval still works when the embedding service is unavailable.
        logger.warning(
            "Query embedding failed; continuing with keyword retrieval category=%s http_status=%s",
            classify_provider_error(exc),
            get_http_status_code(exc),
        )
        query_vector = None

    candidates = await hybrid_rrf_search(
        db,
        document_id=document_id,
        query=question,
        query_embedding=query_vector,
        candidate_limit=12,
    )
    if not candidates:
        return NOT_FOUND_MESSAGE, [], None

    candidates = filter_relevant_chunks(candidates, query=question)
    if not candidates:
        return NOT_FOUND_MESSAGE, [], None
    top_chunks = rerank_and_dedupe(candidates, top_k=5, query=question)
    if not top_chunks:
        return NOT_FOUND_MESSAGE, [], None

    try:
        return await generate_grounded_answer(
            question=question,
            retrieved_chunks=top_chunks,
            simplify=simplify,
        )
    except Exception as exc:
        # Return a clearly labeled, verbatim source excerpt instead of a blank/error
        # response when configured AI generation providers time out or are rate limited.
        logger.warning(
            "Answer generation failed; returning the highest-ranked excerpt category=%s http_status=%s",
            classify_provider_error(exc),
            get_http_status_code(exc),
        )
        best = top_chunks[0].chunk
        excerpt = best.content.strip()
        if len(excerpt) > 600:
            excerpt = excerpt[:600].rsplit(" ", 1)[0].rstrip() + "..."
        citation = {
            "chunk_id": best.id,
            "page_number": best.page_number,
            "snippet": excerpt,
        }
        answer = (
            "I couldn't generate a full AI answer right now. "
            f"Here is the closest passage from your PDF (Page {best.page_number}):\n\n"
            f"\"{excerpt}\" (Page {best.page_number})."
        )
        return answer, [citation], None


import re
from app.ai.retrieval.hybrid_search import ScoredChunk
from app.schemas.chat import BuddyMode

CITED_PAGE_RE = re.compile(r"\(Pages?\s+([0-9,\s\-\u2010-\u2015\u2212]+)\)", re.IGNORECASE)


async def retrieve_grounded_chunks(
    db: AsyncSession,
    *,
    document_id: int,
    question: str,
) -> list[ScoredChunk]:
    """Reuses Phase 1 hardened retrieval + relevance gate + context budget."""
    try:
        query_vector = await embed_query(question)
    except Exception:
        logger.exception("Query embedding failed; continuing with keyword retrieval")
        query_vector = None

    candidates = await hybrid_rrf_search(
        db,
        document_id=document_id,
        query=question,
        query_embedding=query_vector,
        candidate_limit=12,
    )
    if not candidates:
        return []

    candidates = filter_relevant_chunks(candidates, query=question)
    top_chunks = rerank_and_dedupe(candidates, top_k=5, query=question)
    return top_chunks if top_chunks else []


def extract_verified_citations(answer_text: str, retrieved_chunks: list[ScoredChunk]) -> list[dict]:
    """Validates citations strictly against pages actually cited inline by the model."""
    if not answer_text or answer_text.strip() == NOT_FOUND_MESSAGE or not retrieved_chunks:
        return []

    # Extract all page numbers cited inline as (Page X) or (Pages X, Y)
    cited_pages: set[int] = set()
    for match in CITED_PAGE_RE.findall(answer_text):
        for num in re.findall(r"\d+", match):
            cited_pages.add(int(num))

    # Keep only retrieved chunks whose exact page was cited in the response
    matched = [item for item in retrieved_chunks if item.chunk.page_number in cited_pages]

    # Deduplicate by page_number while keeping highest-ranked chunk per page
    verified: list[dict] = []
    seen_pages: set[int] = set()
    for item in matched:
        if item.chunk.page_number in seen_pages:
            continue
        seen_pages.add(item.chunk.page_number)
        verified.append(
            {
                "chunk_id": item.chunk.id,
                "page_number": item.chunk.page_number,
                "snippet": item.chunk.content[:220].strip() + "...",
            }
        )
    return verified


def get_deterministic_followups(
    *,
    mode: BuddyMode,
    grounded: bool,
    citations: list[dict],
    is_not_found: bool,
) -> list[str]:
    """Zero-latency, zero-quota follow-up suggestions tailored to mode and citation context."""
    if is_not_found:
        return [
            "Summarize the main topics covered in this PDF",
            "List the key definitions from my uploaded notes",
            "Switch Grounded Mode OFF to ask this as a general question",
        ]

    page_hint = f" on Page {citations[0]['page_number']}" if citations else ""

    if mode == "learn":
        return [
            f"Explain the concept{page_hint} with a simpler analogy",
            f"Walk through a worked example{page_hint}",
            "Test my understanding with a quick diagnostic question",
        ]
    if mode == "solve":
        return [
            "Give me a similar practice problem to try myself",
            "What exam mistakes should I avoid on this type of problem?",
            "Verify the units and edge cases of this solution",
        ]
    if mode == "real_life":
        return [
            "Where is this used in modern production systems?",
            "What trade-offs happen in real-world implementations?",
            "Quiz me on how this applies in practice",
        ]
    # test mode
    return [
        "Give me a hint before revealing the full answer",
        "Grade my explanation and point out any gaps",
        "Give me one harder exam-style question on this topic",
    ]
