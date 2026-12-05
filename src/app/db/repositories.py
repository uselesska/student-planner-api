from __future__ import annotations

import re
import uuid
from datetime import date
from typing import Any, Optional, Protocol

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from motor.motor_asyncio import AsyncIOMotorCollection

# ===== Pydantic-like plain dicts for repositories =====
UserDict = dict[str, Any]
TaskDict = dict[str, Any]

class EmailAlreadyRegistered(ValueError):
    pass


# ===== Protocols (интерфейсы), чтобы удобно мокировать в тестах =====
class UsersRepository(Protocol):
    async def create(self, email: str, password_hash: str) -> UserDict: ...
    async def get_by_email(self, email: str) -> Optional[UserDict]: ...
    async def get_by_id(self, user_id: str) -> Optional[UserDict]: ...


class TasksRepository(Protocol):
    async def create(self, user_id: str, data: TaskDict) -> TaskDict: ...
    async def get(self, user_id: str, task_id: str) -> Optional[TaskDict]: ...
    async def list(
        self, user_id: str, *, date_eq: Optional[date] = None, type_eq: Optional[str] = None, q: Optional[str] = None
    ) -> list[TaskDict]: ...
    async def update(self, user_id: str, task_id: str, patch: dict[str, Any]) -> Optional[TaskDict]: ...
    async def delete(self, user_id: str, task_id: str) -> bool: ...
    async def insert_many_nager(self, user_id: str, items: list[TaskDict]) -> tuple[int, list[TaskDict]]: ...
    async def insert_many_generic(self, user_id: str, items: list[TaskDict]) -> tuple[int, list[TaskDict]]: ...


# ===== Motor implementations =====
class MotorUsersRepository(UsersRepository):
    def __init__(self, coll: AsyncIOMotorCollection) -> None:
        self.coll = coll

    @staticmethod
    def _to_public(doc: dict[str, Any]) -> UserDict:
        return {
            "id": str(doc["_id"]),
            "email": doc["email"],
            "password_hash": doc["password_hash"],
            "created_at": doc.get("created_at"),
        }

    async def create(self, email: str, password_hash: str) -> UserDict:
        doc = {"email": email, "password_hash": password_hash}
        try:
            result = await self.coll.insert_one(doc)
        except DuplicateKeyError as exc:
            raise EmailAlreadyRegistered from exc
        return self._to_public({**doc, "_id": result.inserted_id})

    async def get_by_email(self, email: str) -> Optional[UserDict]:
        doc = await self.coll.find_one({"email": email})
        return self._to_public(doc) if doc else None

    async def get_by_id(self, user_id: str) -> Optional[UserDict]:
        if not ObjectId.is_valid(user_id):
            return None
        doc = await self.coll.find_one({"_id": ObjectId(user_id)})
        return self._to_public(doc) if doc else None


class MotorTasksRepository(TasksRepository):
    def __init__(self, coll: AsyncIOMotorCollection) -> None:
        self.coll = coll

    @staticmethod
    def _to_public(doc: dict[str, Any]) -> TaskDict:
        return {
            "id": str(doc["_id"]),
            "user_id": str(doc["user_id"]),
            "title": doc["title"],
            "date": doc["date"],
            "type": doc["type"],
            "status": doc["status"],
            "source": doc.get("source", "local"),
            "meta": doc.get("meta", {}),
        }

    async def create(self, user_id: str, data: TaskDict) -> TaskDict:
        doc = {
            "user_id": ObjectId(user_id),
            "title": data["title"],
            "date": data["date"],  # YYYY-MM-DD
            "type": data.get("type", "task"),
            "status": data.get("status", "todo"),
            "source": data.get("source", "local"),
            "meta": data.get("meta", {}),
        }
        result = await self.coll.insert_one(doc)
        return self._to_public({**doc, "_id": result.inserted_id})

    async def get(self, user_id: str, task_id: str) -> Optional[TaskDict]:
        doc = await self.coll.find_one({"_id": ObjectId(task_id), "user_id": ObjectId(user_id)})
        return self._to_public(doc) if doc else None

    async def list(
        self, user_id: str, *, date_eq: Optional[date] = None, type_eq: Optional[str] = None, q: Optional[str] = None
    ) -> list[TaskDict]:
        query: dict[str, Any] = {"user_id": ObjectId(user_id)}
        if date_eq:
            query["date"] = date_eq.isoformat()
        if type_eq:
            query["type"] = type_eq
        if q:
            query["title"] = {"$regex": re.escape(q), "$options": "i"}
        cursor = self.coll.find(query).sort("date", 1)
        docs = [self._to_public(d) async for d in cursor]
        return docs

    async def update(self, user_id: str, task_id: str, patch: dict[str, Any]) -> Optional[TaskDict]:
        if not patch:
            return await self.get(user_id, task_id)
        res = await self.coll.find_one_and_update(
            {"_id": ObjectId(task_id), "user_id": ObjectId(user_id)},
            {"$set": patch},
            return_document=ReturnDocument.AFTER,
        )
        return self._to_public(res) if res else None

    async def delete(self, user_id: str, task_id: str) -> bool:
        res = await self.coll.delete_one({"_id": ObjectId(task_id), "user_id": ObjectId(user_id)})
        return res.deleted_count == 1

    async def insert_many_nager(self, user_id: str, items: list[TaskDict]) -> tuple[int, list[TaskDict]]:
        return await self.insert_many_generic(user_id, items)

    async def insert_many_generic(self, user_id: str, items: list[TaskDict]) -> tuple[int, list[TaskDict]]:
        owner = ObjectId(user_id)
        inserted: list[TaskDict] = []
        for item in items:
            doc = {**item, "user_id": owner}
            source_id = item.get("meta", {}).get("source_id")
            if not source_id:
                result = await self.coll.insert_one(doc)
                inserted.append(self._to_public({**doc, "_id": result.inserted_id}))
                continue

            query = {"user_id": owner, "meta.source_id": source_id}
            try:
                result = await self.coll.update_one(query, {"$setOnInsert": doc}, upsert=True)
            except DuplicateKeyError:
                if await self.coll.find_one(query) is not None:
                    continue
                raise
            if result.upserted_id is not None:
                inserted.append(self._to_public({**doc, "_id": result.upserted_id}))
        return len(inserted), inserted


# ===== In-memory repositories для тестов =====
class InMemoryUsersRepository(UsersRepository):
    def __init__(self) -> None:
        self._by_id: dict[str, UserDict] = {}
        self._by_email: dict[str, str] = {}

    async def create(self, email: str, password_hash: str) -> UserDict:
        if email in self._by_email:
            raise EmailAlreadyRegistered
        uid = uuid.uuid4().hex
        doc: UserDict = {"id": uid, "email": email, "password_hash": password_hash}
        self._by_id[uid] = doc
        self._by_email[email] = uid
        return doc

    async def get_by_email(self, email: str) -> Optional[UserDict]:
        uid = self._by_email.get(email)
        return self._by_id.get(uid) if uid else None

    async def get_by_id(self, user_id: str) -> Optional[UserDict]:
        return self._by_id.get(user_id)


class InMemoryTasksRepository(TasksRepository):
    def __init__(self) -> None:
        self._items: dict[str, TaskDict] = {}  # id -> task

    async def create(self, user_id: str, data: TaskDict) -> TaskDict:
        tid = uuid.uuid4().hex
        doc = {
            "id": tid,
            "user_id": user_id,
            "title": data["title"],
            "date": data["date"],
            "type": data.get("type", "task"),
            "status": data.get("status", "todo"),
            "source": data.get("source", "local"),
            "meta": data.get("meta", {}),
        }
        self._items[tid] = doc
        return doc

    async def get(self, user_id: str, task_id: str) -> Optional[TaskDict]:
        doc = self._items.get(task_id)
        if not doc or doc["user_id"] != user_id:
            return None
        return doc

    async def list(
        self, user_id: str, *, date_eq: Optional[date] = None, type_eq: Optional[str] = None, q: Optional[str] = None
    ) -> list[TaskDict]:
        items = [d for d in self._items.values() if d["user_id"] == user_id]
        if date_eq:
            items = [d for d in items if d["date"] == date_eq.isoformat()]
        if type_eq:
            items = [d for d in items if d["type"] == type_eq]
        if q:
            items = [d for d in items if q.lower() in d["title"].lower()]
        return sorted(items, key=lambda x: x["date"])

    async def update(self, user_id: str, task_id: str, patch: dict[str, Any]) -> Optional[TaskDict]:
        doc = await self.get(user_id, task_id)
        if not doc:
            return None
        doc.update(patch)
        return doc

    async def delete(self, user_id: str, task_id: str) -> bool:
        doc = await self.get(user_id, task_id)
        if not doc:
            return False
        del self._items[task_id]
        return True

    async def insert_many_nager(self, user_id: str, items: list[TaskDict]) -> tuple[int, list[TaskDict]]:
        return await self.insert_many_generic(user_id, items)

    async def insert_many_generic(self, user_id: str, items: list[TaskDict]) -> tuple[int, list[TaskDict]]:
        """Универсальный метод вставки с дедупликацией по meta.source_id.

        Логика аналогична insert_many_nager, но работает для любых источников.
        """
        existing_source_ids = {
            d.get("meta", {}).get("source_id")
            for d in self._items.values()
            if d["user_id"] == user_id and d.get("meta")
        }
        inserted: list[TaskDict] = []
        for it in items:
            sid = it.get("meta", {}).get("source_id")
            if sid and sid in existing_source_ids:
                continue
            created = await self.create(user_id, it)
            inserted.append(created)
            if sid:
                existing_source_ids.add(sid)
        return len(inserted), inserted
