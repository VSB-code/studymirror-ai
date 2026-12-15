from sqlalchemy import text

from app.db.base import Base
from app.db.session import engine

# Import every model module so all tables are registered on Base.metadata.
import app.models  # noqa: F401, E402


async def init_db() -> None:
    """Legacy local bootstrap; use ``alembic upgrade head`` for deployments."""
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
