from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException

from src.app.external.nager import NagerImporter, slugify as slugify


async def fetch_nager_public_holidays(year: int, country: str) -> list[dict[str, Any]]:
    try:
        return await NagerImporter().fetch_raw(country, year)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="External service request failed") from exc


def normalize_nager_item(item: dict[str, Any], country: str) -> dict[str, Any]:
    return NagerImporter().normalize([item], country)[0]
