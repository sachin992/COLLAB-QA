from fastapi import APIRouter, File, UploadFile
from fastapi import HTTPException

from .ingestion import ingestion_service
from .models import BulkDeleteRequest, DocumentResponse


router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentResponse)
async def upload_document(user_id: str, file: UploadFile = File(...), target_scope: str = "private") -> DocumentResponse:
    try:
        payload = await ingestion_service.save_upload(user_id=user_id, file=file, target_scope=target_scope)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return DocumentResponse(**payload)


@router.post("/upload-bulk")
async def upload_documents_bulk(
    user_id: str,
    files: list[UploadFile] = File(...),
    target_scope: str = "kb_global",
) -> dict:
    try:
        records = await ingestion_service.save_bulk_upload(user_id=user_id, files=files, target_scope=target_scope)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"count": len(records), "documents": records}


@router.post("/ingest-folder")
def ingest_folder(user_id: str) -> dict:
    records = ingestion_service.ingest_folder(user_id=user_id)
    return {"count": len(records), "documents": records}


@router.get("", response_model=list[DocumentResponse])
def list_documents(user_id: str) -> list[DocumentResponse]:
    rows = ingestion_service.list_documents_for_user(user_id=user_id)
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


@router.get("/kb", response_model=list[DocumentResponse])
def list_kb_documents(user_id: str) -> list[DocumentResponse]:
    role = ingestion_service._get_user_role(user_id)
    if role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")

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


@router.delete("/{doc_id}")
def delete_document(doc_id: str, user_id: str) -> dict:
    deleted = ingestion_service.delete_document(user_id=user_id, doc_id=doc_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Document not found or you do not have delete permission",
        )
    return {"deleted": True, "doc_id": doc_id}


@router.post("/bulk-delete")
def delete_documents_bulk(payload: BulkDeleteRequest) -> dict:
    deleted: list[str] = []
    denied: list[str] = []
    for doc_id in payload.doc_ids:
        if ingestion_service.delete_document(user_id=payload.user_id, doc_id=doc_id):
            deleted.append(doc_id)
        else:
            denied.append(doc_id)
    return {"deleted_count": len(deleted), "deleted_doc_ids": deleted, "denied_doc_ids": denied}
