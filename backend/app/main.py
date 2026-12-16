from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.router import api_router
from app.core.config import settings
from app.db.session import AsyncSessionLocal


app = FastAPI(title=settings.APP_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
async def readiness() -> JSONResponse:
    """Check required external services before routing traffic to this instance."""
    components = {
        "database": "error",
        "pgvector": "error",
        "gemini": "ok" if settings.GEMINI_API_KEY.strip() else "missing",
    }

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
            components["database"] = "ok"
            extension = await session.execute(
                text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
            )
            components["pgvector"] = "ok" if extension.scalar() else "missing"
    except Exception:
        # Do not return database URLs or driver errors in a public health response.
        components["database"] = "error"

    ready = all(value == "ok" for value in components.values())
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"status": "ready" if ready else "not_ready", "components": components},
    )
