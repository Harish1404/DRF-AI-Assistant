from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from infra.db.tables import Source, Chunk


# ==================================================
# SOURCES CRUD
# ==================================================

async def create_source(
    db: AsyncSession,
    filename: str,
    file_hash: str,
    file_size: int | None = None,
    chunking_version: str = "v1",
    embedding: dict | None = None
):
    """
    Create a source record.

    Returns existing source if the file_hash
    already exists.
    """

    existing = await get_source_by_hash(
        db,
        file_hash
    )

    if existing:
        return existing

    source = Source(
        filename=filename,
        file_hash=file_hash,
        file_size=file_size,
        chunking_version=chunking_version,
        embedding=embedding or {},
        ingestion_status="pending"
    )

    try:
        db.add(source)
        await db.commit()
        await db.refresh(source)

        return source

    except Exception:
        await db.rollback()
        raise


async def get_source_by_id(
    db: AsyncSession,
    source_id: UUID
):
    """Get source using its UUID."""

    result = await db.execute(
        select(Source).where(
            Source.id == source_id
        )
    )

    return result.scalar_one_or_none()


async def get_source_by_hash(
    db: AsyncSession,
    file_hash: str
):
    """Find an existing source using SHA-256 hash."""

    result = await db.execute(
        select(Source).where(
            Source.file_hash == file_hash
        )
    )

    return result.scalar_one_or_none()


async def get_all_sources(
    db: AsyncSession
):
    """Get all sources, newest first."""

    result = await db.execute(
        select(Source).order_by(
            Source.uploaded_at.desc()
        )
    )

    return result.scalars().all()


async def update_ingestion_status(
    db: AsyncSession,
    source_id: UUID,
    status: str
):
    """
    Update source ingestion status.

    Supported:
    pending, processing, completed, failed
    """

    allowed_statuses = {
        "pending",
        "processing",
        "completed",
        "failed"
    }

    if status not in allowed_statuses:
        raise ValueError("Invalid ingestion status")

    try:
        values = {"ingestion_status": status}

        if status == "completed":
            values["ingested_at"] = datetime.now(timezone.utc)

        elif status in {"pending", "processing", "failed"}:
            values["ingested_at"] = None

        result = await db.execute(
            update(Source)
            .where(Source.id == source_id)
            .values(**values)
        )

        await db.commit()

        return result.rowcount > 0

    except Exception:
        await db.rollback()
        raise


async def delete_source(
    db: AsyncSession,
    source_id: UUID
):
    """
    Delete a source.
    Associated chunks are deleted automatically
    through ON DELETE CASCADE.
    """

    try:
        result = await db.execute(
            delete(Source).where(
                Source.id == source_id
            )
        )

        await db.commit()

        return result.rowcount > 0

    except Exception:
        await db.rollback()
        raise


# ==================================================
# CHUNKS CRUD
# ==================================================

async def create_chunks(
    db: AsyncSession,
    source_id: UUID,
    chunks: list[dict],
    replace_existing: bool = False
):
    """
    Insert multiple chunks for a source.

    Expected input:

    [
        {
            "filename": "python.pdf",
            "chunk_index": 0,
            "page_number": 1,
            "text": "Python is a programming language.",
            "embedding": [0.1, 0.2, ...]
        }
    ]
    """

    source = await get_source_by_id(
        db,
        source_id
    )

    if not source:
        raise ValueError("Source not found")

    try:
        if replace_existing:
            await db.execute(
                delete(Chunk).where(
                    Chunk.source_id == source_id
                )
            )

        chunk_objects = []

        for chunk_data in chunks:

            chunk = Chunk(
                source_id=source_id,
                filename=chunk_data.get(
                    "filename", source.filename
                ),
                chunk_index=chunk_data["chunk_index"],
                page_number=chunk_data.get("page_number"),
                text=chunk_data["text"],
                embedding=chunk_data.get("embedding")
            )

            chunk_objects.append(chunk)

        db.add_all(chunk_objects)

        await db.flush()

        # Update total chunk count
        source.chunk_count = len(
            await db.scalars(
                select(Chunk.id).where(
                    Chunk.source_id == source_id
                )
            )
        )

        await db.commit()

        return chunk_objects

    except Exception:
        await db.rollback()
        raise


async def get_chunks_by_source(
    db: AsyncSession,
    source_id: UUID
):
    """Get all chunks belonging to a source."""

    result = await db.execute(
        select(Chunk)
        .where(Chunk.source_id == source_id)
        .order_by(Chunk.chunk_index)
    )

    return result.scalars().all()


async def get_chunk_by_id(
    db: AsyncSession,
    chunk_id: UUID
):
    """Get an individual chunk."""

    result = await db.execute(
        select(Chunk).where(
            Chunk.id == chunk_id
        )
    )

    return result.scalar_one_or_none()


async def delete_chunks_by_source(
    db: AsyncSession,
    source_id: UUID
):
    """Delete all chunks belonging to a source."""

    try:
        result = await db.execute(
            delete(Chunk).where(
                Chunk.source_id == source_id
            )
        )

        # Reset chunk count
        await db.execute(
            update(Source)
            .where(Source.id == source_id)
            .values(chunk_count=0)
        )

        await db.commit()

        return result.rowcount

    except Exception:
        await db.rollback()
        raise


# ==================================================
# COMPLETE INGESTION
# ==================================================

async def complete_ingestion(
    db: AsyncSession,
    source_id: UUID,
    chunks: list[dict]
):
    """
    Atomically:
    1. Replace existing chunks.
    2. Insert newly generated chunks.
    3. Update chunk_count.
    4. Mark source as completed.
    5. Set ingested_at.

    All database changes succeed or roll back together.
    """

    try:
        source = await get_source_by_id(
            db,
            source_id
        )

        if not source:
            raise ValueError("Source not found")

        # Remove old chunks during re-ingestion
        await db.execute(
            delete(Chunk).where(
                Chunk.source_id == source_id
            )
        )

        # Prepare new chunk records
        chunk_objects = [
            Chunk(
                source_id=source_id,
                filename=chunk.get(
                    "filename", source.filename
                ),
                chunk_index=chunk["chunk_index"],
                page_number=chunk.get("page_number"),
                text=chunk["text"],
                embedding=chunk.get("embedding")
            )
            for chunk in chunks
        ]

        db.add_all(chunk_objects)

        # Update source information
        source.chunk_count = len(chunk_objects)
        source.ingestion_status = "completed"
        source.ingested_at = datetime.now(timezone.utc)

        await db.commit()

        return {
            "source_id": str(source.id),
            "filename": source.filename,
            "chunk_count": source.chunk_count,
            "ingestion_status": source.ingestion_status
        }

    except Exception:
        await db.rollback()
        raise


# ==================================================
# VECTOR SEARCH
# ==================================================

async def retrieve_chunks(
    session,
    knowledge_type: str,
    query_embedding: list[float],
    limit: int = 5,
):
    statement = (
        select(Chunk)
        .join(Source, Chunk.source_id == Source.id)
        .where(
            Source.knowledge_type == knowledge_type,
            Source.ingestion_status == "completed",
        )
        .order_by(
            Chunk.embedding.cosine_distance(query_embedding)
        )
        .limit(limit)
    )

    result = await session.execute(statement)

    return result.scalars().all()
