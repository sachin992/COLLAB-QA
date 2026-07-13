from typing import Any, TypedDict
import re
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from sqlalchemy import select

from ..app.api.activity import activity_hub
from ..app.config import ROOT_DIR, settings
from ..app.db.models import User
from ..app.db.session import get_session
from ..gateway.client import gateway_client


class Task(TypedDict):
    tool: str
    args: dict[str, Any]


class SupervisorState(TypedDict, total=False):
    session_id: str
    user_id: str
    query: str
    intent: str
    sub_tasks: list[Task]
    results: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    final_answer: str
    errors: list[str]


llm = ChatOpenAI(model=settings.openai_model, api_key=settings.openai_api_key, temperature=0)


def _build_checkpointer():
    # Prefer persistent checkpoints for post-failure inspection; fallback keeps runtime compatible.
    try:
        from langgraph.checkpoint.aiosqlite import AsyncSqliteSaver

        checkpoint_dir = ROOT_DIR / "data" / "checkpoints"
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        checkpoint_path = Path(checkpoint_dir / "supervisor_graph.sqlite").as_posix()
        return AsyncSqliteSaver.from_conn_string(checkpoint_path)
    except Exception:
        return MemorySaver()


def _classify_intent(query: str) -> str:
    lower = query.lower()

    github_url = _extract_github_url(query)
    owner_repo = _extract_owner_repo(query)
    github_keywords = {
        "github",
        "repo",
        "repository",
        "pull request",
        "pr",
        "issue",
        "commit",
        "branch",
    }
    github_hint = bool(github_url) or bool(owner_repo) or any(token in lower for token in github_keywords)

    if github_hint:
        return "github"
    # Default route: if the query is not clearly GitHub-related, use document retrieval.
    return "document"


async def intent_classifier_node(state: SupervisorState) -> SupervisorState:
    query = state["query"]
    user_id = state["user_id"]
    user_role = _get_user_role(user_id)
    intent = _classify_intent(query)
    await activity_hub.publish(
        state["session_id"],
        {
            "stage": "intent_classifier",
            "query": query,
            "intent": intent,
        },
    )

    allowed_source_types = ["admin_kb_upload"]
    github_url = _extract_github_url(query)
    repo = _extract_owner_repo(query)

    tasks: list[Task] = []
    errors = list(state.get("errors", []))

    if intent == "document":
        tasks.append(
            {
                "tool": "search_docs",
                "args": {
                    "query": query,
                    "top_k": 4,
                    "user_id": user_id,
                    "user_role": user_role,
                    "allowed_source_types": allowed_source_types,
                },
            }
        )

    if intent == "github":
        if github_url:
            tasks.append(
                {
                    "tool": "github_profile_overview",
                    "args": {"github_url": github_url},
                }
            )
        elif repo:
            tasks.append(
                {
                    "tool": "github_repo_summary",
                    "args": {"repository": repo},
                }
            )
        else:
            # If no concrete GitHub target is provided, fallback to document retrieval.
            tasks.append(
                {
                    "tool": "search_docs",
                    "args": {
                        "query": query,
                        "top_k": 4,
                        "user_id": user_id,
                        "user_role": user_role,
                        "allowed_source_types": allowed_source_types,
                    },
                }
            )
            errors.append("GitHub query detected but no profile URL or owner/repo provided; used document search instead.")

    return {**state, "intent": intent, "sub_tasks": tasks, "errors": errors}


async def tool_node(state: SupervisorState) -> SupervisorState:
    await activity_hub.publish(
        state["session_id"],
        {
            "stage": "tool_node",
            "intent": state.get("intent", "document"),
            "tasks": state.get("sub_tasks", []),
        },
    )
    results: list[dict[str, Any]] = []
    errors = list(state.get("errors", []))

    for task in state.get("sub_tasks", []):
        try:
            tool_result = await gateway_client.call_tool(
                session_id=state["session_id"],
                tool_name=task["tool"],
                args=task["args"],
            )
            results.append({"tool": task["tool"], "result": tool_result})
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{task['tool']} failed: {exc}")

    return {**state, "results": results, "errors": errors}


async def synthesize_answer_node(state: SupervisorState) -> SupervisorState:
    await activity_hub.publish(
        state["session_id"],
        {
            "stage": "synthesize",
            "intent": state.get("intent", "document"),
        },
    )

    context_lines: list[str] = []
    citations: list[dict[str, Any]] = []
    for item in state.get("results", []):
        if item["tool"] == "search_docs":
            for hit in item["result"].get("results", []):
                context_lines.append(hit.get("text", ""))
                citations.append(
                    {
                        "doc_id": hit.get("doc_id", ""),
                        "chunk_id": hit.get("chunk_id", ""),
                        "source": hit.get("source", ""),
                    }
                )
        else:
            context_lines.append(str(item["result"]))
            if item["tool"] in {"github_profile_overview", "github_repo_summary"}:
                citations.append({"source": "github", "tool": item["tool"]})

    context_text = "\n".join(context_lines[:12])
    error_text = "\n".join(state.get("errors", []))

    prompt = [
        SystemMessage(
            content=(
                "You are a multi-source analyst. "
                "Use retrieved tool context when available. "
                "If context is missing, say so briefly and answer conservatively."
            )
        ),
        HumanMessage(
            content=(
                f"Intent: {state.get('intent', 'document')}\n"
                f"User query: {state['query']}\n\n"
                f"Context:\n{context_text}\n\n"
                f"Execution notes/errors:\n{error_text}\n\n"
                "Return concise answer with clear reasoning."
            )
        ),
    ]
    try:
        response = await llm.ainvoke(prompt)
        final_answer = response.content if isinstance(response.content, str) else str(response.content)
    except Exception as exc:  # noqa: BLE001
        errors = list(state.get("errors", []))
        errors.append(f"llm_generation_failed: {exc}")
        summary_context = context_text.strip()
        if summary_context:
            final_answer = (
                "I could not generate a full LLM response right now. "
                "Here is the retrieved context you can use:\n\n"
                f"{summary_context[:1800]}"
            )
        else:
            final_answer = (
                "I could not generate a response because the language model is currently unavailable "
                "and no retrieval context was found."
            )
        return {
            **state,
            "final_answer": final_answer,
            "citations": citations,
            "errors": errors,
        }
    return {
        **state,
        "final_answer": final_answer,
        "citations": citations,
    }


def build_graph():
    graph = StateGraph(SupervisorState)
    graph.add_node("intent_classifier", intent_classifier_node)
    graph.add_node("tool_node", tool_node)
    graph.add_node("synthesize", synthesize_answer_node)

    graph.set_entry_point("intent_classifier")
    graph.add_edge("intent_classifier", "tool_node")
    graph.add_edge("tool_node", "synthesize")
    graph.add_edge("synthesize", END)

    return graph.compile(checkpointer=_build_checkpointer())


def _get_user_role(user_id: str) -> str:
    session = get_session()
    user = session.execute(select(User).where(User.email == user_id)).scalar_one_or_none()
    session.close()
    return (user.role if user and user.role else "user").lower()


def _extract_github_url(query: str) -> str:
    match = re.search(r"https?://(?:www\.)?github\.com/[\w.-]+(?:/[\w.-]+)?", query, flags=re.IGNORECASE)
    return match.group(0) if match else ""


def _extract_owner_repo(query: str) -> str:
    match = re.search(r"\b([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)\b", query)
    if not match:
        return ""
    owner, repo = match.group(1), match.group(2)
    if owner.lower() in {"http", "https", "github.com"}:
        return ""
    return f"{owner}/{repo}"


compiled_graph = build_graph()


async def run_query(session_id: str, user_id: str, query: str) -> dict[str, Any]:
    config = {"configurable": {"thread_id": session_id}}
    initial_state: SupervisorState = {
        "session_id": session_id,
        "user_id": user_id,
        "query": query,
        "intent": "document",
        "sub_tasks": [],
        "results": [],
        "errors": [],
        "citations": [],
    }
    result = await compiled_graph.ainvoke(initial_state, config=config)
    return result
