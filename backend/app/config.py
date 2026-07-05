from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Collab-QA"
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    github_token: str = ""

    document_mcp_url: str = "http://document-mcp:9001/mcp"
    analysis_mcp_url: str = "http://analysis-mcp:9002/mcp"
    enrichment_mcp_url: str = "http://enrichment-mcp:9003/mcp"
    github_mcp_url: str = "http://github-mcp:9004/mcp"

    uploads_root_dir: Path = ROOT_DIR / "data" / "upload"
    docs_raw_dir: Path = ROOT_DIR / "data" / "raw"
    vectorstore_dir: Path = ROOT_DIR / "data" / "vectorstore"
    sqlite_path: Path = ROOT_DIR / "data" / "app.db"
    dlq_path: Path = ROOT_DIR / "data" / "dlq" / "failed_calls.jsonl"

    max_tool_result_chars: int = 16000


settings = Settings()
