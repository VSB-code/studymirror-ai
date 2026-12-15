from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.embeddings.embedder import embed_query
from app.ai.generation.answer_generator import generate_grounded_answer
from app.ai.generation.prompts import NOT_FOUND_MESSAGE
from app.ai.retrieval.hybrid_search import hybrid_rrf_search
from app.ai.retrieval.reranker import rerank_and_dedupe


async def run_rag_pipeline(
    db: AsyncSession,
    *,
    document_id: int,
    question: str,
    simplify: bool = False,
) -> tuple[str, list[dict]]:
    query_vector = await embed_query(question)
    candidates = await hybrid_rrf_search(
        db,
        document_id=document_id,
        query=question,
        query_embedding=query_vector,
        candidate_limit=12,
    )
    if not candidates:
        return NOT_FOUND_MESSAGE, []

    top_chunks = rerank_and_dedupe(candidates, top_k=5)
    if not top_chunks:
        return NOT_FOUND_MESSAGE, []
    return await generate_grounded_answer(
        question=question,
        retrieved_chunks=top_chunks,
        simplify=simplify,
    )
