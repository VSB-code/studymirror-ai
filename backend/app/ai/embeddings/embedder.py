import logging
import math

from google.genai import types

from app.ai.generation.llm import get_genai_client
from app.core.config import settings

logger = logging.getLogger(__name__)


def _prepare_texts(texts: list[str], task_type: str) -> list[str]:
    # Embedding 2 uses task instructions in each input instead of the legacy task_type field.
    if task_type == "RETRIEVAL_QUERY":
        return [f"task: search result | query: {text}" for text in texts]
    if task_type == "RETRIEVAL_DOCUMENT":
        return [f"title: none | text: {text}" for text in texts]
    raise ValueError(f"Unsupported Gemini Embedding 2 task type: {task_type}")


def _l2_normalize(vec: list[float]) -> list[float]:
    if len(vec) != settings.EMBEDDING_DIM:
        raise ValueError(
            f"Gemini returned {len(vec)} embedding dimensions; expected {settings.EMBEDDING_DIM}"
        )
    norm = math.sqrt(sum(value * value for value in vec))
    if norm == 0.0:
        raise ValueError("Gemini returned a zero-length embedding vector")
    return [value / norm for value in vec]


async def _embed_batch(texts: list[str]) -> list[list[float]]:
    client = get_genai_client()
    config = types.EmbedContentConfig(output_dimensionality=settings.EMBEDDING_DIM)
    contents = [
        types.Content(parts=[types.Part.from_text(text=text)])
        for text in texts
    ]

    try:
        response = await client.aio.models.embed_content(
            model=settings.GEMINI_EMBED_MODEL,
            contents=contents,
            config=config,
        )
    except (TypeError, ValueError):
        if len(texts) == 1:
            raise
        logger.warning("Gemini SDK rejected a multi-text embedding request; retrying per text")
    else:
        embeddings = response.embeddings or []
        if len(embeddings) == len(texts):
            return [_l2_normalize(list(item.values or [])) for item in embeddings]
        if len(texts) == 1 and len(embeddings) == 1:
            return [_l2_normalize(list(embeddings[0].values or []))]
        logger.warning(
            "Gemini returned %s embeddings for %s inputs; retrying per text",
            len(embeddings),
            len(texts),
        )

    # Some SDK/model combinations treat a list as one content rather than a batch.
    # Check the response count above and fall back to single-content calls if needed.
    vectors: list[list[float]] = []
    for text in texts:
        response = await client.aio.models.embed_content(
            model=settings.GEMINI_EMBED_MODEL,
            contents=text,
            config=config,
        )
        embeddings = response.embeddings or []
        if len(embeddings) != 1:
            raise ValueError("Gemini did not return exactly one embedding for a single input")
        vectors.append(_l2_normalize(list(embeddings[0].values or [])))
    return vectors


async def embed_texts(
    texts: list[str],
    *,
    task_type: str = "RETRIEVAL_DOCUMENT",
    batch_size: int = 50,
) -> list[list[float]]:
    if not texts:
        return []
    if batch_size < 1:
        raise ValueError("batch_size must be greater than zero")

    prepared_texts = _prepare_texts(texts, task_type)
    all_embeddings: list[list[float]] = []
    for start in range(0, len(prepared_texts), batch_size):
        batch = prepared_texts[start : start + batch_size]
        all_embeddings.extend(await _embed_batch(batch))
    return all_embeddings


async def embed_query(query: str) -> list[float]:
    vectors = await embed_texts([query], task_type="RETRIEVAL_QUERY", batch_size=1)
    return vectors[0]
