from __future__ import annotations

import re
from typing import Any, Dict, List

from src.app.core.http import create_http_client

NAGER_BASE_URL = "https://date.nager.at/api/v3/PublicHolidays"


_slug_non_alnum = re.compile(r"[^a-z0-9]+")
_slug_multi_underscore = re.compile(r"_+")


def slugify(text: str, *, max_len: int = 40) -> str:
    t = (text or "").lower()
    t = _slug_non_alnum.sub("_", t)
    t = _slug_multi_underscore.sub("_", t).strip("_")
    if len(t) > max_len:
        t = t[:max_len].rstrip("_")
    return t or "item"


class NagerImporter:
    """Импортер праздников из Nager.Date API."""

    async def fetch_raw(self, country: str, year: int) -> List[Dict[str, Any]]:
        """Получает список праздников для страны и года."""
        url = f"{NAGER_BASE_URL}/{year}/{country.upper()}"
        async with create_http_client() as client:
            response = await client.get(url)
            response.raise_for_status()
        data = response.json()
        if not isinstance(data, list):
            raise ValueError("Invalid holiday payload")
        return data

    def normalize(self, raw: List[Dict[str, Any]], country: str, **kwargs) -> List[Dict[str, Any]]:
        """Нормализует праздники к формату TaskDict."""
        out: List[Dict[str, Any]] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            title = str(item.get("localName") or item.get("name") or "").strip() or "Holiday"
            date_iso = str(item.get("date") or "")[:10]
            slug = slugify(title)
            source_id = f"nager_{country.lower()}_{date_iso}_{slug}"
            out.append({
                "title": title,
                "date": date_iso,
                "type": "holiday",
                "status": "todo",
                "source": "nager",
                "meta": {"source_id": source_id},
            })
        return out
