from types import SimpleNamespace

import httpx
import pytest

from app.ai.embeddings import embedder
from app.ai.evaluation.metrics import citation_accuracy, faithfulness_from_annotations, retrieval_metrics
from app.ai.evaluation.compare import evaluate_run
from app.ai.generation import answer_generator
from app.ai.generation.answer_generator import generate_grounded_answer
from app.ai.generation.prompts import NOT_FOUND_MESSAGE, format_context_blocks
from app.ai.ingestion.chunker import chunk_pages
from app.ai.ingestion.pdf_parser import PageText, extract_pages_from_bytes
from app.ai.rag_pipeline import extract_verified_citations
from app.ai.retry import call_with_retry, classify_provider_error, is_transient_error
from app.ai.retrieval.hybrid_search import ScoredChunk
from app.ai.retrieval.reranker import filter_relevant_chunks, rerank_and_dedupe


def make_chunk(chunk_id=10, page_number=2, content="A trie stores keys by shared prefixes."):
    return SimpleNamespace(id=chunk_id, page_number=page_number, content=content, document_id=1, topic_id=None, chunk_index=0)


def test_embedding_dimension_guard(monkeypatch):
    monkeypatch.setattr(embedder.settings, "EMBEDDING_DIM", 3)
    assert len(embedder._l2_normalize([1.0, 0.0, 0.0])) == 3
    with pytest.raises(RuntimeError, match="expected 3"):
        embedder._l2_normalize([1.0, 0.0])
    with pytest.raises(RuntimeError, match="non-finite"):
        embedder._l2_normalize([1.0, float("nan"), 0.0])


def test_embedding_profile_tracks_model_dimensions_and_version():
    from app.core.config import Settings

    config = Settings(GEMINI_EMBED_MODEL="embedding-model", EMBEDDING_DIM=128, EMBEDDING_PROFILE_VERSION="v2")
    assert config.embedding_profile == "embedding-model:128:v2"


def test_pdf_extraction_preserves_page_number_and_ordered_text():
    import fitz

    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Trie insertion")
    page.insert_text((72, 100), "Shared prefixes reuse nodes")
    total_pages, pages = extract_pages_from_bytes(pdf.tobytes())
    pdf.close()
    assert total_pages == 1
    assert pages[0].page_number == 1
    assert "Trie insertion" in pages[0].text
    assert "Shared prefixes" in pages[0].text


def test_chunking_prefers_paragraph_boundaries_and_keeps_pages():
    pages = [
        PageText(page_number=1, text="Trie heading\n\nalpha beta\n\ngamma delta"),
        PageText(page_number=2, text="second page content"),
    ]
    chunks = chunk_pages(pages, chunk_words=5, overlap_words=1)
    assert [chunk.page_number for chunk in chunks] == [1, 1, 2]
    assert chunks[0].content == "Trie heading alpha beta"
    assert chunks[1].content == "gamma delta"
    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2]


def test_long_paragraph_chunks_retain_configured_overlap():
    words = "one two three four five six seven".split()
    chunks = chunk_pages([PageText(page_number=3, text=" ".join(words))], chunk_words=4, overlap_words=2)
    assert [chunk.content.split() for chunk in chunks] == [
        ["one", "two", "three", "four"],
        ["three", "four", "five", "six"],
        ["five", "six", "seven"],
    ]


def test_context_formatter_obeys_character_budget():
    chunks = [ScoredChunk(make_chunk(10, 1, "a" * 500), 0.1, 0.8), ScoredChunk(make_chunk(11, 2, "b" * 500), 0.09, 0.7)]
    context = format_context_blocks(chunks, max_chars=180)
    assert len(context) <= 180
    assert "CHUNK_ID: 10" in context
    assert "CHUNK_ID: 11" not in context
    assert format_context_blocks(chunks, max_chars=0) == ""


def test_relevance_gate_filters_unrelated_text_and_keeps_vector_match():
    candidates = [
        ScoredChunk(make_chunk(1, 1, "Database indexes reduce the scanned rows."), 0.03, 0.05),
        ScoredChunk(make_chunk(2, 2, "Unrelated prose about gardening."), 0.02, 0.0),
        ScoredChunk(make_chunk(3, 3, "Semantic match without shared query words."), 0.01, 0.4),
    ]
    relevant = filter_relevant_chunks(candidates, query="database index query")
    assert [item.chunk.id for item in relevant] == [1, 3]


def test_dedupe_removes_exact_duplicates_not_chunks_with_shared_prefixes():
    prefix = "Shared course heading " + ("same phrase " * 15)
    candidates = [
        ScoredChunk(make_chunk(1, 1, prefix + "first concept"), 0.03, 0.0),
        ScoredChunk(make_chunk(2, 2, prefix + "second concept"), 0.02, 0.0),
        ScoredChunk(make_chunk(3, 3, prefix + "first concept"), 0.01, 0.0),
    ]
    assert [item.chunk.id for item in rerank_and_dedupe(candidates, query="first concept")] == [1, 2]


@pytest.mark.asyncio
async def test_relevance_gate_refuses_when_retrieval_is_empty(monkeypatch):
    async def should_not_call_model(**_kwargs):
        raise AssertionError("empty retrieval must not call an AI provider")
    monkeypatch.setattr(answer_generator, "generate_structured_with_metadata", should_not_call_model)
    answer, citations, metadata = await generate_grounded_answer(question="What is a trie?", retrieved_chunks=[])
    assert answer == NOT_FOUND_MESSAGE
    assert citations == []
    assert metadata is None


def test_citations_are_verified_against_retrieved_chunks():
    chunks = [ScoredChunk(make_chunk(10, 2), 0.1, 0.8), ScoredChunk(make_chunk(11, 3, "A hash table maps keys to values."), 0.09, 0.7)]
    citations = extract_verified_citations("Tries share prefixes (Page 2).", chunks)
    assert [(item["chunk_id"], item["page_number"]) for item in citations] == [(10, 2)]
    range_citations = extract_verified_citations("The next pages (Pages 2\u20133).", chunks)
    assert [item["page_number"] for item in range_citations] == [2, 3]
    assert extract_verified_citations("Unretrieved claim (Page 9).", chunks) == []


def test_retry_classifier_recognizes_transient_timeouts_but_not_validation():
    assert is_transient_error(TimeoutError("provider timed out"))
    assert is_transient_error(SimpleNamespace(status_code=503))
    assert is_transient_error(SimpleNamespace(status_code=429))
    assert not is_transient_error(ValueError("invalid request"))


def test_provider_error_categories_distinguish_invalid_auth_model_and_temporary_failures():
    assert classify_provider_error(SimpleNamespace(status_code=400)) == "invalid_request"
    assert classify_provider_error(SimpleNamespace(status_code=401)) == "authentication"
    assert classify_provider_error(SimpleNamespace(status_code=403)) == "permission"
    assert classify_provider_error(SimpleNamespace(status_code=404)) == "model_or_endpoint_not_found"
    assert classify_provider_error(SimpleNamespace(status_code=429)) == "rate_limited"
    assert classify_provider_error(SimpleNamespace(status_code=503)) == "temporary_provider_failure"


@pytest.mark.asyncio
async def test_http_400_is_not_retried_even_when_message_contains_transient_words():
    attempts = 0
    request = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/test")
    response = httpx.Response(400, request=request)
    error = httpx.HTTPStatusError(
        "Invalid request; provider temporarily unavailable",
        request=request,
        response=response,
    )

    async def operation():
        nonlocal attempts
        attempts += 1
        raise error

    with pytest.raises(httpx.HTTPStatusError):
        await call_with_retry(
            operation,
            timeout_seconds=1,
            max_attempts=4,
            operation_name="invalid request test",
        )

    assert attempts == 1


@pytest.mark.asyncio
async def test_http_429_gets_one_bounded_retry_before_success(monkeypatch):
    attempts = 0

    async def no_wait(_seconds):
        return None

    request = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/test")
    response = httpx.Response(429, request=request)
    error = httpx.HTTPStatusError("rate limited", request=request, response=response)

    async def operation():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise error
        return "ready"

    monkeypatch.setattr("app.ai.retry.asyncio.sleep", no_wait)
    monkeypatch.setattr("app.ai.retry.random.uniform", lambda _a, _b: 0.0)
    result = await call_with_retry(
        operation,
        timeout_seconds=1,
        max_attempts=2,
        operation_name="rate limit test",
        provider_name="test-provider",
    )

    assert result == "ready"
    assert attempts == 2


def test_retrieval_and_answer_evaluation_metrics():
    metrics = retrieval_metrics({"a", "b"}, ["x", "a", "b"], k=3)
    assert metrics["recall@3"] == 1.0
    assert metrics["precision@3"] == 2 / 3
    assert metrics["mrr"] == 0.5
    assert metrics["ndcg@3"] == pytest.approx(0.6934264036172708)
    assert faithfulness_from_annotations([True, False, True]) == 2 / 3
    assert citation_accuracy([2, 7], {2}) == 0.5


def test_evaluation_runner_scores_only_provided_predictions():
    dataset = [{"case_id": "one", "relevant_chunk_ids": ["gold"], "supported_pages": [4]}]
    predictions = [{
        "case_id": "one",
        "ranked_ids": ["gold"],
        "cited_pages": [4],
        "claim_support": [True, True],
    }]
    result = evaluate_run(dataset, predictions, k=1)
    assert result["cases_scored"] == 1.0
    assert result["recall@1"] == 1.0
    assert result["citation_accuracy"] == 1.0
    assert result["faithfulness"] == 1.0


def test_evaluation_runner_scores_explicit_no_answer_cases():
    dataset = [{
        "case_id": "negative",
        "relevant_chunk_ids": [],
        "supported_pages": [],
        "expected_refusal": True,
    }]
    result = evaluate_run(dataset, [{"case_id": "negative", "ranked_ids": [], "refused": True}], k=3)
    assert result["no_answer_accuracy"] == 1.0


@pytest.mark.asyncio
async def test_retry_retries_timeout_once_without_real_wait(monkeypatch):
    attempts = 0
    async def operation():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise TimeoutError("temporary timeout")
        return "ok"
    async def no_wait(_seconds):
        return None
    monkeypatch.setattr("app.ai.retry.asyncio.sleep", no_wait)
    monkeypatch.setattr("app.ai.retry.random.uniform", lambda _a, _b: 0.0)
    result = await call_with_retry(operation, timeout_seconds=1, max_attempts=2, operation_name="unit-test")
    assert result == "ok"
    assert attempts == 2
