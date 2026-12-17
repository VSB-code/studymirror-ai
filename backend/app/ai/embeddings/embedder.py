import asyncio
import logging
import math

from google.genai import types

from app.ai.generation.llm import get_genai_client
from app.ai.retry import call_with_retry
from app.ai.providers.gemini_diagnostics import log_gemini_request_failure
from app.core.config import settings

logger = logging.getLogger(__name__)


class _BatchShapeError(RuntimeError):
    """The SDK returned a batch shape this client cannot safely map to inputs."""


def _prepare_texts(texts: list[str], task_type: str) -> list[str]:
    # Embedding 2 uses task instructions in each input instead of task_type metadata.
    if task_type == "RETRIEVAL_QUERY":
        return [f"task: search result | query: {text}" for text in texts]
    if task_type == "RETRIEVAL_DOCUMENT":
        return [f"title: none | text: {text}" for text in texts]
    raise ValueError(f"Unsupported Gemini Embedding 2 task type: {task_type}")


def _l2_normalize(vector: list[float]) -> list[float]:
    if len(vector) != settings.EMBEDDING_DIM:
        raise RuntimeError(
            f"Gemini returned {len(vector)} embedding dimensions; "
            f"expected {settings.EMBEDDING_DIM}"
        )
    if not all(math.isfinite(value) for value in vector):
        raise RuntimeError("Gemini returned a non-finite embedding value")
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        raise RuntimeError("Gemini returned a zero-length embedding vector")
    return [value / norm for value in vector]


async def _embed_single(
    text: str,
    *,
    timeout_seconds: float | None = None,
    max_attempts: int | None = None,
) -> list[float]:
    client = get_genai_client()
    config = types.EmbedContentConfig(output_dimensionality=settings.EMBEDDING_DIM)
    try:
        response = await call_with_retry(
            lambda: client.aio.models.embed_content(
                model=settings.GEMINI_EMBED_MODEL,
                contents=text,
                config=config,
            ),
            timeout_seconds=timeout_seconds or settings.EMBED_SINGLE_TIMEOUT_SECONDS,
            max_attempts=max_attempts or settings.EMBED_MAX_ATTEMPTS,
            operation_name="Gemini single-text embedding",
        )
    except Exception as exc:
        log_gemini_request_failure(
            exc,
            operation="embedContent",
            model=settings.GEMINI_EMBED_MODEL,
            api_version=settings.GEMINI_API_VERSION,
            request_config={
                "output_dimensionality": settings.EMBEDDING_DIM,
                "input_count": 1,
                "task_metadata_sent": False,
            },
        )
        raise
    embeddings = response.embeddings or []
    if len(embeddings) != 1:
        raise RuntimeError("Gemini did not return exactly one embedding for one input")
    return _l2_normalize(list(embeddings[0].values or []))


async def _embed_many(texts: list[str]) -> list[list[float]]:
    client = get_genai_client()
    config = types.EmbedContentConfig(output_dimensionality=settings.EMBEDDING_DIM)
    contents = [types.Content(parts=[types.Part.from_text(text=text)]) for text in texts]

    try:
        response = await call_with_retry(
            lambda: client.aio.models.embed_content(
                model=settings.GEMINI_EMBED_MODEL,
                contents=contents,
                config=config,
            ),
            timeout_seconds=settings.EMBED_BATCH_TIMEOUT_SECONDS,
            max_attempts=settings.EMBED_MAX_ATTEMPTS,
            operation_name="Gemini batch embedding",
        )
    except Exception as exc:
        log_gemini_request_failure(
            exc,
            operation="embedContent",
            model=settings.GEMINI_EMBED_MODEL,
            api_version=settings.GEMINI_API_VERSION,
            request_config={
                "output_dimensionality": settings.EMBEDDING_DIM,
                "input_count": len(texts),
            },
        )
        raise
    embeddings = response.embeddings or []
    if len(embeddings) != len(texts):
        raise _BatchShapeError(
            f"Gemini returned {len(embeddings)} embeddings for {len(texts)} inputs"
        )
    return [_l2_normalize(list(item.values or [])) for item in embeddings]


async def _embed_batch(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    if len(texts) == 1:
        return [await _embed_single(texts[0])]

    try:
        return await _embed_many(texts)
    except (TypeError, ValueError, _BatchShapeError) as exc:
        # Some SDK/API versions don't return one vector per Content object. Fall back
        # to single-input calls while preserving result order and bounded concurrency.
        logger.warning(
            "Gemini batch embedding was incompatible (%s); retrying inputs individually",
            type(exc).__name__,
        )
        vectors: list[list[float]] = []
        for text in texts:
            vectors.append(await _embed_single(text))
        return vectors


async def embed_texts(
    texts: list[str],
    *,
    task_type: str = "RETRIEVAL_DOCUMENT",
    batch_size: int | None = None,
    concurrency: int | None = None,
) -> list[list[float]]:
    if not texts:
        return []

    selected_batch_size = batch_size or settings.EMBED_BATCH_SIZE
    selected_concurrency = concurrency or settings.EMBED_CONCURRENCY
    if selected_batch_size < 1:
        raise ValueError("batch_size must be greater than zero")
    if selected_concurrency < 1:
        raise ValueError("concurrency must be greater than zero")

    prepared_texts = _prepare_texts(texts, task_type)
    batches = [
        prepared_texts[start : start + selected_batch_size]
        for start in range(0, len(prepared_texts), selected_batch_size)
    ]
    semaphore = asyncio.Semaphore(selected_concurrency)

    async def embed_limited(batch: list[str]) -> list[list[float]]:
        async with semaphore:
            return await _embed_batch(batch)

    batch_results = await asyncio.gather(*(embed_limited(batch) for batch in batches))
    vectors = [vector for batch in batch_results for vector in batch]
    if len(vectors) != len(texts):
        raise RuntimeError(
            f"Embedding count mismatch: {len(vectors)} vectors for {len(texts)} inputs"
        )
    return vectors


async def embed_query(query: str) -> list[float]:
    prepared_query = _prepare_texts([query], "RETRIEVAL_QUERY")[0]
    # Query search has a keyword-only fallback, so fail promptly instead of spending
    # the full ingestion retry budget before returning any answer.
    return await _embed_single(
        prepared_query,
        timeout_seconds=settings.EMBED_QUERY_TIMEOUT_SECONDS,
        max_attempts=1,
    )
