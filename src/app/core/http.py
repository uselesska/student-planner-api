from __future__ import annotations

import httpx
from src.app.core.config import settings


def create_http_client() -> httpx.AsyncClient:
    """Создает настроенный HTTP-клиент с таймаутами и лимитами."""
    return httpx.AsyncClient(
        timeout=settings.HTTP_TIMEOUT,
        limits=httpx.Limits(
            max_connections=settings.HTTP_MAX_CONNECTIONS,
            max_keepalive_connections=5
        ),
        headers={"Accept": "application/json"}
    )
