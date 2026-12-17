import json
from contextlib import asynccontextmanager

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.ai.generation.llm import AIProviderUnavailable
from app.core import security
from app.core.config import Settings, settings
from app.main import api_app, app, handle_ai_provider_unavailable, readiness
from app.schemas.auth import LoginRequest, RegisterRequest


def test_password_hashing_and_verification():
    password = "correct-horse-9"
    hashed = security.hash_password(password)
    assert hashed != password
    assert security.verify_password(password, hashed)
    assert not security.verify_password("incorrect", hashed)


def test_jwt_creation_and_expiry(monkeypatch):
    monkeypatch.setattr(settings, "JWT_EXPIRE_MINUTES", 5)
    assert security.decode_access_token(security.create_access_token(123)) == 123
    monkeypatch.setattr(settings, "JWT_EXPIRE_MINUTES", -1)
    assert security.decode_access_token(security.create_access_token(123)) is None


def test_protected_route_returns_401_without_bearer_token():
    response = TestClient(app).get("/api/v1/auth/me")
    assert response.status_code == 401


def test_ai_provider_failure_returns_service_unavailable(caplog):
    assert api_app.exception_handlers[AIProviderUnavailable] is handle_ai_provider_unavailable

    test_app = FastAPI()
    test_app.add_exception_handler(AIProviderUnavailable, handle_ai_provider_unavailable)

    @test_app.get("/documents/{document_id}/quiz")
    async def fail_generation(document_id: str):
        raise AIProviderUnavailable(
            "provider timed out",
            failure_summary="Provider results: Gemini: HTTP 429; Groq: HTTP 404",
        )

    response = TestClient(test_app).get("/documents/private-document-id/quiz")
    assert response.status_code == 503
    assert response.json() == {
        "detail": "AI generation is temporarily unavailable. Check provider settings or try again shortly. "
        "Provider results: Gemini: HTTP 429; Groq: HTTP 404"
    }
    assert "private-document-id" not in caplog.text
    assert "/documents/{document_id}/quiz" in caplog.text


def test_registration_and_login_schema_validation():
    registration = RegisterRequest(name=" Vikram ", email="student@example.com", password="password-9")
    login = LoginRequest(email="student@example.com", password="password-9")
    assert registration.name == "Vikram"
    assert login.email == "student@example.com"
    with pytest.raises(ValidationError):
        RegisterRequest(name="A", email="not-an-email", password="short")
    with pytest.raises(ValidationError):
        LoginRequest(email="student@example.com", password="x" * 73)


def test_cors_origins_trim_spaces_and_trailing_slashes():
    config = Settings(CORS_ORIGINS=" https://one.example/ ,http://localhost:3001/// , ")
    assert config.cors_origin_list == ["https://one.example", "http://localhost:3001"]


def test_backend_env_file_is_independent_of_process_working_directory():
    from pathlib import Path

    configured_env = Path(Settings.model_config["env_file"])
    assert configured_env.resolve() == (Path(__file__).resolve().parents[1] / ".env")


@pytest.mark.asyncio
async def test_readiness_reports_database_vector_and_configured_provider_names(monkeypatch):
    class FakeResult:
        def scalar(self):
            return True

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def execute(self, _statement):
            return FakeResult()

    @asynccontextmanager
    async def fake_session_context():
        yield FakeSession()

    monkeypatch.setattr("app.main.AsyncSessionLocal", lambda: fake_session_context())
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "configured-key")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "configured-fallback-key")
    monkeypatch.setattr(settings, "AI_PRIMARY_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "AI_FALLBACK_PROVIDERS", "groq")
    response = await readiness()
    body = json.loads(response.body)
    assert response.status_code == 200
    assert body == {
        "status": "ready",
        "components": {
            "database": "ok",
            "pgvector": "ok",
            "gemini": "ok",
            "generation_providers": "gemini,groq",
        },
    }


@pytest.mark.asyncio
async def test_readiness_returns_503_when_database_check_fails(monkeypatch):
    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def execute(self, _statement):
            raise RuntimeError("offline database")

    @asynccontextmanager
    async def fake_session_context():
        yield FakeSession()

    monkeypatch.setattr("app.main.AsyncSessionLocal", lambda: fake_session_context())
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    monkeypatch.setattr(settings, "AI_PRIMARY_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "AI_FALLBACK_PROVIDERS", "groq")
    response = await readiness()
    body = json.loads(response.body)
    assert response.status_code == 503
    assert body["status"] == "not_ready"
    assert body["components"] == {
        "database": "error",
        "pgvector": "error",
        "gemini": "missing",
        "generation_providers": "missing",
    }
