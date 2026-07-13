from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Collab-QA"
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    retrieval_top_k: int = 6
    github_token: str = ""

    document_mcp_url: str = "http://document-mcp:9001/mcp"
    github_mcp_url: str = "http://github-mcp:9004/mcp"
    database_url: str = "postgresql://postgres:postgres@postgres:5432/collabqa"

    uploads_root_dir: Path = ROOT_DIR / "data" / "upload"
    docs_raw_dir: Path = ROOT_DIR / "data" / "raw"
    vectorstore_dir: Path = ROOT_DIR / "data" / "vectorstore"
    uploads_dir: Path = ROOT_DIR / "data" / "upload"
    faiss_dir: Path = ROOT_DIR / "data" / "vectorstore"
    metadata_store_path: Path = ROOT_DIR / "data" / "vectorstore" / "manifest.json"
    dlq_path: Path = ROOT_DIR / "data" / "dlq" / "failed_calls.jsonl"

    max_tool_result_chars: int = 16000


settings = Settings()
