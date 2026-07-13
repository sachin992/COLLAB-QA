from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

import jwt
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from ..config import settings
from ..db.models import User
from ..db.session import get_session
from ..models import LoginRequest, SignUpRequest, SignUpResponse, TokenResponse, UserProfileResponse


router = APIRouter(prefix="/auth", tags=["auth"])


def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


def _create_token(email: str) -> str:
    exp = datetime.now(tz=timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    payload = {"sub": email, "exp": exp}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


@router.post("/signup", response_model=SignUpResponse)
def signup(payload: SignUpRequest) -> SignUpResponse:
    normalized_role = payload.role.lower()
    if normalized_role not in {"user", "admin"}:
        raise HTTPException(status_code=400, detail="role must be either 'user' or 'admin'")

    session = get_session()
    existing_user = session.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if existing_user:
        session.close()
        raise HTTPException(status_code=409, detail="User already exists")

    salt = secrets.token_hex(16)
    password_hash = f"{salt}${_hash_password(payload.password, salt)}"
    session.add(
        User(
            email=payload.email,
            password_hash=password_hash,
            role=normalized_role,
        )
    )
    session.commit()
    session.close()
    return SignUpResponse(
        message="Signup successful. Please login to continue.",
        user_id=payload.email,
        role=normalized_role,
    )


@router.post("/token", response_model=TokenResponse)
def login(payload: LoginRequest) -> TokenResponse:
    session = get_session()
    user = session.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    session.close()

    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    stored = user.password_hash
    if "$" not in stored:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    salt, hash_val = stored.split("$", 1)
    candidate = _hash_password(payload.password, salt)
    if not hmac.compare_digest(candidate, hash_val):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    return TokenResponse(access_token=_create_token(payload.email), user_id=payload.email, role=user.role or "user")


@router.get("/me", response_model=UserProfileResponse)
def me(user_id: str) -> UserProfileResponse:
    session = get_session()
    user = session.execute(select(User).where(User.email == user_id)).scalar_one_or_none()
    session.close()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserProfileResponse(user_id=user_id, role=user.role or "user")
