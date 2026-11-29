"""
Supervisor Agent - Master Orchestration Graph.

Responsibilities:
1. Intake user queries and route them to appropriate sub-agents (single or multi-agent pipeline).
2. Support sequential execution, conditional routing, and context sharing between agents.
3. Monitor sub-agent execution, validating responses for quality and completeness.
4. Detect and localize errors, communicating corrective feedback back to the responsible agent.
5. Manage self-correction retry loops and graceful fallbacks without infinite recursion.
6. Synthesize multi-agent intermediate outputs into a unified final response.
7. Persist conversational state via LangGraph MemorySaver checkpointer.
"""

import json
import logging
import re
from typing import Any, Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from app.ai.agents.checkpointer import get_checkpointer
from app.ai.agents.eligiblity_agent.graph import eligibility_agent_graph
from app.ai.agents.executive_agent.graph import executive_agent_graph
from app.ai.agents.state import SupervisorState
from app.ai.agents.tool_agent.graph import tool_agent_graph

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
# Helper: LLM Provider Resolver
# ──────────────────────────────────────────────────────────────

def get_supervisor_llm():
    """
    Resolves the LLM for routing, response validation, and synthesis.
    Falls back gracefully if external modules are being restructured.
    """
    # [YOU HAVE TO UPDATE HERE]:
    # Connect to infra.llm.provider.active_primary_llm or build_router_llms()
    try:
        from infra.llm.provider import active_primary_llm
        if active_primary_llm is not None:
            return active_primary_llm
    except Exception:
        pass

    try:
        from app.core.config import settings
        if getattr(settings, "GROQ_API_KEY", None):
            from langchain_groq import ChatGroq
            return ChatGroq(
                model="openai/gpt-oss-20b",
                api_key=settings.GROQ_API_KEY,
                temperature=0.0,
            )
        if getattr(settings, "GEMINI_API_KEY", None):
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(
                model="gemini-3.5-flash-lite",
                api_key=settings.GEMINI_API_KEY,
            )
    except Exception as exc:
        logger.warning("Could not instantiate LLM for Supervisor: %s", exc)

    return None


# ──────────────────────────────────────────────────────────────
# Node 1: Supervisor Router & Planner
# ──────────────────────────────────────────────────────────────

SUPERVISOR_ROUTER_PROMPT = """You are the Supervisor Agent in an enterprise AI system.
Your job is to analyze the user request and determine the optimal execution plan.

Available Agents:
- "eligibility_agent": Handles qualification criteria, requirements, eligibility rules, and compliance policies.
- "executive_agent": Handles leadership briefs, executive summaries, management reports, and business metrics.
- "tool_agent": Handles geographic queries, Google Maps, navigation, coordinates, calculations, or external API actions.
- "direct_response": For greetings, conversational pleasantries, or general queries not requiring specialized agents.

Instructions:
1. Identify if the request requires a SINGLE agent, MULTIPLE agents in sequence, or a DIRECT response.
2. For multi-agent requests, specify the exact sequential order (e.g. if a query needs finding a branch location and checking eligibility for it, order: ["tool_agent", "eligibility_agent"]).
3. Respond ONLY in valid JSON format with the following keys:
   - "plan": List of agent names (strings) in execution order.
   - "intent": Brief explanation of the routing strategy.

Example outputs:
{"plan": ["eligibility_agent"], "intent": "User is inquiring about qualification guidelines."}
{"plan": ["tool_agent", "eligibility_agent"], "intent": "Requires location lookup first, followed by regional eligibility assessment."}
{"plan": ["direct_response"], "intent": "User is saying hello."}
"""


def _heuristic_router(query: str) -> dict[str, Any]:
    """Rule-based routing fallback when LLM is offline or unconfigured."""
    q = query.lower()

    # Greetings / pleasantries
    if re.search(r"^(hi|hello|hey|good\s*(morning|afternoon|evening)|help)\b", q):
        return {"plan": ["direct_response"], "intent": "Direct conversational greeting"}

    has_tool = any(k in q for k in ["map", "location", "distance", "near", "find center", "address", "route", "where"])
    has_eligibility = any(k in q for k in ["eligible", "eligibility", "qualify", "criteria", "rule", "grant", "policy"])
    has_executive = any(k in q for k in ["executive", "summary", "report", "leadership", "kpi", "board", "metrics"])

    plan = []
    if has_tool and has_eligibility:
        plan = ["tool_agent", "eligibility_agent"]
    elif has_executive and has_eligibility:
        plan = ["executive_agent", "eligibility_agent"]
    elif has_tool:
        plan = ["tool_agent"]
    elif has_executive:
        plan = ["executive_agent"]
    elif has_eligibility:
        plan = ["eligibility_agent"]
    else:
        plan = ["direct_response"]

    return {"plan": plan, "intent": "Rule-based heuristic routing"}


async def supervisor_route_node(state: SupervisorState) -> dict[str, Any]:
    """
    Analyzes the user prompt and establishes the execution plan.
    """
    user_query = state.get("user_query")
    if not user_query:
        # Extract from messages if user_query not set
        messages = state.get("messages", [])
        for m in reversed(messages):
            if isinstance(m, HumanMessage) or getattr(m, "type", "") == "human":
                user_query = m.content
                break
        if not user_query:
            user_query = "Hello"

    logger.info("Supervisor analyzing routing for query: %s", user_query)
    llm = get_supervisor_llm()

    plan_data = None
    if llm:
        try:
            prompt = [
                SystemMessage(content=SUPERVISOR_ROUTER_PROMPT),
                HumanMessage(content=f"User Request: {user_query}"),
            ]
            response = await llm.ainvoke(prompt)
            raw_text = response.content.strip()
            # Extract JSON block
            json_match = re.search(r"\{.*\}", raw_text, re.DOTALL)
            if json_match:
                plan_data = json.loads(json_match.group())
        except Exception as err:
            logger.warning("LLM routing failed, falling back to heuristic: %s", err)

    if not plan_data or not isinstance(plan_data.get("plan"), list) or not plan_data["plan"]:
        plan_data = _heuristic_router(user_query)

    plan = plan_data.get("plan", ["direct_response"])
    intent = plan_data.get("intent", "Routing determined")

    logger.info("Supervisor planned route: %s (Intent: %s)", plan, intent)

    return {
        "user_query": user_query,
        "plan": plan,
        "intent_description": intent,
        "current_step": 0,
        "active_agent": plan[0] if plan else "direct_response",
        "intermediate_outputs": state.get("intermediate_outputs", {}),
        "error_context": {},
        "retry_counts": state.get("retry_counts", {}),
        "max_retries_per_agent": state.get("max_retries_per_agent", 2),
        "total_steps_executed": state.get("total_steps_executed", 0) + 1,
        "max_total_steps": state.get("max_total_steps", 10),
        "is_validated": False,
        "status": "in_progress",
    }


# ──────────────────────────────────────────────────────────────
# Node 2: Supervisor Dispatcher
# ──────────────────────────────────────────────────────────────

async def supervisor_dispatcher_node(state: SupervisorState) -> dict[str, Any]:
    """
    Selects the current agent from the plan to execute.
    """
    plan = state.get("plan", ["direct_response"])
    current_step = state.get("current_step", 0)
    total_steps = state.get("total_steps_executed", 0) + 1

    if current_step < len(plan):
        target_agent = plan[current_step]
    else:
        target_agent = "finalize"

    logger.info(
        "Dispatcher: Step %d of %d -> Target Agent: %s",
        current_step + 1,
        len(plan),
        target_agent,
    )

    return {
        "active_agent": target_agent,
        "total_steps_executed": total_steps,
    }


# ──────────────────────────────────────────────────────────────
# Node 3: Sub-Agent Invocation Wrappers
# ──────────────────────────────────────────────────────────────

async def call_eligibility_agent(state: SupervisorState) -> dict[str, Any]:
    """Invokes the Eligibility Agent subgraph with shared context and corrective feedback."""
    agent_name = "eligibility_agent"
    user_query = state.get("user_query", "")
    context = state.get("intermediate_outputs", {})
    error_feedback = state.get("error_context", {}).get(agent_name)

    logger.info("Supervisor calling %s (Has feedback: %s)", agent_name, bool(error_feedback))

    try:
        sub_state = {
            "user_query": user_query,
            "context": context,
            "error_context": error_feedback,
            "status": "pending",
        }
        result = await eligibility_agent_graph.ainvoke(sub_state)
        output = result.get("response")
        error = result.get("error")
        status = result.get("status", "success")
    except Exception as exc:
        logger.error("Exception calling %s: %s", agent_name, exc, exc_info=True)
        output = None
        error = str(exc)
        status = "error"

    intermediate = dict(state.get("intermediate_outputs", {}))
    if output:
        intermediate[agent_name] = output

    return {
        "active_agent": agent_name,
        "intermediate_outputs": intermediate,
        "validation_feedback": error if status == "error" else None,
        "is_validated": False,  # Pending supervisor validation
    }


async def call_executive_agent(state: SupervisorState) -> dict[str, Any]:
    """Invokes the Executive Agent subgraph with shared context and corrective feedback."""
    agent_name = "executive_agent"
    user_query = state.get("user_query", "")
    context = state.get("intermediate_outputs", {})
    error_feedback = state.get("error_context", {}).get(agent_name)

    logger.info("Supervisor calling %s (Has feedback: %s)", agent_name, bool(error_feedback))

    try:
        sub_state = {
            "user_query": user_query,
            "context": context,
            "error_context": error_feedback,
            "status": "pending",
        }
        result = await executive_agent_graph.ainvoke(sub_state)
        output = result.get("response")
        error = result.get("error")
        status = result.get("status", "success")
    except Exception as exc:
        logger.error("Exception calling %s: %s", agent_name, exc, exc_info=True)
        output = None
        error = str(exc)
        status = "error"

    intermediate = dict(state.get("intermediate_outputs", {}))
    if output:
        intermediate[agent_name] = output

    return {
        "active_agent": agent_name,
        "intermediate_outputs": intermediate,
        "validation_feedback": error if status == "error" else None,
        "is_validated": False,
    }


async def call_tool_agent(state: SupervisorState) -> dict[str, Any]:
    """Invokes the Tool Agent subgraph with shared context and corrective feedback."""
    agent_name = "tool_agent"
    user_query = state.get("user_query", "")
    context = state.get("intermediate_outputs", {})
    error_feedback = state.get("error_context", {}).get(agent_name)

    logger.info("Supervisor calling %s (Has feedback: %s)", agent_name, bool(error_feedback))

    try:
        sub_state = {
            "user_query": user_query,
            "context": context,
            "error_context": error_feedback,
            "status": "pending",
        }
        result = await tool_agent_graph.ainvoke(sub_state)
        output = result.get("response")
        error = result.get("error")
        status = result.get("status", "success")
    except Exception as exc:
        logger.error("Exception calling %s: %s", agent_name, exc, exc_info=True)
        output = None
        error = str(exc)
        status = "error"

    intermediate = dict(state.get("intermediate_outputs", {}))
    if output:
        intermediate[agent_name] = output

    return {
        "active_agent": agent_name,
        "intermediate_outputs": intermediate,
        "validation_feedback": error if status == "error" else None,
        "is_validated": False,
    }


async def call_direct_response(state: SupervisorState) -> dict[str, Any]:
    """Generates a direct conversational response for non-agent queries."""
    user_query = state.get("user_query", "Hello")
    llm = get_supervisor_llm()

    if llm:
        try:
            resp = await llm.ainvoke([
                SystemMessage(content="You are a helpful and polite enterprise AI assistant. Greet the user and offer assistance."),
                HumanMessage(content=user_query),
            ])
            text = resp.content
        except Exception:
            text = "Hello! I am your AI assistant. How can I help you today with eligibility, executive briefs, or tools?"
    else:
        text = "Hello! I am your AI assistant. How can I assist you with your requests today?"

    intermediate = dict(state.get("intermediate_outputs", {}))
    intermediate["direct_response"] = text

    return {
        "active_agent": "direct_response",
        "intermediate_outputs": intermediate,
        "is_validated": True,
        "validation_feedback": "Direct response generated successfully",
    }


# ──────────────────────────────────────────────────────────────
# Node 4: Supervisor Response Validator & Error Detector
# ──────────────────────────────────────────────────────────────

SUPERVISOR_VALIDATOR_PROMPT = """You are the Supervisor Validator in an enterprise multi-agent system.
Your responsibility is to strictly validate whether the agent's output is appropriate, helpful, and error-free.

User Query: {user_query}
Active Agent: {agent_name}
Agent Output: {agent_output}

Instructions:
1. Verify if the output actually answers or contributes toward answering the user request.
2. Flag if the response is empty, an unhandled exception, a refusal, or completely off-topic.
3. Respond ONLY in valid JSON format:
   {{
     "is_valid": true | false,
     "feedback": "Detailed reason if invalid, or 'Approved' if valid."
   }}
"""


async def supervisor_validate_node(state: SupervisorState) -> dict[str, Any]:
    """
    Validates the active agent's output and detects execution or quality errors.
    If invalid, formats actionable corrective feedback for the agent.
    """
    active_agent = state.get("active_agent")
    user_query = state.get("user_query", "")
    intermediate = state.get("intermediate_outputs", {})
    output = intermediate.get(active_agent)
    prior_feedback = state.get("validation_feedback")

    retry_counts = dict(state.get("retry_counts", {}))
    error_context = dict(state.get("error_context", {}))
    current_step = state.get("current_step", 0)

    # If direct response or already flagged, check quick heuristics
    if active_agent == "direct_response":
        return {
            "is_validated": True,
            "validation_feedback": "Direct response approved",
            "current_step": current_step + 1,
        }

    # Check 1: Did an explicit execution error occur?
    if prior_feedback and "error" in prior_feedback.lower():
        is_valid = False
        feedback = f"Execution error detected in {active_agent}: {prior_feedback}"
    # Check 2: Empty or null output
    elif not output or not str(output).strip():
        is_valid = False
        feedback = f"{active_agent} returned an empty response. A substantive response is required."
    else:
        # Check 3: LLM validation check
        llm = get_supervisor_llm()
        if llm:
            try:
                val_prompt = SUPERVISOR_VALIDATOR_PROMPT.format(
                    user_query=user_query,
                    agent_name=active_agent,
                    agent_output=output,
                )
                res = await llm.ainvoke([HumanMessage(content=val_prompt)])
                json_match = re.search(r"\{.*\}", res.content.strip(), re.DOTALL)
                if json_match:
                    val_data = json.loads(json_match.group())
                    is_valid = bool(val_data.get("is_valid", True))
                    feedback = val_data.get("feedback", "Validated")
                else:
                    is_valid = True
                    feedback = "Heuristic approval"
            except Exception as err:
                logger.warning("LLM validation call failed: %s", err)
                is_valid = True
                feedback = "Fallback auto-validation"
        else:
            is_valid = True
            feedback = "Basic validation passed"

    logger.info("Validation for %s: is_valid=%s, feedback=%s", active_agent, is_valid, feedback)

    if is_valid:
        # Success: clear error context and advance plan step
        if active_agent in error_context:
            error_context.pop(active_agent, None)
        return {
            "is_validated": True,
            "validation_feedback": feedback,
            "error_context": error_context,
            "current_step": current_step + 1,
        }
    else:
        # Failure: record error and increment retry count for this agent
        current_retries = retry_counts.get(active_agent, 0) + 1
        retry_counts[active_agent] = current_retries
        error_context[active_agent] = feedback

        return {
            "is_validated": False,
            "validation_feedback": feedback,
            "error_context": error_context,
            "retry_counts": retry_counts,
        }


# ──────────────────────────────────────────────────────────────
# Node 5: Supervisor Synthesizer (Finalizer)
# ──────────────────────────────────────────────────────────────

async def supervisor_synthesizer_node(state: SupervisorState) -> dict[str, Any]:
    """
    Synthesizes intermediate outputs from executed agents into a cohesive final response.
    """
    intermediate = state.get("intermediate_outputs", {})
    user_query = state.get("user_query", "")
    messages = list(state.get("messages", []))

    logger.info("Supervisor synthesizing final answer. Intermediate outputs from: %s", list(intermediate.keys()))

    if len(intermediate) == 1:
        # Single agent output
        final_text = next(iter(intermediate.values()))
    elif len(intermediate) > 1:
        # Multi-agent synthesis
        llm = get_supervisor_llm()
        if llm:
            try:
                formatted_parts = "\n\n".join(
                    f"### Output from {agent}:\n{content}"
                    for agent, content in intermediate.items()
                )
                synth_prompt = (
                    f"User Query: {user_query}\n\n"
                    f"The following agents completed their specialized parts of the request:\n"
                    f"{formatted_parts}\n\n"
                    f"Synthesize these outputs into a single, cohesive, well-structured, "
                    f"and professional final response for the user. Do not mention internal agent names."
                )
                res = await llm.ainvoke([
                    SystemMessage(content="You are an enterprise AI synthesizer."),
                    HumanMessage(content=synth_prompt),
                ])
                final_text = res.content
            except Exception as err:
                logger.warning("Synthesis LLM failed, concatenating results: %s", err)
                final_text = "\n\n".join(str(v) for v in intermediate.values())
        else:
            final_text = "\n\n".join(str(v) for v in intermediate.values())
    else:
        final_text = "I apologize, but no output could be produced for your request."

    messages.append(AIMessage(content=final_text))

    return {
        "final_response": final_text,
        "messages": messages,
        "status": "completed",
    }


# ──────────────────────────────────────────────────────────────
# Node 6: Supervisor Fallback Handler
# ──────────────────────────────────────────────────────────────

async def supervisor_fallback_node(state: SupervisorState) -> dict[str, Any]:
    """
    Gracefully handles agent execution failures or exceeded retry thresholds.
    """
    active_agent = state.get("active_agent", "Agent")
    feedback = state.get("validation_feedback", "Unable to complete request")
    intermediate = state.get("intermediate_outputs", {})
    messages = list(state.get("messages", []))

    logger.error("Supervisor fallback triggered for %s. Reason: %s", active_agent, feedback)

    if intermediate:
        partial_info = "\n\nPartial information gathered:\n" + "\n".join(
            f"- {k}: {v}" for k, v in intermediate.items()
        )
    else:
        partial_info = ""

    fallback_text = (
        f"I encountered an issue while processing your request through the {active_agent}. "
        f"Details: {feedback}.{partial_info}\n\n"
        f"Please try rephrasing your request or providing additional details."
    )

    messages.append(AIMessage(content=fallback_text))

    return {
        "final_response": fallback_text,
        "messages": messages,
        "status": "fallback",
    }


# ──────────────────────────────────────────────────────────────
# Conditional Edge Functions
# ──────────────────────────────────────────────────────────────

def route_dispatcher_edge(state: SupervisorState) -> str:
    """Routes from dispatcher to the selected agent node."""
    active_agent = state.get("active_agent")
    if active_agent == "eligibility_agent":
        return "eligibility_agent"
    elif active_agent == "executive_agent":
        return "executive_agent"
    elif active_agent == "tool_agent":
        return "tool_agent"
    elif active_agent == "direct_response":
        return "direct_response"
    else:
        return "synthesizer"


def validate_branch_edge(state: SupervisorState) -> str:
    """
    Decides next action based on validation results:
    - retry: re-invoke same agent with corrective feedback
    - fallback: retries or total lifecycle steps exceeded
    - next_step: advance to next planned agent in multi-agent sequence
    - finalize: all planned steps completed successfully
    """
    total_steps = state.get("total_steps_executed", 0)
    max_total = state.get("max_total_steps", 10)

    # 1. Infinite loop check
    if total_steps >= max_total:
        logger.warning("Total steps threshold reached (%d/%d). Routing to fallback.", total_steps, max_total)
        return "fallback"

    is_validated = state.get("is_validated", False)
    active_agent = state.get("active_agent", "")
    retry_counts = state.get("retry_counts", {})
    max_retries = state.get("max_retries_per_agent", 2)
    agent_retries = retry_counts.get(active_agent, 0)

    # 2. Validation failed
    if not is_validated:
        if agent_retries <= max_retries:
            logger.info("Retrying agent %s (Attempt %d/%d)", active_agent, agent_retries, max_retries)
            # Route back directly to the offending agent
            return active_agent
        else:
            logger.warning("Agent %s exceeded retry limit (%d). Routing to fallback.", active_agent, max_retries)
            return "fallback"

    # 3. Validation passed: Check if more agents in plan remain
    plan = state.get("plan", [])
    current_step = state.get("current_step", 0)

    if current_step < len(plan):
        return "dispatcher"
    else:
        return "synthesizer"


# ──────────────────────────────────────────────────────────────
# Supervisor Graph Construction
# ──────────────────────────────────────────────────────────────

def create_supervisor_graph():
    """
    Builds and compiles the complete Supervisor Agent StateGraph.
    """
    graph = StateGraph(SupervisorState)

    # Add all core nodes
    graph.add_node("router", supervisor_route_node)
    graph.add_node("dispatcher", supervisor_dispatcher_node)
    graph.add_node("eligibility_agent", call_eligibility_agent)
    graph.add_node("executive_agent", call_executive_agent)
    graph.add_node("tool_agent", call_tool_agent)
    graph.add_node("direct_response", call_direct_response)
    graph.add_node("validator", supervisor_validate_node)
    graph.add_node("synthesizer", supervisor_synthesizer_node)
    graph.add_node("fallback", supervisor_fallback_node)

    # Entry point
    graph.add_edge(START, "router")
    graph.add_edge("router", "dispatcher")

    # Dispatcher routing
    graph.add_conditional_edges(
        "dispatcher",
        route_dispatcher_edge,
        {
            "eligibility_agent": "eligibility_agent",
            "executive_agent": "executive_agent",
            "tool_agent": "tool_agent",
            "direct_response": "direct_response",
            "synthesizer": "synthesizer",
        },
    )

    # All agent nodes route into the supervisor validator
    graph.add_edge("eligibility_agent", "validator")
    graph.add_edge("executive_agent", "validator")
    graph.add_edge("tool_agent", "validator")
    graph.add_edge("direct_response", "validator")

    # Validation branching: retry offending agent, proceed to next, finalize, or fallback
    graph.add_conditional_edges(
        "validator",
        validate_branch_edge,
        {
            "eligibility_agent": "eligibility_agent",
            "executive_agent": "executive_agent",
            "tool_agent": "tool_agent",
            "dispatcher": "dispatcher",
            "synthesizer": "synthesizer",
            "fallback": "fallback",
        },
    )

    # Terminal edges
    graph.add_edge("synthesizer", END)
    graph.add_edge("fallback", END)

    # Compile with MemorySaver checkpointer
    checkpointer = get_checkpointer()
    compiled_graph = graph.compile(checkpointer=checkpointer)
    return compiled_graph


# Application-level compiled supervisor graph
supervisor_graph = create_supervisor_graph()
