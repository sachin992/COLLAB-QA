import hashlib
import json
import re
import csv
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree as ET

from fastapi import UploadFile
from docx import Document as DocxDocument
from openpyxl import load_workbook
from bs4 import BeautifulSoup
import olefile
from pypdf import PdfReader

from .config import settings
from .db import get_conn
from .vector_store import vector_service


class IngestionService:
    def __init__(self) -> None:
        settings.docs_raw_dir.mkdir(parents=True, exist_ok=True)
        settings.uploads_root_dir.mkdir(parents=True, exist_ok=True)

    async def save_upload(self, user_id: str, file: UploadFile, target_scope: str = "private") -> dict:
        return await self._save_upload_internal(user_id=user_id, file=file, target_scope=target_scope)

    async def save_bulk_upload(self, user_id: str, files: list[UploadFile], target_scope: str = "kb_global") -> list[dict]:
        if not files:
            return []

        role = self._get_user_role(user_id)
        if target_scope == "kb_global" and role != "admin":
            raise PermissionError("Only admin can upload to KB")

        normalized_names = [f.filename.strip().lower() for f in files if f.filename]
        if len(normalized_names) != len(set(normalized_names)):
            raise ValueError("Bulk upload contains duplicate file names")

        if target_scope == "kb_global":
            conn = get_conn()
            cur = conn.cursor()
            placeholders = ",".join("?" for _ in normalized_names)
            cur.execute(
                f"""
                SELECT lower(original_filename) AS original_filename
                FROM documents
                WHERE visibility_scope = 'kb_global' AND is_deleted = 0 AND lower(original_filename) IN ({placeholders})
                """,
                tuple(normalized_names),
            )
            existing_names = {row["original_filename"] for row in cur.fetchall()}
            conn.close()
            if existing_names:
                raise ValueError(
                    "Duplicate file names already exist in KB: " + ", ".join(sorted(existing_names))
                )

        out: list[dict] = []
        for file in files:
            out.append(await self._save_upload_internal(user_id=user_id, file=file, target_scope=target_scope))
        return out

    async def _save_upload_internal(self, user_id: str, file: UploadFile, target_scope: str) -> dict:
        role = self._get_user_role(user_id)
        if target_scope not in {"private", "kb_global"}:
            raise ValueError("target_scope must be either private or kb_global")
        if target_scope == "kb_global" and role != "admin":
            raise PermissionError("Only admin can upload to KB")

        source_type = "admin_kb_upload" if target_scope == "kb_global" else "frontend_upload"
        content = await file.read()
        content_hash = hashlib.sha256(content).hexdigest()
        original_filename = file.filename or "unnamed_file"
        sanitized_name = self._sanitize_filename(original_filename)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, filename, path, version, source_type, content_hash, visibility_scope, owner_role
            FROM documents
            WHERE user_id = ? AND content_hash = ? AND visibility_scope = ? AND is_deleted = 0
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (user_id, content_hash, target_scope),
        )
        existing = cur.fetchone()
        if existing:
            conn.close()
            return {
                "doc_id": existing["id"],
                "filename": existing["filename"],
                "path": existing["path"],
                "version": existing["version"],
                "source_type": existing["source_type"],
                "content_hash": existing["content_hash"],
                "visibility_scope": existing["visibility_scope"],
                "owner_role": existing["owner_role"],
                "deduplicated": True,
            }

        if target_scope == "kb_global":
            cur.execute(
                """
                SELECT id
                FROM documents
                WHERE visibility_scope = 'kb_global' AND lower(original_filename) = lower(?) AND is_deleted = 0
                LIMIT 1
                """,
                (original_filename,),
            )
            if cur.fetchone():
                conn.close()
                raise ValueError(f"File name already exists in KB: {original_filename}")

        cur.execute(
            """
            SELECT COALESCE(MAX(version), 0) AS max_version
            FROM documents
            WHERE user_id = ? AND visibility_scope = ? AND lower(original_filename) = lower(?)
            """,
            (user_id, target_scope, original_filename),
        )
        row = cur.fetchone()
        next_version = int(row["max_version"] or 0) + 1

        doc_id = str(uuid4())
        target = self._build_storage_path(
            user_id=user_id,
            target_scope=target_scope,
            sanitized_name=sanitized_name,
            version=next_version,
            doc_id=doc_id,
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

        metadata = {
            "user_id": user_id,
            "owner_role": role,
            "visibility_scope": target_scope,
            "source_type": source_type,
            "filename": original_filename,
            "content_hash": content_hash,
            "version": next_version,
            "storage_path": str(target),
        }

        already_indexed = vector_service.has_embedding_for_hash(
            content_hash=content_hash,
            visibility_scope=target_scope,
            user_id=user_id if target_scope == "private" else None,
        )
        chunk_count = 0
        deduplicated = False
        if not already_indexed:
            text = self._extract_text(target)
            chunk_count = vector_service.ingest_text(doc_id=doc_id, source_path=target, text=text, metadata=metadata)
        else:
            deduplicated = True

        cur.execute(
            """
            INSERT INTO documents (
                id, user_id, filename, path, version, content_hash, source_type, owner_role,
                visibility_scope, original_filename, chunk_count, metadata_json, is_deleted
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                doc_id,
                user_id,
                original_filename,
                str(target),
                next_version,
                content_hash,
                source_type,
                role,
                target_scope,
                original_filename,
                chunk_count,
                json.dumps(metadata),
            ),
        )
        conn.commit()
        conn.close()

        return {
            "doc_id": doc_id,
            "filename": original_filename,
            "path": str(target),
            "version": next_version,
            "source_type": source_type,
            "content_hash": content_hash,
            "visibility_scope": target_scope,
            "owner_role": role,
            "deduplicated": deduplicated,
        }

    def ingest_folder(self, user_id: str) -> list[dict]:
        source_type = "folder_ingest"
        ingested: list[dict] = []
        for path in settings.docs_raw_dir.glob("*"):
            if path.is_dir():
                continue
            content_hash = hashlib.sha256(path.read_bytes()).hexdigest()

            conn = get_conn()
            cur = conn.cursor()
            cur.execute(
                """
                SELECT id, filename, path, version, source_type, content_hash
                FROM documents
                WHERE user_id = ? AND content_hash = ? AND is_deleted = 0
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (user_id, content_hash),
            )
            existing = cur.fetchone()
            if existing:
                conn.close()
                ingested.append(
                    {
                        "doc_id": existing["id"],
                        "filename": existing["filename"],
                        "path": existing["path"],
                        "version": existing["version"],
                        "source_type": existing["source_type"],
                        "content_hash": existing["content_hash"],
                        "deduplicated": True,
                    }
                )
                continue

            doc_id = str(uuid4())
            text = self._extract_text(path)
            metadata = {
                "user_id": user_id,
                "source_type": source_type,
                "filename": path.name,
                "content_hash": content_hash,
                "version": 1,
                "storage_path": str(path),
            }
            chunk_count = vector_service.ingest_text(doc_id=doc_id, source_path=path, text=text, metadata=metadata)

            cur.execute(
                """
                INSERT OR REPLACE INTO documents (id, user_id, filename, path, version, content_hash, source_type, chunk_count, metadata_json, is_deleted)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    doc_id,
                    user_id,
                    path.name,
                    str(path),
                    1,
                    content_hash,
                    source_type,
                    chunk_count,
                    json.dumps(metadata),
                ),
            )
            conn.commit()
            conn.close()

            ingested.append(
                {
                    "doc_id": doc_id,
                    "filename": path.name,
                    "path": str(path),
                    "version": 1,
                    "source_type": source_type,
                    "content_hash": content_hash,
                    "deduplicated": False,
                }
            )
        return ingested

    def delete_document(self, user_id: str, doc_id: str) -> bool:
        conn = get_conn()
        cur = conn.cursor()
        role = self._get_user_role(user_id)
        cur.execute(
            """
            SELECT id, user_id, path, source_type, visibility_scope
            FROM documents
            WHERE id = ? AND is_deleted = 0
            """,
            (doc_id,),
        )
        row = cur.fetchone()
        if not row:
            conn.close()
            return False

        is_owner = row["user_id"] == user_id
        is_admin_kb = role == "admin" and row["visibility_scope"] == "kb_global"
        if not is_owner and not is_admin_kb:
            conn.close()
            return False

        if row["visibility_scope"] == "kb_global" and role != "admin":
            conn.close()
            return False

        vector_service.delete_document_chunks(doc_id=doc_id)
        cur.execute("UPDATE documents SET is_deleted = 1 WHERE id = ?", (doc_id,))
        conn.commit()
        conn.close()

        path = Path(row["path"])
        if path.exists():
            path.unlink(missing_ok=True)
        return True

    def list_documents_for_user(self, user_id: str) -> list[dict]:
        role = self._get_user_role(user_id)
        conn = get_conn()
        cur = conn.cursor()
        if role == "admin":
            cur.execute(
                """
                SELECT id, filename, path, version, source_type, content_hash, visibility_scope, owner_role
                FROM documents
                WHERE is_deleted = 0 AND (visibility_scope = 'kb_global' OR user_id = ?)
                ORDER BY created_at DESC
                """,
                (user_id,),
            )
        else:
            cur.execute(
                """
                SELECT id, filename, path, version, source_type, content_hash, visibility_scope, owner_role
                FROM documents
                WHERE is_deleted = 0 AND (
                    (user_id = ? AND visibility_scope = 'private')
                    OR visibility_scope = 'kb_global'
                )
                ORDER BY created_at DESC
                """,
                (user_id,),
            )
        rows = cur.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def list_kb_documents(self) -> list[dict]:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, filename, path, version, source_type, content_hash, visibility_scope, owner_role
            FROM documents
            WHERE visibility_scope = 'kb_global' AND is_deleted = 0
            ORDER BY created_at DESC
            """
        )
        rows = cur.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def offboard_user(self, user_id: str) -> int:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, path
            FROM documents
            WHERE user_id = ? AND visibility_scope = 'private' AND is_deleted = 0
            """,
            (user_id,),
        )
        rows = cur.fetchall()

        deleted_count = 0
        for row in rows:
            doc_id = row["id"]
            path = Path(row["path"])
            vector_service.delete_document_chunks(doc_id=doc_id)
            cur.execute("UPDATE documents SET is_deleted = 1 WHERE id = ?", (doc_id,))
            if path.exists():
                path.unlink(missing_ok=True)
            deleted_count += 1

        cur.execute("DELETE FROM users WHERE email = ?", (user_id,))
        conn.commit()
        conn.close()
        return deleted_count

    def _get_user_role(self, user_id: str) -> str:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT role FROM users WHERE email = ?", (user_id,))
        row = cur.fetchone()
        conn.close()
        return (row["role"] if row and row["role"] else "user").lower()

    def _extract_text(self, path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            reader = PdfReader(str(path))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        if suffix == ".docx":
            doc = DocxDocument(str(path))
            return "\n".join(paragraph.text.strip() for paragraph in doc.paragraphs if paragraph.text.strip())
        if suffix == ".doc":
            extracted = self._extract_doc_text(path)
            if extracted.strip():
                return extracted
        if suffix in {".txt", ".md", ".rst", ".log", ".py", ".js", ".ts", ".java", ".go", ".sql", ".yaml", ".yml", ".toml"}:
            return path.read_text(encoding="utf-8", errors="ignore")
        if suffix in {".csv", ".tsv"}:
            delimiter = "\t" if suffix == ".tsv" else ","
            return self._extract_delimited_text(path, delimiter=delimiter)
        if suffix in {".json", ".jsonl"}:
            return self._extract_json_text(path)
        if suffix in {".xml"}:
            return self._extract_xml_text(path)
        if suffix in {".html", ".htm"}:
            return self._extract_html_text(path)
        if suffix in {".xlsx", ".xlsm"}:
            return self._extract_xlsx_text(path)

        # Fallback for unknown extensions: try utf-8 text, then latin-1 text.
        raw = path.read_bytes()
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("latin-1", errors="ignore")

    def _extract_doc_text(self, path: Path) -> str:
        if not olefile.isOleFile(str(path)):
            return ""
        chunks: list[str] = []
        with olefile.OleFileIO(str(path)) as ole:
            for stream_name in ole.listdir():
                try:
                    data = ole.openstream(stream_name).read()
                except Exception:
                    continue
                text = data.decode("latin-1", errors="ignore")
                normalized = re.sub(r"[^\x20-\x7E\n\r\t]", " ", text)
                normalized = re.sub(r"\s+", " ", normalized).strip()
                if len(normalized) > 50:
                    chunks.append(normalized)
        return "\n".join(chunks)

    def _extract_delimited_text(self, path: Path, delimiter: str) -> str:
        rows: list[str] = []
        with path.open("r", encoding="utf-8", errors="ignore", newline="") as handle:
            reader = csv.reader(handle, delimiter=delimiter)
            for row in reader:
                cleaned = [cell.strip() for cell in row if cell and cell.strip()]
                if cleaned:
                    rows.append(" | ".join(cleaned))
        return "\n".join(rows)

    def _extract_json_text(self, path: Path) -> str:
        content = path.read_text(encoding="utf-8", errors="ignore")
        try:
            obj = json.loads(content)
            return json.dumps(obj, indent=2)
        except json.JSONDecodeError:
            return content

    def _extract_xml_text(self, path: Path) -> str:
        content = path.read_text(encoding="utf-8", errors="ignore")
        try:
            root = ET.fromstring(content)
            return " ".join(text.strip() for text in root.itertext() if text and text.strip())
        except ET.ParseError:
            return content

    def _extract_html_text(self, path: Path) -> str:
        content = path.read_text(encoding="utf-8", errors="ignore")
        soup = BeautifulSoup(content, "html.parser")
        return soup.get_text(" ", strip=True)

    def _extract_xlsx_text(self, path: Path) -> str:
        wb = load_workbook(filename=str(path), read_only=True, data_only=True)
        lines: list[str] = []
        for sheet in wb.worksheets:
            lines.append(f"[Sheet: {sheet.title}]")
            for row in sheet.iter_rows(values_only=True):
                values = [str(value).strip() for value in row if value is not None and str(value).strip()]
                if values:
                    lines.append(" | ".join(values))
        wb.close()
        return "\n".join(lines)

    def _sanitize_filename(self, name: str) -> str:
        cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", name.strip())
        return cleaned or "unnamed_file"

    def _sanitize_user_id(self, user_id: str) -> str:
        cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", user_id.strip())
        return cleaned or "unknown_user"

    def _build_storage_path(self, user_id: str, target_scope: str, sanitized_name: str, version: int, doc_id: str) -> Path:
        if target_scope == "kb_global":
            return settings.uploads_root_dir / "admin" / sanitized_name / f"v{version}" / f"{doc_id}_{sanitized_name}"
        safe_user = self._sanitize_user_id(user_id)
        return settings.uploads_root_dir / "user" / safe_user / sanitized_name / f"v{version}" / f"{doc_id}_{sanitized_name}"


ingestion_service = IngestionService()
