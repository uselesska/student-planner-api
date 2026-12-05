from __future__ import annotations

import logging
from datetime import date as Date

from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import ValidationError

from src.app.core.deps import get_current_user
from src.app.db.mongo import get_tasks_repo
from src.app.db.repositories import TaskDict, TasksRepository
from src.app.models.tasks import AllowedType, TaskCreate, TaskOut, TaskUpdate

router = APIRouter()
logger = logging.getLogger(__name__)


def task_response(task: TaskDict | None) -> TaskOut:
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    try:
        return TaskOut.model_validate(task)
    except ValidationError as exc:
        raise HTTPException(status_code=409, detail="Stored task has invalid fields") from exc


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreate,
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
):
    return await tasks.create(user["id"], payload.model_dump(mode="json"))


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
    date: Date | None = None,
    type: AllowedType | None = None,
    q: str | None = Query(default=None, max_length=200),
):
    result = await tasks.list(user["id"], date_eq=date, type_eq=type, q=q)
    valid = []
    for task in result:
        try:
            valid.append(TaskOut.model_validate(task))
        except ValidationError:
            logger.warning("Skipped invalid stored task %s", task.get("id"))
    return valid


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: str,
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
):
    try:
        return task_response(await tasks.get(user["id"], task_id))
    except InvalidId as exc:
        raise HTTPException(status_code=404, detail="Task not found") from exc


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: str,
    patch: TaskUpdate,
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
):
    try:
        data = patch.model_dump(mode="json", exclude_unset=True)
        return task_response(await tasks.update(user["id"], task_id, data))
    except InvalidId as exc:
        raise HTTPException(status_code=404, detail="Task not found") from exc


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: str,
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
):
    try:
        deleted = await tasks.delete(user["id"], task_id)
    except InvalidId as exc:
        raise HTTPException(status_code=404, detail="Task not found") from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Task not found")
