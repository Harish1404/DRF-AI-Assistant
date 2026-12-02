from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession
)

from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


# Base class for all database models
class Base(DeclarativeBase):
    pass


def _get_async_database_url(uri: str) -> str:
    """Ensure SQLAlchemy uses the asyncpg driver for PostgreSQL URIs."""
    if uri.startswith("postgres://"):
        return uri.replace("postgres://", "postgresql+asyncpg://", 1)
    if uri.startswith("postgresql://"):
        return uri.replace("postgresql://", "postgresql+asyncpg://", 1)
    return uri


# Create async database engine
engine = create_async_engine(
    _get_async_database_url(settings.SUPABASE_URI),
    echo=False,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    connect_args={
        "ssl": "require"
    }
)


# Create session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False
)


# Dependency for FastAPI routes
async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


# Database lifecycle
async def connect_to_db():
    try:
        async with engine.begin() as connection:
            await connection.run_sync(lambda conn: None)

        logger.info("PostgreSQL connected successfully!")

    except Exception as e:
        logger.error(f"PostgreSQL connection failed: {e}")
        raise


async def close_db():
    await engine.dispose()
    logger.info("PostgreSQL connection closed.")
