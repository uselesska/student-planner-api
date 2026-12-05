from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext
from passlib.exc import UnknownHashError

from src.app.core.config import settings

pwd_context = CryptContext(schemes=["argon2", "bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if len(password) > 1024:
        return False
    try:
        return pwd_context.verify(password, password_hash)
    except (ValueError, UnknownHashError):
        return False


def create_access_token(sub: str) -> str:
    expires = datetime.now(tz=timezone.utc) + settings.access_token_timedelta
    payload = {"sub": sub, "exp": int(expires.timestamp())}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALG)


def decode_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALG],
            options={"require_exp": True, "require_sub": True},
        )
    except JWTError:
        return None
