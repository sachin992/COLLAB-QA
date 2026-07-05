import sqlite3
from pathlib import Path

from .config import settings


def get_conn() -> sqlite3.Connection:
    settings.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.sqlite_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'user',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cur.execute("PRAGMA table_info(users)")
    user_columns = {row[1] for row in cur.fetchall()}
    if "role" not in user_columns:
        cur.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'")
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            path TEXT NOT NULL,
            version INTEGER DEFAULT 1,
            content_hash TEXT,
            source_type TEXT DEFAULT 'frontend_upload',
            owner_role TEXT DEFAULT 'user',
            visibility_scope TEXT DEFAULT 'private',
            original_filename TEXT,
            chunk_count INTEGER DEFAULT 0,
            metadata_json TEXT,
            is_deleted INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute("PRAGMA table_info(documents)")
    existing_columns = {row[1] for row in cur.fetchall()}

    if "content_hash" not in existing_columns:
        cur.execute("ALTER TABLE documents ADD COLUMN content_hash TEXT")
    if "version" not in existing_columns:
        cur.execute("ALTER TABLE documents ADD COLUMN version INTEGER DEFAULT 1")
    if "source_type" not in existing_columns:
        cur.execute("ALTER TABLE documents ADD COLUMN source_type TEXT DEFAULT 'frontend_upload'")
    if "owner_role" not in existing_columns:
        cur.execute("ALTER TABLE documents ADD COLUMN owner_role TEXT DEFAULT 'user'")
    if "visibility_scope" not in existing_columns:
        cur.execute("ALTER TABLE documents ADD COLUMN visibility_scope TEXT DEFAULT 'private'")
    if "original_filename" not in existing_columns:
        cur.execute("ALTER TABLE documents ADD COLUMN original_filename TEXT")
    if "chunk_count" not in existing_columns:
        cur.execute("ALTER TABLE documents ADD COLUMN chunk_count INTEGER DEFAULT 0")
    if "metadata_json" not in existing_columns:
        cur.execute("ALTER TABLE documents ADD COLUMN metadata_json TEXT")
    if "is_deleted" not in existing_columns:
        cur.execute("ALTER TABLE documents ADD COLUMN is_deleted INTEGER DEFAULT 0")

    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_documents_user_hash_active ON documents (user_id, content_hash, is_deleted)"
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_documents_scope_name_active ON documents (visibility_scope, original_filename, is_deleted)"
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_documents_user_scope_file_ver ON documents (user_id, visibility_scope, original_filename, version)"
    )

    conn.commit()
    conn.close()
