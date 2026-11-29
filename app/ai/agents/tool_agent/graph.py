"""
Graph definition for the Tool Agent.

This module provides the integration contract and execution structure for external
tools (such as Google Maps, geographic routing, address validation, etc.).
"""

import logging
from langgraph.graph import StateGraph, START, END

from app.ai.agents.tool_agent.state import ToolAgentState

# [YOU HAVE TO UPDATE HERE]:
# Import actual external tools, such as Google Maps tool from app.ai.tools.maps.tool
# from app.ai.tools.maps.tool import maps_tool

logger = logging.getLogger(__name__)


async def execute_tool_node(state: ToolAgentState) -> ToolAgentState:
    """
    Core node to run external tools based on query and context.
    """
    user_query = state.get("user_query", "")
    context = state.get("context", {})
    error_context = state.get("error_context")

    logger.info("Executing Tool Agent with query: %s", user_query)

    try:
        # [YOU HAVE TO UPDATE HERE]:
        # Connect actual external tools (Google Maps API, Geocoding, Distance Matrix, etc.)
        # Example:
        # tool_output = await maps_tool.run(user_query, context=context)

        prompt_with_feedback = user_query
        if error_context:
            prompt_with_feedback += f"\n[CORRECTION REQUIRED: {error_context}]"

        # Placeholder response demonstrating successful contract integration
        result_text = (
            f"Tool execution completed for: '{user_query}'."
        )

        return {
            "user_query": user_query,
            "context": context,
            "error_context": None,
            "response": result_text,
            "status": "success",
            "error": None,
            "metadata": {
                "agent": "tool_agent",
                "tools_used": ["maps_tool_placeholder"],
            },
        }

    except Exception as exc:
        logger.error("Tool Agent encountered an error: %s", exc, exc_info=True)
        return {
            "user_query": user_query,
            "context": context,
            "error_context": error_context,
            "response": None,
            "status": "error",
            "error": str(exc),
            "metadata": {"agent": "tool_agent"},
        }


# ──────────────────────────────────────────────────────────────
# Build Subgraph
# ──────────────────────────────────────────────────────────────

workflow = StateGraph(ToolAgentState)
workflow.add_node("execute_tool", execute_tool_node)

workflow.add_edge(START, "execute_tool")
workflow.add_edge("execute_tool", END)

tool_agent_graph = workflow.compile()
