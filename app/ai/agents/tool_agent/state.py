"""
State schema for the Tool Agent.
"""

from typing import Any, Optional
from typing_extensions import TypedDict


class ToolAgentState(TypedDict, total=False):
    """
    State contract for the Tool Agent (e.g. Google Maps, external calculations).

    Attributes:
        user_query: The incoming prompt or tool instruction.
        context: Contextual data passed from preceding agents in a multi-agent plan.
        error_context: Corrective instructions provided by the Supervisor if retrying.
        response: Output generated from tool execution.
        status: Execution status ('success', 'error', 'pending').
        error: Detailed error message if execution fails.
        metadata: Domain-specific metadata (e.g., tool names executed, raw tool responses).
    """
    user_query: str
    context: dict[str, Any]
    error_context: Optional[str]
    response: Optional[str]
    status: str
    error: Optional[str]
    metadata: dict[str, Any]
