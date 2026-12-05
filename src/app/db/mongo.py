from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo.errors import OperationFailure

from src.app.core.config import settings
from src.app.db.repositories import (
    MotorTasksRepository,
    MotorUsersRepository,
    TasksRepository,
    UsersRepository,
)

IMPORT_INDEX_KEYS = [("user_id", 1), ("meta.source_id", 1)]
LEGACY_IMPORT_INDEX = "user_id_1_meta.source_id_1"


async def init_mongo(app: FastAPI) -> None:
    client = AsyncIOMotorClient(settings.MONGO_DSN, serverSelectionTimeoutMS=5000)
    db = client[settings.MONGO_DB]
    try:
        await db.users.create_index("email", unique=True)
        await db.tasks.create_index([("user_id", 1), ("date", 1)])
        await db.tasks.create_index([("user_id", 1), ("type", 1)])
        await db.tasks.create_index(
            IMPORT_INDEX_KEYS,
            name="unique_import_source_per_user",
            unique=True,
            partialFilterExpression={"meta.source_id": {"$type": "string"}},
        )
        indexes = await db.tasks.index_information()
        old_index = indexes.get(LEGACY_IMPORT_INDEX)
        if old_index and old_index.get("key") == IMPORT_INDEX_KEYS and old_index.get("sparse"):
            try:
                await db.tasks.drop_index(LEGACY_IMPORT_INDEX)
            except OperationFailure as exc:
                if exc.code != 27:
                    raise
    except BaseException:
        client.close()
        raise

    app.state.mongo_client = client
    app.state.mongo_db = db


async def close_mongo(app: FastAPI) -> None:
    app.state.mongo_client.close()
    app.state.mongo_db = None


def get_database(request: Request) -> AsyncIOMotorDatabase:
    db = getattr(request.app.state, "mongo_db", None)
    if db is None:
        raise HTTPException(status_code=503, detail="Database temporarily unavailable")
    return db


async def get_users_repo(request: Request) -> UsersRepository:
    return MotorUsersRepository(get_database(request).users)


async def get_tasks_repo(request: Request) -> TasksRepository:
    return MotorTasksRepository(get_database(request).tasks)
