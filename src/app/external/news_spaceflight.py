from __future__ import annotations

import hashlib
from datetime import date
from typing import Any, Optional, List

from src.app.core.http import create_http_client

SPACEFLIGHT_URL = "https://api.spaceflightnewsapi.net/v4/articles/"


class NewsImporter:
    """Импортер новостей из Spaceflight News API."""

    async def fetch_raw(self, q: str, from_date: Optional[date] = None, limit: int = 20) -> dict:
        params = {"search": q, "limit": limit}
        if from_date:
            params["published_at_gte"] = f"{from_date.isoformat()}T00:00:00Z"

        async with create_http_client() as client:
            resp = await client.get(SPACEFLIGHT_URL, params=params)
            resp.raise_for_status()
            return resp.json()

    def normalize(self, raw: dict, **kwargs) -> List[dict[str, Any]]:
        results = raw.get("results") if isinstance(raw, dict) else None
        if not isinstance(results, list):
            raise ValueError("Invalid news payload")

        tasks: List[dict] = []
        for article in results:
            if not isinstance(article, dict):
                continue
            article_id = article.get("id")
            url = article.get("url")
            url = url if isinstance(url, str) else ""
            if isinstance(article_id, (int, str)) and article_id:
                source_id = f"spaceflight_{article_id}"
            elif url:
                # The existing URL-based IDs must remain stable across imports.
                url_hash = hashlib.md5(url.encode("utf-8"), usedforsecurity=False).hexdigest()[:8]
                source_id = f"spaceflight_{url_hash}"
            else:
                continue
            published_at = article.get("published_at")
            published_at = published_at[:10] if isinstance(published_at, str) else ""

            tasks.append({
                "title": article.get("title", "Untitled"),
                "date": published_at,
                "type": "news",
                "status": "todo",
                "source": "spaceflight",
                "meta": {
                    "source_id": source_id,
                    "source_url": url
                }
            })
        return tasks
