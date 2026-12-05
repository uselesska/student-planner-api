from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException
from pydantic import ValidationError

from src.app.db.repositories import TaskDict, TasksRepository
from src.app.external.base import ExternalImporter
from src.app.models.tasks import ImportResult, ImportTaskOut, TaskCreate


async def execute_import(
    importer: ExternalImporter,
    user_id: str,
    tasks_repo: TasksRepository,
    fetch_kwargs: dict[str, Any],
    normalize_kwargs: dict[str, Any] | None = None,
) -> ImportResult:
    try:
        raw = await importer.fetch_raw(**fetch_kwargs)
        normalized = importer.normalize(raw, **(normalize_kwargs or {}))
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="External service timed out") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="External service request failed") from exc

    valid: list[TaskDict] = []
    invalid = 0
    for task in normalized:
        try:
            data = TaskCreate.model_validate(task).model_dump(mode="json")
        except ValidationError:
            invalid += 1
            continue
        valid.append({**task, **data})

    inserted_count, inserted = await tasks_repo.insert_many_generic(user_id, valid)
    return ImportResult(
        imported=inserted_count,
        skipped=len(normalized) - inserted_count,
        details=[ImportTaskOut.model_validate(task) for task in inserted],
        errors=[f"Skipped malformed tasks: {invalid}"] if invalid else [],
    )
