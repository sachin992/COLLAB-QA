from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

import jwt
from fastapi import APIRouter, HTTPException

from .config import settings
from .db import get_conn
from .models import LoginRequest, SignUpRequest, TokenResponse, UserProfileResponse


router = APIRouter(prefix="/auth", tags=["auth"])


def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


def _create_token(email: str) -> str:
    exp = datetime.now(tz=timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    payload = {"sub": email, "exp": exp}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


@router.post("/signup", response_model=TokenResponse)
def signup(payload: SignUpRequest) -> TokenResponse:
    normalized_role = payload.role.lower()
    if normalized_role not in {"user", "admin"}:
        raise HTTPException(status_code=400, detail="role must be either 'user' or 'admin'")

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("SELECT email FROM users WHERE email = ?", (payload.email,))
    if cur.fetchone():
        conn.close()
        raise HTTPException(status_code=409, detail="User already exists")

    salt = secrets.token_hex(16)
    password_hash = f"{salt}${_hash_password(payload.password, salt)}"
    cur.execute(
        "INSERT INTO users (email, password_hash, role) VALUES (?, ?, ?)",
        (payload.email, password_hash, normalized_role),
    )
    conn.commit()
    conn.close()
    return TokenResponse(access_token=_create_token(payload.email), user_id=payload.email, role=normalized_role)


@router.post("/token", response_model=TokenResponse)
def login(payload: LoginRequest) -> TokenResponse:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT password_hash, role FROM users WHERE email = ?", (payload.email,))
    row = cur.fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    stored = row["password_hash"]
    salt, hash_val = stored.split("$", 1)
    candidate = _hash_password(payload.password, salt)
    if not hmac.compare_digest(candidate, hash_val):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    return TokenResponse(access_token=_create_token(payload.email), user_id=payload.email, role=row["role"] or "user")


@router.get("/me", response_model=UserProfileResponse)
def me(user_id: str) -> UserProfileResponse:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT role FROM users WHERE email = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    return UserProfileResponse(user_id=user_id, role=row["role"] or "user")
