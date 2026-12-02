import uuid

from datetime import datetime
from typing import Any

from sqlalchemy import (
    String,
    Integer,
    BigInteger,
    Text,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
    Index,
    func,
    text,
)

from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pgvector.sqlalchemy import Vector

from infra.db.session import Base


# ==================================================
# SOURCES TABLE
# ==================================================

class Source(Base):

    __tablename__ = "sources"

    __table_args__ = (
        CheckConstraint(
            "knowledge_type IN ('eligibility', 'academic')",
            name="check_knowledge_type",
        ),
        CheckConstraint(
            "ingestion_status IN "
            "('pending', 'processing', 'partial', 'completed', 'failed')",
            name="check_ingestion_status",
        ),
        UniqueConstraint(
            "file_hash",
            "knowledge_type",
            name="uq_source_hash_knowledge_type",
        ),
        Index(
            "ix_sources_knowledge_type",
            "knowledge_type",
        ),
        Index(
            "ix_sources_ingestion_status",
            "ingestion_status",
        ),
    )

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    # Original filename
    filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # SHA-256 hash for duplicate detection
    file_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    # File size in bytes
    file_size: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )

    # File MIME type
    mime_type: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # Original file storage location
    storage_key: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    # Knowledge category
    # eligibility / academic
    knowledge_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # File upload timestamp
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Successful ingestion timestamp
    ingested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Last update timestamp
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # pending / processing / partial / completed / failed
    ingestion_status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        server_default="pending",
        nullable=False,
    )

    # Error details if ingestion fails
    ingestion_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Total number of generated chunks
    chunk_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    # Version of chunking strategy
    chunking_version: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="v1",
        server_default="v1",
    )

    # Chunking configuration
    # Example: {"chunk_size": 1000, "chunk_overlap": 200}
    chunking_config: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        server_default=text("'{}'::jsonb"),
        nullable=False,
    )

    # Embedding model configuration
    # Example:
    # {
    #     "provider": "google",
    #     "model": "gemini-embedding-001",
    #     "dimensions": 3072
    # }
    embedding_config: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        server_default=text("'{}'::jsonb"),
        nullable=False,
    )

    # One source -> many chunks
    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


# ==================================================
# CHUNKS TABLE
# ==================================================

class Chunk(Base):

    __tablename__ = "chunks"

    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "chunk_index",
            name="uq_source_chunk_index",
        ),
        CheckConstraint(
            "embedding_status IN "
            "('pending', 'processing', 'completed', 'failed')",
            name="check_embedding_status",
        ),
        Index(
            "ix_chunks_source_id",
            "source_id",
        ),
        Index(
            "ix_chunks_embedding_status",
            "embedding_status",
        ),
    )

    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    # Foreign key to sources
    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Original filename (useful for retrieval and SSE events)
    filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # Position inside the document
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # PDF page number
    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    # Extracted chunk text
    text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # Content type: text / table
    content_type: Mapped[str] = mapped_column(
        String(20),
        default="text",
        server_default="text",
        nullable=False,
    )

    # Number of tokens in the chunk
    token_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    # Additional chunk information
    # Example: {"section": "Admission Requirements"}
    chunk_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        server_default=text("'{}'::jsonb"),
        nullable=False,
    )

    # Structured content for extracted PDF tables
    # Example: {"headers": [...], "rows": [[...], [...]]}
    structured_content: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    # Embedding generation status
    # pending / processing / completed / failed
    embedding_status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        server_default="pending",
        nullable=False,
    )

    # Actual embedding vector
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(3072),
        nullable=True,
    )

    # Relationship back to source
    source: Mapped["Source"] = relationship(
        back_populates="chunks",
    )
