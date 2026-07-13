import json
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import and_, select

from ...core.config import settings
from ...db.models import DocumentRegistry, User
from ...db.session import SessionLocal
from .ingestion import run_ingestion_pipeline


def _safe_filename(name: str) -> str:
    return Path(name).name.strip() or "unnamed_file"


def _metadata_for_row(row: DocumentRegistry) -> dict:
    try:
        return json.loads(row.metadata_json or "{}")
    except Exception:
        return {}


def _run_reindex_best_effort(affected_sources: set[str] | None = None) -> None:
    try:
        run_ingestion_pipeline(affected_sources=affected_sources)
    except Exception:
        # Keep write operations successful even if one file fails to parse during reindex.
        return


class RAGRegistryPipeline:
    def _get_user(self, user_id: str) -> User | None:
        db = SessionLocal()
        try:
            return db.execute(select(User).where(User.email == user_id)).scalar_one_or_none()
        finally:
            db.close()

    def _require_admin(self, user_id: str) -> User | None:
        user = self._get_user(user_id)
        role = (user.role if user and user.role else "user").lower()
        if role != "admin":
            raise PermissionError("Only admin can upload documents")
        return user

    def _row_to_payload(self, row: DocumentRegistry) -> dict:
        metadata = _metadata_for_row(row)
        role = str(metadata.get("owner_role") or "admin")
        visibility = (row.visibility or "private").lower()
        visibility_scope = "kb_global" if visibility == "global" else "private"
        filename = row.display_name or Path(row.file_path).name
        return {
            "doc_id": str(row.id),
            "filename": filename,
            "path": row.file_path,
            "version": row.version,
            "source_type": row.source_type,
            "content_hash": row.file_hash,
            "visibility_scope": visibility_scope,
            "owner_role": role,
            "deduplicated": False,
        }

    async def ingest_upload(self, user_id: str, file: UploadFile) -> dict:
        admin_user = self._require_admin(user_id)
        if not file.filename:
            raise ValueError("Missing file name")

        clean_name = _safe_filename(file.filename)
        uploads_dir = Path(settings.uploads_root_dir) / "admin"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        target = uploads_dir / clean_name
        file_bytes = await file.read()

        db = SessionLocal()
        try:
            existing_name = db.query(DocumentRegistry).filter(
                and_(
                    DocumentRegistry.is_deleted == False,
                    DocumentRegistry.visibility == "global",
                    DocumentRegistry.display_name == clean_name,
                )
            ).first()
            if existing_name:
                raise ValueError(f"File name already exists in KB: {file.filename}")

            target.write_bytes(file_bytes)

            row = db.query(DocumentRegistry).filter(DocumentRegistry.file_path == str(target)).first()
            if row:
                row.display_name = clean_name
                row.owner_user_id = admin_user.id if admin_user else None
                row.visibility = "global"
                row.metadata_json = json.dumps(
                    {
                        "owner_user_id": admin_user.id if admin_user else None,
                        "owner_email": user_id,
                        "owner_role": "admin",
                        "visibility": "global",
                        "display_name": clean_name,
                    }
                )
                row.file_hash = ""
                row.source_type = "admin_kb_upload"
                row.status = "Pending"
                row.progress_percent = 0
                row.stage = "pending"
                row.telemetry_json = "[]"
                row.last_error = ""
                row.task_id = ""
                row.is_deleted = False
                row.version = (row.version or 0) + 1
                db.add(row)
            else:
                row = DocumentRegistry(
                    file_path=str(target),
                    display_name=clean_name,
                    owner_user_id=(admin_user.id if admin_user else None),
                    visibility="global",
                    metadata_json=json.dumps(
                        {
                            "owner_user_id": admin_user.id if admin_user else None,
                            "owner_email": user_id,
                            "owner_role": "admin",
                            "visibility": "global",
                            "display_name": clean_name,
                        }
                    ),
                    file_hash="",
                    source_type="admin_kb_upload",
                    status="Pending",
                    progress_percent=0,
                    stage="pending",
                    telemetry_json="[]",
                    version=1,
                    is_deleted=False,
                )
                db.add(row)
            db.commit()
            db.refresh(row)
            source = row.file_path
        finally:
            db.close()

        _run_reindex_best_effort(affected_sources={source})

        db = SessionLocal()
        try:
            refreshed = db.query(DocumentRegistry).filter(DocumentRegistry.id == row.id).first()
            if not refreshed:
                raise ValueError("Failed to index uploaded document")
            return self._row_to_payload(refreshed)
        finally:
            db.close()

    def ingest_folder(self, user_id: str) -> list[dict]:
        admin_user = self._require_admin(user_id)
        docs_dir = Path(settings.docs_raw_dir)
        docs_dir.mkdir(parents=True, exist_ok=True)

        db = SessionLocal()
        created_ids: list[int] = []
        affected_sources: set[str] = set()
        try:
            for path in docs_dir.glob("*"):
                if not path.is_file():
                    continue
                display_name = path.name
                exists = db.query(DocumentRegistry).filter(
                    and_(
                        DocumentRegistry.file_path == str(path),
                        DocumentRegistry.is_deleted == False,
                    )
                ).first()
                if exists:
                    continue
                row = DocumentRegistry(
                    file_path=str(path),
                    display_name=display_name,
                    owner_user_id=(admin_user.id if admin_user else None),
                    visibility="global",
                    metadata_json=json.dumps(
                        {
                            "owner_user_id": admin_user.id if admin_user else None,
                            "owner_email": user_id,
                            "owner_role": "admin",
                            "visibility": "global",
                            "display_name": display_name,
                        }
                    ),
                    file_hash="",
                    source_type="folder_ingest",
                    status="Pending",
                    progress_percent=0,
                    stage="pending",
                    telemetry_json="[]",
                    version=1,
                    is_deleted=False,
                )
                db.add(row)
                db.flush()
                created_ids.append(row.id)
                affected_sources.add(str(path))
            db.commit()
        finally:
            db.close()

        _run_reindex_best_effort(affected_sources=affected_sources if affected_sources else None)

        if not created_ids:
            return []

        db = SessionLocal()
        try:
            rows = db.query(DocumentRegistry).filter(DocumentRegistry.id.in_(created_ids)).all()
            return [self._row_to_payload(row) for row in rows]
        finally:
            db.close()

    def list_documents_for_user(self, _user_id: str) -> list[dict]:
        db = SessionLocal()
        try:
            rows = (
                db.query(DocumentRegistry)
                .filter(
                    and_(
                        DocumentRegistry.is_deleted == False,
                        DocumentRegistry.visibility == "global",
                    )
                )
                .order_by(DocumentRegistry.updated_at.desc())
                .all()
            )
            return [self._row_to_payload(row) for row in rows]
        finally:
            db.close()

    def list_kb_documents(self) -> list[dict]:
        return self.list_documents_for_user("")

    def delete_document(self, user_id: str, doc_id: str) -> bool:
        user = self._get_user(user_id)
        role = (user.role if user and user.role else "user").lower()
        if role != "admin":
            return False

        try:
            numeric_id = int(doc_id)
        except Exception:
            return False

        db = SessionLocal()
        affected_source: str | None = None
        try:
            row = db.query(DocumentRegistry).filter(DocumentRegistry.id == numeric_id).first()
            if not row or row.is_deleted:
                return False

            row.is_deleted = True
            row.status = "Pending"
            row.progress_percent = 0
            row.stage = "delete_pending"
            db.add(row)
            db.commit()
            affected_source = row.file_path

            file_path = Path(row.file_path)
            if file_path.exists() and file_path.is_file():
                try:
                    file_path.unlink()
                except Exception:
                    pass
        finally:
            db.close()

        if affected_source:
            _run_reindex_best_effort(affected_sources={affected_source})
        return True

    def offboard_user(self, user_id: str) -> int:
        target = self._get_user(user_id)
        if not target:
            return 0

        db = SessionLocal()
        deleted_count = 0
        affected_sources: set[str] = set()
        try:
            rows = db.query(DocumentRegistry).filter(
                and_(
                    DocumentRegistry.owner_user_id == target.id,
                    DocumentRegistry.is_deleted == False,
                )
            ).all()
            for row in rows:
                row.is_deleted = True
                row.status = "Pending"
                row.progress_percent = 0
                row.stage = "delete_pending"
                db.add(row)
                deleted_count += 1
                affected_sources.add(row.file_path)
                file_path = Path(row.file_path)
                if file_path.exists() and file_path.is_file():
                    try:
                        file_path.unlink()
                    except Exception:
                        pass
            db.commit()
        finally:
            db.close()

        if deleted_count:
            _run_reindex_best_effort(affected_sources=affected_sources)
        return deleted_count


rag_ingestion_pipeline = RAGRegistryPipeline()
