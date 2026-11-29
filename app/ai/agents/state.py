"""
Global State definition for the Supervisor Agent and Multi-Agent Orchestration.

Manages conversational state, multi-agent execution plans, sequential/conditional
context handover, retry limits, error localization, and response validation.
"""

from typing import Any, Literal, Optional
from typing_extensions import TypedDict
from langchain_core.messages import BaseMessage


AgentName = Literal[
    "eligibility_agent",
    "executive_agent",
    "tool_agent",
    "direct_response",
    "finalize",
]


class AgentExecutionRecord(TypedDict, total=False):
    """Execution record for each agent step."""
    agent: str
    status: Literal["success", "error", "retry", "fallback"]
    output: Optional[str]
    error: Optional[str]
    retries: int


class SupervisorState(TypedDict, total=False):
    """
    State managed by the Supervisor Agent throughout the entire orchestration lifecycle.

    Attributes:
        messages: Conversational message history.
        user_query: The raw prompt or question submitted by the user.
        intent_description: High-level reasoning for the chosen routing strategy.
        plan: Ordered list of agents scheduled to execute.
              Single agent: ['eligibility_agent']
              Multi-agent:  ['tool_agent', 'eligibility_agent']
              Direct:       ['direct_response']
        current_step: Current index in the execution plan.
        active_agent: Currently executing agent.
        intermediate_outputs: Dictionary mapping agent name to its generated output,
                              allowing downstream agents to consume upstream results.
        error_context: Targeted corrective feedback or exception details for an agent.
        retry_counts: Number of retry attempts made per agent.
        max_retries_per_agent: Maximum self-correction attempts per agent (default: 2).
        total_steps_executed: Total node executions to prevent infinite cycles.
        max_total_steps: Safety threshold for total lifecycle steps (default: 10).
        is_validated: Whether the active response has passed quality validation.
        validation_feedback: Reason for passing or rejecting the response.
        final_response: The synthesized final response delivered to the user.
        status: Global workflow status ('in_progress', 'completed', 'fallback').
    """
    messages: list[BaseMessage]
    user_query: str
    intent_description: Optional[str]
    plan: list[str]
    current_step: int
    active_agent: Optional[str]
    intermediate_outputs: dict[str, Any]
    error_context: dict[str, str]
    retry_counts: dict[str, int]
    max_retries_per_agent: int
    total_steps_executed: int
    max_total_steps: int
    is_validated: bool
    validation_feedback: Optional[str]
    final_response: Optional[str]
    status: Literal["in_progress", "completed", "fallback", "failed"]
