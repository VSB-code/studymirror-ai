import logging
import re

from pydantic import BaseModel, Field

from app.ai.generation.llm import generate_structured_with_metadata
from app.ai.generation.prompts import (
    NOT_FOUND_MESSAGE,
    build_system_instruction,
    format_context_blocks,
)
from app.ai.retrieval.hybrid_search import ScoredChunk
from app.ai.retry import classify_provider_error, get_http_status_code
from app.core.config import settings

logger = logging.getLogger(__name__)


class GroundedAnswerSchema(BaseModel):
    found_in_materials: bool = Field(
        description="True only if the answer is directly supported by the provided context."
    )
    answer: str = Field(
        description="Grounded answer with inline (Page X) citations, or the exact not-found phrase."
    )
    cited_chunk_ids: list[int] = Field(
        default_factory=list,
        description="Exact integer CHUNK_IDs from the context used to form the answer.",
    )


async def generate_grounded_answer(
    *,
    question: str,
    retrieved_chunks: list[ScoredChunk],
    simplify: bool = False,
) -> tuple[str, list[dict], dict | None]:
    if not retrieved_chunks:
        return NOT_FOUND_MESSAGE, [], None

    context = format_context_blocks(retrieved_chunks)
    prompt = f"CONTEXT:\n{context}\n\nSTUDENT QUESTION:\n{question}"
    try:
        completion = await generate_structured_with_metadata(
            prompt=prompt,
            response_schema=GroundedAnswerSchema,
            system_instruction=build_system_instruction(simplify=simplify),
            model=settings.GEMINI_CHAT_MODEL,
            temperature=0.1,
        )
    except Exception as exc:
        logger.warning(
            "Grounded answer generation failed category=%s http_status=%s",
            classify_provider_error(exc),
            get_http_status_code(exc),
        )
        raise
    result = completion.value
    metadata = {
        "provider": completion.provider,
        "model": completion.model,
        "input_tokens": completion.input_tokens,
        "output_tokens": completion.output_tokens,
    }

    answer = result.answer.strip()
    if not result.found_in_materials or answer == NOT_FOUND_MESSAGE:
        return NOT_FOUND_MESSAGE, [], metadata

    chunk_lookup = {item.chunk.id: item.chunk for item in retrieved_chunks}
    valid_ids = [
        chunk_id
        for chunk_id in dict.fromkeys(result.cited_chunk_ids)
        if chunk_id in chunk_lookup
    ]
    if not answer or not valid_ids:
        return NOT_FOUND_MESSAGE, [], metadata

    cited_pages = {chunk_lookup[chunk_id].page_number for chunk_id in valid_ids}
    page_references = [
        int(match.group(1))
        for match in re.finditer(r"\(\s*Page\s+(\d+)\s*\)", answer, flags=re.IGNORECASE)
    ]
    if not page_references or any(page not in cited_pages for page in page_references):
        # A real chunk ID alone does not prove the answer's inline page labels are valid.
        return NOT_FOUND_MESSAGE, [], metadata

    citations = []
    for chunk_id in valid_ids:
        chunk = chunk_lookup[chunk_id]
        snippet = chunk.content[:220].strip()
        if len(chunk.content) > 220:
            snippet += "..."
        citations.append(
            {
                "chunk_id": chunk_id,
                "page_number": chunk.page_number,
                "snippet": snippet,
            }
        )
    return answer, citations, metadata
