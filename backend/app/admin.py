from fastapi import APIRouter, HTTPException

from .db import get_conn
from .ingestion import ingestion_service
from .models import AdminUserResponse, DocumentResponse


router = APIRouter(prefix="/admin", tags=["admin"])


def _require_admin(acting_user_id: str) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT role FROM users WHERE email = ?", (acting_user_id,))
    row = cur.fetchone()
    conn.close()
    role = (row["role"] if row and row["role"] else "user").lower()
    if role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")


@router.get("/documents/kb", response_model=list[DocumentResponse])
def list_kb_documents(acting_user_id: str) -> list[DocumentResponse]:
    _require_admin(acting_user_id)
    rows = ingestion_service.list_kb_documents()
    return [
        DocumentResponse(
            doc_id=row["id"],
            filename=row["filename"],
            path=row["path"],
            version=row.get("version"),
            source_type=row["source_type"],
            content_hash=row["content_hash"],
            visibility_scope=row.get("visibility_scope"),
            owner_role=row.get("owner_role"),
        )
        for row in rows
    ]


@router.get("/users", response_model=list[AdminUserResponse])
def list_users(acting_user_id: str) -> list[AdminUserResponse]:
    _require_admin(acting_user_id)
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT email, role, created_at FROM users ORDER BY created_at DESC")
    rows = cur.fetchall()
    conn.close()
    return [AdminUserResponse(email=row["email"], role=row["role"] or "user", created_at=row["created_at"]) for row in rows]


@router.delete("/users/{user_id}")
def offboard_user(user_id: str, acting_user_id: str) -> dict:
    _require_admin(acting_user_id)
    if user_id == acting_user_id:
        raise HTTPException(status_code=400, detail="Admin cannot offboard themselves")

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT role FROM users WHERE email = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    if (row["role"] or "user").lower() == "admin":
        raise HTTPException(status_code=400, detail="Only normal users can be offboarded")

    removed_docs = ingestion_service.offboard_user(user_id)
    return {"offboarded": True, "user_id": user_id, "deleted_documents": removed_docs}
