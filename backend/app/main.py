import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.ai.generation.llm import AIProviderUnavailable, configured_provider_names
from app.ai.providers import groq
from app.api.router import api_router
from app.core.config import settings
from app.db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await groq.startup()
    try:
        yield
    finally:
        await groq.shutdown()


api_app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

api_app.include_router(api_router)


@api_app.exception_handler(AIProviderUnavailable)
async def handle_ai_provider_unavailable(
    request: Request, exc: AIProviderUnavailable
) -> JSONResponse:
    route_template = getattr(request.scope.get("route"), "path", "unknown")
    logger.warning(
        "AI generation unavailable %s",
        json.dumps(
            {
                "method": request.method,
                "route": route_template,
                "failure_summary": exc.failure_summary,
            },
            sort_keys=True,
        ),
    )
    detail = "AI generation is temporarily unavailable. Check provider settings or try again shortly."
    if exc.failure_summary:
        detail = f"{detail} {exc.failure_summary}"
    return JSONResponse(
        status_code=503,
        content={
            "detail": detail
        },
    )


@api_app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@api_app.get("/health/ready")
async def readiness() -> JSONResponse:
    """Check dependencies and the schema required to serve application traffic."""
    components = {
        "database": "error",
        "pgvector": "error",
        "gemini": "ok" if settings.GEMINI_API_KEY.strip() else "missing",
    }
    try:
        configured_providers = configured_provider_names()
        components["generation_providers"] = ",".join(configured_providers) or "missing"
    except ValueError:
        components["generation_providers"] = "invalid_configuration"

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
            components["database"] = "ok"
            extension = await session.execute(
                text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
            )
            components["pgvector"] = "ok" if extension.scalar() else "missing"
            profile_column = await session.execute(
                text(
                    "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
                    "WHERE table_schema = current_schema() "
                    "AND table_name = 'chunks' AND column_name = 'embedding_profile')"
                )
            )
            if not profile_column.scalar():
                components["database"] = "schema_out_of_date"
    except Exception:
        # Do not return database URLs or driver errors in a public health response.
        components["database"] = "error"

    ready = (
        components["database"] == "ok"
        and components["pgvector"] == "ok"
        and components["gemini"] == "ok"
        and components["generation_providers"] not in {"missing", "invalid_configuration"}
    )
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"status": "ready" if ready else "not_ready", "components": components},
    )


@api_app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, _exc: Exception) -> JSONResponse:
    """Return a safe JSON error; detailed exceptions stay in server logs."""
    logger.exception("Unhandled API error for %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Check backend logs if this continues."},
    )


# Keep CORS outside FastAPI's ServerErrorMiddleware so error responses also
# receive the configured CORS headers instead of looking like network failures.
app = CORSMiddleware(
    app=api_app,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
