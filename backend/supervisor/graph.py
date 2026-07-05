from typing import Any, TypedDict
import re

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from ..app.activity import activity_hub
from ..app.config import settings
from ..app.db import get_conn
from ..gateway.client import gateway_client


class Task(TypedDict):
    tool: str
    args: dict[str, Any]


class SupervisorState(TypedDict, total=False):
    session_id: str
    user_id: str
    query: str
    sub_tasks: list[Task]
    results: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    final_answer: str
    errors: list[str]
    dispatch_attempts: int


llm = ChatOpenAI(model=settings.openai_model, api_key=settings.openai_api_key, temperature=0)


async def deconstruct_query_node(state: SupervisorState) -> SupervisorState:
    query = state["query"]
    user_id = state["user_id"]
    user_role = _get_user_role(user_id)
    await activity_hub.publish(state["session_id"], {"stage": "deconstruct", "query": query})

    allowed_source_types = ["frontend_upload", "folder_ingest", "admin_kb_upload"]

    tasks: list[Task] = [
        {
            "tool": "search_docs",
            "args": {
                "query": query,
                "top_k": 4,
                "user_id": user_id,
                "user_role": user_role,
                "allowed_source_types": allowed_source_types,
            },
        },
    ]
    if "compare" in query.lower():
        tasks.append(
            {
                "tool": "compare_documents",
                "args": {"doc_id_a": "doc_a", "doc_id_b": "doc_b"},
            }
        )

    github_url = _extract_github_url(query)
    repo = _extract_owner_repo(query)
    if "github" in query.lower() or github_url or repo:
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
            errors = list(state.get("errors", []))
            errors.append("Provide GitHub details (profile URL or owner/repo) to fetch GitHub data.")
            return {**state, "sub_tasks": tasks, "errors": errors}

    return {**state, "sub_tasks": tasks, "errors": []}


async def dispatch_parallel_node(state: SupervisorState) -> SupervisorState:
    await activity_hub.publish(state["session_id"], {"stage": "dispatch", "tasks": state["sub_tasks"]})
    results: list[dict[str, Any]] = []
    errors = list(state.get("errors", []))

    for task in state["sub_tasks"]:
        try:
            tool_result = await gateway_client.call_tool(
                session_id=state["session_id"],
                tool_name=task["tool"],
                args=task["args"],
            )
            results.append({"tool": task["tool"], "result": tool_result})
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{task['tool']} failed: {exc}")

    return {
        **state,
        "results": results,
        "errors": errors,
        "dispatch_attempts": int(state.get("dispatch_attempts", 0)) + 1,
    }


async def validate_result_node(state: SupervisorState) -> SupervisorState:
    has_errors = len(state.get("errors", [])) > 0
    await activity_hub.publish(
        state["session_id"],
        {
            "stage": "validate",
            "status": "retry" if has_errors else "ok",
            "errors": state.get("errors", []),
        },
    )
    return state


async def synthesize_answer_node(state: SupervisorState) -> SupervisorState:
    await activity_hub.publish(state["session_id"], {"stage": "synthesize"})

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
        SystemMessage(content="You are a document analyst. Use supplied context only."),
        HumanMessage(
            content=(
                f"User query: {state['query']}\n\n"
                f"Context:\n{context_text}\n\n"
                f"Execution notes/errors:\n{error_text}\n\n"
                "Return concise answer with clear reasoning."
            )
        ),
    ]
    response = await llm.ainvoke(prompt)
    return {
        **state,
        "final_answer": response.content if isinstance(response.content, str) else str(response.content),
        "citations": citations,
    }


def route_after_validate(state: SupervisorState) -> str:
    errors = state.get("errors") or []
    guidance_only = any("Provide GitHub details" in err for err in errors)
    if errors and not guidance_only and int(state.get("dispatch_attempts", 0)) < 2:
        return "dispatch"
    return "synthesize"


def build_graph():
    graph = StateGraph(SupervisorState)
    graph.add_node("deconstruct", deconstruct_query_node)
    graph.add_node("dispatch", dispatch_parallel_node)
    graph.add_node("validate", validate_result_node)
    graph.add_node("synthesize", synthesize_answer_node)

    graph.set_entry_point("deconstruct")
    graph.add_edge("deconstruct", "dispatch")
    graph.add_edge("dispatch", "validate")
    graph.add_conditional_edges(
        "validate",
        route_after_validate,
        {"dispatch": "dispatch", "synthesize": "synthesize"},
    )
    graph.add_edge("synthesize", END)

    return graph.compile(checkpointer=MemorySaver())


def _get_user_role(user_id: str) -> str:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT role FROM users WHERE email = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return (row["role"] if row and row["role"] else "user").lower()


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
        "sub_tasks": [],
        "results": [],
        "errors": [],
        "citations": [],
        "dispatch_attempts": 0,
    }
    result = await compiled_graph.ainvoke(initial_state, config=config)
    return result
