from fastapi import APIRouter

from ..models import QueryRequest, QueryResponse
from ...supervisor.graph import run_query


router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/query", response_model=QueryResponse)
async def query(payload: QueryRequest) -> QueryResponse:
    result = await run_query(
        session_id=payload.session_id,
        user_id=payload.user_id,
        query=payload.query,
    )
    return QueryResponse(
        session_id=payload.session_id,
        answer=result.get("final_answer", ""),
        citations=result.get("citations", []),
    )
