import copy
import json
import logging
from types import SimpleNamespace

import httpx
import pytest
from google.genai import _transformers, types
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.ai.generation.answer_generator import GroundedAnswerSchema
from app.ai.generation import llm
from app.ai.providers import gemini
from app.ai.providers.gemini_diagnostics import log_gemini_request_failure
from app.ai.providers.gemini_schema import (
    GeminiSchemaCompatibilityError,
    gemini_response_schema,
    normalize_gemini_schema,
)
from app.learning.topic_analyzer import TopicListSchema
from app.services.quiz_service import _quiz_schema_for_count


class StrictStructuredOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: float = Field(gt=0, lt=1)
    options: list[str] = Field(min_length=2, max_length=4)
    note: str | None = None


def test_gemini_client_uses_trimmed_environment_key_and_explicit_api_version(monkeypatch, caplog):
    captured = {}

    class FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(gemini.genai, "Client", FakeClient)
    monkeypatch.setattr(gemini, "version", lambda _name: "test-sdk-version")
    monkeypatch.setattr(gemini.settings, "GEMINI_API_KEY", "  test-secret-key  ")
    gemini.get_genai_client.cache_clear()

    try:
        with caplog.at_level(logging.INFO, logger="app.ai.providers.gemini"):
            gemini.get_genai_client()
    finally:
        gemini.get_genai_client.cache_clear()

    assert captured["api_key"] == "test-secret-key"
    assert captured["http_options"].api_version == gemini.settings.GEMINI_API_VERSION
    assert "test-sdk-version" in caplog.text
    assert "test-secret-key" not in caplog.text


def _all_keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _all_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from _all_keys(item)


def test_gemini_schema_normalizer_preserves_structure_and_drops_unenforced_constraints():
    schema = {
        "type": "object",
        "properties": {
            "score": {
                "type": "number",
                "exclusiveMinimum": 0,
                "exclusiveMaximum": 1,
            },
            "choices": {
                "type": "array",
                "minItems": 2,
                "maxItems": 4,
                "items": {"type": "string", "pattern": "^[A-Z]+$", "minLength": 1},
            },
            "answer": {
                "anyOf": [
                    {"type": "string", "enum": ["yes", "no"]},
                    {"type": "null"},
                ]
            },
            "nested": {"$ref": "#/$defs/Nested"},
        },
        "required": ["score", "choices", "answer", "nested"],
        "additionalProperties": False,
        "$defs": {"Nested": {"type": "object", "properties": {"value": {"type": "integer"}}}},
    }

    normalized = normalize_gemini_schema(schema)

    assert normalized["type"] == "object"
    assert normalized["required"] == ["score", "choices", "answer", "nested"]
    assert normalized["additionalProperties"] is False
    assert normalized["properties"]["nested"] == {"$ref": "#/$defs/Nested"}
    assert normalized["properties"]["answer"]["anyOf"][0]["enum"] == ["yes", "no"]
    assert normalized["properties"]["choices"]["minItems"] == 2
    assert normalized["properties"]["choices"]["maxItems"] == 4
    assert not set(_all_keys(normalized)) & {
        "exclusiveMinimum",
        "exclusiveMaximum",
        "pattern",
        "minLength",
    }
    assert schema["properties"]["choices"]["minItems"] == 2


def test_all_of_is_flattened_without_dropping_required_fields():
    normalized = normalize_gemini_schema(
        {
            "allOf": [
                {"type": "object", "properties": {"first": {"type": "string"}}, "required": ["first"]},
                {"type": "object", "properties": {"second": {"type": "integer"}}, "required": ["second"]},
            ]
        }
    )

    assert "allOf" not in normalized
    assert normalized["type"] == "object"
    assert set(normalized["properties"]) == {"first", "second"}
    assert normalized["required"] == ["first", "second"]

    numeric = normalize_gemini_schema(
        {
            "allOf": [
                {"type": "number", "minimum": 0},
                {"type": "number", "maximum": 1},
            ]
        }
    )
    assert numeric == {"type": "number", "minimum": 0, "maximum": 1}


def test_const_is_converted_to_enum_and_invalid_schema_combinations_are_rejected():
    assert normalize_gemini_schema({"type": "string", "const": "fixed"}) == {
        "type": "string",
        "enum": ["fixed"],
    }
    assert normalize_gemini_schema({"type": "string", "format": "email"}) == {
        "type": "string"
    }
    with pytest.raises(GeminiSchemaCompatibilityError, match="sibling type"):
        normalize_gemini_schema(
            {"type": "object", "anyOf": [{"type": "object", "properties": {}}]}
        )
    with pytest.raises(GeminiSchemaCompatibilityError, match=r"siblings next to \$ref"):
        normalize_gemini_schema({"$ref": "#/$defs/Value", "description": "A value"})


def test_current_gemini_response_schemas_preserve_supported_bounds_and_validate_strictly():
    models = [GroundedAnswerSchema, TopicListSchema, _quiz_schema_for_count(10)]
    for model in models:
        wire_schema = gemini_response_schema(model)
        assert wire_schema["type"] == "object"
        assert not set(_all_keys(wire_schema)) & {
            "exclusiveMinimum",
            "exclusiveMaximum",
            "pattern",
            "allOf",
        }

    quiz_model = models[-1]
    quiz_wire_schema = gemini_response_schema(quiz_model)
    assert quiz_wire_schema["properties"]["questions"]["minItems"] == 10
    assert quiz_wire_schema["properties"]["questions"]["maxItems"] == 10
    assert quiz_wire_schema["$defs"]["GeneratedMCQ"]["properties"]["options"]["minItems"] == 4
    with pytest.raises(ValidationError):
        StrictStructuredOutput.model_validate({"score": 0, "options": ["one"]})


def test_google_genai_2340_serializes_the_normalized_quiz_schema():
    schema = gemini_response_schema(_quiz_schema_for_count(5))
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_json_schema=schema,
        temperature=0.3,
        max_output_tokens=4096,
    )
    wire_config = config.model_dump(mode="json", by_alias=True, exclude_none=True)
    wire_schema = wire_config["responseJsonSchema"]

    assert wire_config["responseMimeType"] == "application/json"
    assert wire_config["maxOutputTokens"] == 4096
    assert wire_schema["properties"]["questions"]["type"] == "array"
    assert wire_schema["properties"]["questions"]["minItems"] == 5
    assert wire_schema["properties"]["questions"]["maxItems"] == 5
    assert wire_schema["$defs"]["GeneratedMCQ"]["properties"]["options"]["minItems"] == 4
    assert wire_schema["additionalProperties"] is False
    assert wire_schema["$defs"]["GeneratedMCQ"]["additionalProperties"] is False

    # The old response_schema path converts JSON Schema to the SDK's typed
    # Schema model. That model's default dump uses snake_case, reproducing the
    # exact additional_properties key rejected by the Gemini Developer API.
    # This calls the same pinned SDK converter used by generate_content before
    # request serialization. Its typed Schema model dumps field names as
    # snake_case, reproducing the exact provider rejection.
    legacy_wire_schema = _transformers.t_schema(None, copy.deepcopy(schema)).model_dump(
        mode="json", exclude_none=True
    )
    assert legacy_wire_schema["additional_properties"] is False
    assert "additionalProperties" not in legacy_wire_schema


@pytest.mark.asyncio
async def test_gemini_adapter_uses_compatible_schema_and_validates_structured_output(monkeypatch):
    class Answer(BaseModel):
        answer: str
        choices: list[str] = Field(min_length=1, max_length=3)

    captured = {}

    class FakeConfig:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class FakeModels:
        async def generate_content(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                parsed={"answer": "ready", "choices": ["A"]},
                text=None,
                usage_metadata=None,
            )

    fake_client = SimpleNamespace(aio=SimpleNamespace(models=FakeModels()))
    monkeypatch.setattr(gemini, "get_genai_client", lambda: fake_client)
    monkeypatch.setattr(gemini.types, "GenerateContentConfig", FakeConfig)

    result = await gemini.generate(
        prompt="private student prompt",
        response_schema=Answer,
        system_instruction="private system instruction",
        model="gemini-test-model",
        temperature=0.2,
    )

    assert result.value == Answer(answer="ready", choices=["A"])
    assert captured["model"] == "gemini-test-model"
    assert captured["config"].response_mime_type == "application/json"
    assert captured["config"].response_json_schema["type"] == "object"
    assert captured["config"].response_json_schema["properties"]["choices"]["minItems"] == 1
    assert captured["config"].response_json_schema["properties"]["choices"]["maxItems"] == 3
    assert captured["contents"] == "private student prompt"


@pytest.mark.asyncio
async def test_gemini_adapter_rejects_invalid_structured_responses(monkeypatch):
    class Answer(BaseModel):
        answer: str

    class FakeConfig:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class FakeModels:
        async def generate_content(self, **_kwargs):
            return SimpleNamespace(parsed={"unexpected": "value"}, text=None, usage_metadata=None)

    fake_client = SimpleNamespace(aio=SimpleNamespace(models=FakeModels()))
    monkeypatch.setattr(gemini, "get_genai_client", lambda: fake_client)
    monkeypatch.setattr(gemini.types, "GenerateContentConfig", FakeConfig)

    with pytest.raises(ValidationError):
        await gemini.generate(
            prompt="prompt",
            response_schema=Answer,
            system_instruction=None,
            model="gemini-test-model",
            temperature=0.2,
        )


@pytest.mark.asyncio
async def test_gemini_adapter_rejects_invalid_json_text(monkeypatch):
    class Answer(BaseModel):
        answer: str

    class FakeConfig:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class FakeModels:
        async def generate_content(self, **_kwargs):
            return SimpleNamespace(parsed=None, text="not-json", usage_metadata=None)

    fake_client = SimpleNamespace(aio=SimpleNamespace(models=FakeModels()))
    monkeypatch.setattr(gemini, "get_genai_client", lambda: fake_client)
    monkeypatch.setattr(gemini.types, "GenerateContentConfig", FakeConfig)

    with pytest.raises(ValueError):
        await gemini.generate(
            prompt="prompt",
            response_schema=Answer,
            system_instruction=None,
            model="gemini-test-model",
            temperature=0.2,
        )


def test_gemini_error_log_contains_provider_details_without_secrets_or_prompt(caplog):
    request = httpx.Request(
        "POST",
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key=AIzaSECRETKEY0000000000000000000",
    )
    response = httpx.Response(400, request=request)

    class FakeGeminiError(Exception):
        def __init__(self):
            self.code = 400
            self.status = "INVALID_ARGUMENT"
            self.message = "Invalid response schema at properties.questions.maxItems"
            self.details = {
                "error": {
                    "code": 400,
                    "status": "INVALID_ARGUMENT",
                    "message": "Invalid response schema at properties.questions.maxItems",
                    "debug": {"prompt": "private student text"},
                }
            }
            self.response = response

    with caplog.at_level(logging.ERROR, logger="app.ai.providers.gemini_diagnostics"):
        log_gemini_request_failure(
            FakeGeminiError(),
            operation="generateContent",
            model="gemini-3.8-flash",
            api_version="v1beta",
            request_config={"response_mime_type": "application/json"},
        )

    event = json.loads(caplog.records[-1].getMessage())
    assert event["http_status"] == 400
    assert event["provider_code"] == 400
    assert event["provider_status"] == "INVALID_ARGUMENT"
    assert event["operation"] == "generateContent"
    assert event["endpoint"] == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
    assert "private student text" not in caplog.text
    assert "AIzaSECRETKEY" not in caplog.text
    assert "?key=" not in event["endpoint"]


@pytest.mark.asyncio
async def test_streaming_gemini_response_is_not_hidden_as_complete_when_interrupted(monkeypatch):
    class FakeStream:
        async def __aiter__(self):
            yield SimpleNamespace(text="partial answer")
            raise RuntimeError("connection lost")

    class FakeModels:
        calls = 0

        async def generate_content_stream(self, **_kwargs):
            self.calls += 1
            return FakeStream()

    fake_models = FakeModels()
    fake_client = SimpleNamespace(aio=SimpleNamespace(models=fake_models))
    monkeypatch.setattr(llm, "get_genai_client", lambda: fake_client)
    received = []

    with pytest.raises(RuntimeError, match="connection lost"):
        async for item in llm.stream_text(
            contents="prompt",
            model="gemini-test-model",
            timeout_seconds=2,
            first_token_timeout_seconds=1,
            model_timeout_seconds=1,
        ):
            received.append(item)

    assert received == ["partial answer"]
    assert fake_models.calls == 1


@pytest.mark.asyncio
async def test_streaming_http_400_is_not_retried_or_switched_to_fast_model(monkeypatch):
    request = httpx.Request(
        "POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-test-model:streamGenerateContent"
    )
    response = httpx.Response(400, request=request)
    error = httpx.HTTPStatusError("invalid request", request=request, response=response)

    class FakeModels:
        calls = 0

        async def generate_content_stream(self, **_kwargs):
            self.calls += 1
            raise error

    fake_models = FakeModels()
    fake_client = SimpleNamespace(aio=SimpleNamespace(models=fake_models))
    monkeypatch.setattr(llm, "get_genai_client", lambda: fake_client)

    with pytest.raises(httpx.HTTPStatusError):
        async for _ in llm.stream_text(
            contents="prompt",
            model="gemini-test-model",
            timeout_seconds=2,
            first_token_timeout_seconds=1,
            model_timeout_seconds=1,
        ):
            pass

    assert fake_models.calls == 1
