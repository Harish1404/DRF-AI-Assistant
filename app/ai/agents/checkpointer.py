"""
Checkpointer configuration for LangGraph agents.

Provides an in-memory checkpointer (`MemorySaver`) for conversation state tracking,
session persistence, and multi-turn conversational memory.
"""

from langgraph.checkpoint.memory import MemorySaver


# Global in-memory checkpointer instance
memory_saver = MemorySaver()

# [YOU HAVE TO UPDATE HERE]:
# If persisting state across server restarts using PostgreSQL, replace or extend
# with AsyncPostgresSaver or PostgresSaver from langgraph.checkpoint.postgres
# e.g.:
# from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
# checkpointer = AsyncPostgresSaver.from_conn_string(settings.DATABASE_URL)

def get_checkpointer() -> MemorySaver:
    """
    Returns the configured checkpointer instance for LangGraph agents.
    """
    return memory_saver
