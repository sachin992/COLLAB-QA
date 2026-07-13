from fastapi import APIRouter, File, UploadFile
from fastapi import HTTPException
from sqlalchemy import select

from ..db.models import User
from ..db.session import get_session
from ..models import AdminUserResponse, BulkDeleteRequest, DocumentResponse
from ..services import kb_local


router = APIRouter(prefix="/documents", tags=["documents"])


def _to_document_response(row: dict) -> DocumentResponse:
    return DocumentResponse(
        doc_id=str(row.get("doc_id") or row.get("id") or ""),
        filename=str(row.get("filename") or ""),
        path=str(row.get("path") or ""),
        version=row.get("version"),
        source_type=row.get("source_type"),
        content_hash=row.get("content_hash"),
        visibility_scope=row.get("visibility_scope"),
        owner_role=row.get("owner_role"),
        deduplicated=row.get("deduplicated"),
    )


def _require_admin(user_id: str) -> None:
    session = get_session()
    user = session.execute(select(User).where(User.email == user_id)).scalar_one_or_none()
    session.close()
    role = (user.role if user and user.role else "user").lower()
    if role != "admin":
        raise HTTPException(status_code=403, detail="Only admin can upload documents")


@router.post("/upload", response_model=DocumentResponse)
async def upload_document(user_id: str, file: UploadFile = File(...), target_scope: str = "kb_global") -> DocumentResponse:
    _require_admin(user_id)
    if target_scope != "kb_global":
        raise HTTPException(status_code=400, detail="Only kb_global target_scope is allowed")
    try:
        payload = await kb_local.ingest_upload(user_id=user_id, file=file)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return DocumentResponse(**payload)


@router.post("/upload-bulk")
async def upload_datasource_bulk(
    user_id: str,
    files: list[UploadFile] = File(...),
    target_scope: str = "kb_global",
) -> dict:
    _require_admin(user_id)
    if target_scope != "kb_global":
        raise HTTPException(status_code=400, detail="Only kb_global target_scope is allowed")
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    result = await kb_local.ingest_upload_bulk(user_id=user_id, files=files)
    if not result.get("queued"):
        raise HTTPException(status_code=400, detail="No files were queued for ingestion")
    return result


@router.get("", response_model=list[DocumentResponse])
async def list_documents(user_id: str) -> list[DocumentResponse]:
    rows = kb_local.list_documents_for_user(user_id=user_id)
    return [_to_document_response(row) for row in rows]


@router.get("/kb", response_model=list[DocumentResponse])
async def list_kb_documents(user_id: str) -> list[DocumentResponse]:
    _require_admin(user_id)
    rows = kb_local.list_kb_documents()
    return [_to_document_response(row) for row in rows]


@router.get("/users", response_model=list[AdminUserResponse])
async def list_users(acting_user_id: str) -> list[AdminUserResponse]:
    _require_admin(acting_user_id)
    session = get_session()
    try:
        rows = session.execute(select(User).order_by(User.created_at.desc())).scalars().all()
        return [
            AdminUserResponse(
                email=row.email,
                role=(row.role or "user"),
                created_at=(row.created_at.isoformat() if row.created_at else None),
            )
            for row in rows
        ]
    finally:
        session.close()


@router.delete("/users/{user_id}")
async def offboard_user(user_id: str, acting_user_id: str) -> dict:
    _require_admin(acting_user_id)
    session = get_session()
    try:
        target = session.execute(select(User).where(User.email == user_id)).scalar_one_or_none()
    finally:
        session.close()

    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    kb_local.offboard_user(user_id)
    return {"offboarded": True}


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, user_id: str) -> dict:
    deleted = kb_local.delete_document(user_id=user_id, doc_id=doc_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Document not found or you do not have delete permission",
        )
    return {"deleted": True, "doc_id": doc_id}


@router.post("/bulk-delete")
async def delete_documents_bulk(payload: BulkDeleteRequest) -> dict:
    deleted: list[str] = []
    denied: list[str] = []
    for doc_id in payload.doc_ids:
        if kb_local.delete_document(user_id=payload.user_id, doc_id=doc_id):
            deleted.append(doc_id)
        else:
            denied.append(doc_id)
    return {"deleted_count": len(deleted), "deleted_doc_ids": deleted, "denied_doc_ids": denied}
