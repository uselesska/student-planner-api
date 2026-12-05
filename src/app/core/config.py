from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    MONGO_DSN: str = os.getenv("MONGO_DSN", "mongodb://localhost:27017")
    MONGO_DB: str = os.getenv("MONGO_DB", "planner")
    JWT_SECRET: str = os.getenv("JWT_SECRET", "")
    JWT_ALG: str = os.getenv("JWT_ALG", "HS256")
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
    HTTP_TIMEOUT: int = int(os.getenv("HTTP_TIMEOUT", "10"))
    HTTP_MAX_CONNECTIONS: int = int(os.getenv("HTTP_MAX_CONNECTIONS", "10"))
    CORS_ALLOW_ORIGINS: tuple[str, ...] = tuple(
        origin.strip() for origin in os.getenv("CORS_ALLOW_ORIGINS", "").split(",")
        if origin.strip()
    )

    @property
    def access_token_timedelta(self) -> timedelta:
        return timedelta(minutes=self.JWT_EXPIRE_MINUTES)

    def validate(self) -> None:
        key_sizes = {"HS256": 32, "HS384": 48, "HS512": 64}
        minimum_key_size = key_sizes.get(self.JWT_ALG)
        if minimum_key_size is None:
            raise RuntimeError("JWT_ALG must be HS256, HS384 or HS512")
        if len(self.JWT_SECRET.encode("utf-8")) < minimum_key_size:
            raise RuntimeError(f"JWT_SECRET must be at least {minimum_key_size} bytes")
        if self.JWT_EXPIRE_MINUTES <= 0:
            raise RuntimeError("JWT_EXPIRE_MINUTES must be positive")
        if self.HTTP_TIMEOUT <= 0 or self.HTTP_MAX_CONNECTIONS <= 0:
            raise RuntimeError("HTTP_TIMEOUT and HTTP_MAX_CONNECTIONS must be positive")


settings = Settings()
