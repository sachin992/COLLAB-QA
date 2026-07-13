from pydantic import BaseModel, EmailStr, Field


class SignUpRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    role: str = Field(default="user")


class SignUpResponse(BaseModel):
    message: str
    user_id: str
    role: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str


class UserProfileResponse(BaseModel):
    user_id: str
    role: str


class DocumentResponse(BaseModel):
    doc_id: str
    filename: str
    path: str
    version: int | None = None
    source_type: str | None = None
    content_hash: str | None = None
    visibility_scope: str | None = None
    owner_role: str | None = None
    deduplicated: bool | None = None


class BulkDeleteRequest(BaseModel):
    user_id: str
    doc_ids: list[str]


class QueryRequest(BaseModel):
    session_id: str
    user_id: str
    query: str


class QueryResponse(BaseModel):
    session_id: str
    answer: str
    citations: list[dict]


class MCPToolsResponse(BaseModel):
    servers: dict[str, list[str]]


class GithubProfileSummaryRequest(BaseModel):
    session_id: str
    user_id: str
    github_url: str


class GithubProfileSummaryResponse(BaseModel):
    session_id: str
    github_url: str
    summary: str
    profile_data: dict


class AdminUserResponse(BaseModel):
    email: str
    role: str
    created_at: str | None = None
