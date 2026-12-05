from __future__ import annotations

import os
import secrets
import unittest
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))

from src.app.db.mongo import LEGACY_IMPORT_INDEX, IMPORT_INDEX_KEYS, get_tasks_repo, get_users_repo, init_mongo
from src.app.db.repositories import InMemoryTasksRepository, InMemoryUsersRepository, MotorTasksRepository
from src.app.external.nager import NagerImporter
from src.app.external.news_spaceflight import NewsImporter
from src.app.external.weather_open_meteo import WeatherImporter
from src.app.main import app


class PlannerApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.users = InMemoryUsersRepository()
        self.tasks = InMemoryTasksRepository()

        async def users_repo():
            return self.users

        async def tasks_repo():
            return self.tasks

        app.dependency_overrides.update({get_users_repo: users_repo, get_tasks_repo: tasks_repo})
        self.addCleanup(app.dependency_overrides.clear)
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )
        self.addAsyncCleanup(self.client.aclose)

    async def sign_in(self, email="student@example.com"):
        password = "test passphrase"
        response = await self.client.post("/auth/register", json={"email": email, "password": password})
        self.assertEqual(response.status_code, 201)
        login = await self.client.post("/auth/jwt/login", data={"username": email, "password": password})
        self.assertEqual(login.status_code, 200)
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    async def test_duplicate_email_and_wrong_credentials(self):
        await self.sign_in()
        duplicate = await self.client.post(
            "/auth/register", json={"email": "student@EXAMPLE.COM", "password": "test passphrase"}
        )
        self.assertEqual(duplicate.status_code, 409)
        denied = await self.client.post(
            "/auth/jwt/login", data={"username": "student@example.com", "password": "wrong passphrase"}
        )
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(denied.headers["WWW-Authenticate"], "Bearer")
        unauthorized = await self.client.get("/tasks", headers={"Authorization": "Bearer invalid"})
        self.assertEqual(unauthorized.status_code, 401)

    async def test_crud_filters_and_owner_isolation(self):
        auth = await self.sign_in()
        other = await self.sign_in("other@example.com")
        first = await self.client.post(
            "/tasks", headers=auth, json={"title": "  Read  ", "date": "2026-12-05", "type": "deadline"},
        )
        self.assertEqual(first.status_code, 201)
        task = first.json()
        self.assertEqual(task["title"], "Read")
        second = await self.client.post(
            "/tasks", headers=auth, json={"title": "Review", "date": "2026-12-06"},
        )
        self.assertEqual(second.status_code, 201)
        filtered = await self.client.get("/tasks?date=2026-12-05&type=deadline&q=REA", headers=auth)
        self.assertEqual([row["id"] for row in filtered.json()], [task["id"]])
        url = f"/tasks/{task['id']}"
        self.assertEqual((await self.client.get(url, headers=other)).status_code, 404)
        self.assertEqual((await self.client.patch(url, headers=other, json={"status": "done"})).status_code, 404)
        self.assertEqual((await self.client.delete(url, headers=other)).status_code, 404)
        updated = await self.client.patch(url, headers=auth, json={"status": "done", "date": "2026-12-07"})
        self.assertEqual((updated.json()["status"], updated.json()["date"]), ("done", "2026-12-07"))
        self.assertEqual((await self.client.delete(url, headers=auth)).status_code, 204)
        self.assertEqual((await self.client.get(url, headers=auth)).status_code, 404)

    async def test_invalid_task_payload_leaves_existing_task_alone(self):
        auth = await self.sign_in()
        rejected = await self.client.post("/tasks", headers=auth, json={"title": "   ", "date": "2026-12-05"})
        self.assertEqual(rejected.status_code, 422)
        created = await self.client.post("/tasks", headers=auth, json={"title": "Read", "date": "2026-12-05"})
        url = f"/tasks/{created.json()['id']}"
        rejected = await self.client.patch(url, headers=auth, json={"date": None})
        self.assertEqual(rejected.status_code, 422)
        self.assertEqual((await self.client.get(url, headers=auth)).json()["date"], "2026-12-05")

    async def test_invalid_import_inputs_return_400(self):
        auth = await self.sign_in()
        for url, payload in (
            ("/import/nager?country=11&year=2026", None),
            ("/import/news", {"q": " "}),
            ("/import/weather", {"lat": 0, "lon": 0, "hot_from": 5, "cold_to": 10}),
        ):
            with self.subTest(url=url):
                response = await self.client.post(url, headers=auth, json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json()["errors"])

    async def test_repeat_import_and_skip_malformed_dates(self):
        auth = await self.sign_in()
        holidays = [
            {"date": "2026-12-25", "name": "Christmas"},
            {"date": "missing", "name": "Malformed"},
        ]
        url = "/import/nager?country=GB&year=2026"
        with patch.object(NagerImporter, "fetch_raw", new=AsyncMock(return_value=holidays)):
            first = (await self.client.post(url, headers=auth)).json()
            repeated = (await self.client.post(url, headers=auth)).json()
        self.assertEqual((first["imported"], first["skipped"]), (1, 1))
        self.assertTrue(first["errors"])
        self.assertEqual((repeated["imported"], repeated["skipped"]), (0, 2))
        self.assertEqual(len((await self.client.get("/tasks", headers=auth)).json()), 1)

    async def test_upstream_errors_are_reported_without_internal_details(self):
        auth = await self.sign_in()
        url = "/import/nager?country=GB&year=2026"
        for error, expected in ((httpx.ConnectError("internal detail"), 502), (httpx.ReadTimeout("internal detail"), 504)):
            with self.subTest(expected=expected), patch.object(NagerImporter, "fetch_raw", new=AsyncMock(side_effect=error)):
                response = await self.client.post(url, headers=auth)
                self.assertEqual(response.status_code, expected)
                self.assertNotIn("internal detail", response.text)

    async def test_news_import_accepts_the_public_date_filter(self):
        auth = await self.sign_in()
        fetch = AsyncMock(return_value={"results": []})
        with patch.object(NewsImporter, "fetch_raw", new=fetch):
            response = await self.client.post("/import/news", headers=auth, json={"q": " launch ", "from": "2026-12-01"})
        self.assertEqual(response.status_code, 200)
        fetch.assert_awaited_once_with(q="launch", from_date=date(2026, 12, 1), limit=20)

    async def test_weather_supports_the_current_response_field(self):
        auth = await self.sign_in()
        forecast = {"daily": {"time": ["2026-12-05"], "weather_code": [61], "temperature_2m_max": [27]}}
        with patch.object(WeatherImporter, "fetch_raw", new=AsyncMock(return_value=forecast)):
            response = await self.client.post("/import/weather", headers=auth, json={"lat": 0, "lon": 0})
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["title"] for row in response.json()["details"]}, {"Взять зонт", "Пить больше воды"})


class MongoRepositoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_sparse_index_is_replaced_by_a_partial_unique_index(self):
        client = MagicMock()
        db = client.__getitem__.return_value
        db.users.create_index = AsyncMock()
        db.tasks.create_index = AsyncMock()
        db.tasks.index_information = AsyncMock(
            return_value={LEGACY_IMPORT_INDEX: {"key": IMPORT_INDEX_KEYS, "sparse": True}}
        )
        db.tasks.drop_index = AsyncMock()
        isolated_app = MagicMock()
        with patch("src.app.db.mongo.AsyncIOMotorClient", return_value=client):
            await init_mongo(isolated_app)
        db.tasks.create_index.assert_any_await(
            IMPORT_INDEX_KEYS, name="unique_import_source_per_user",
            unique=True, partialFilterExpression={"meta.source_id": {"$type": "string"}},
        )
        db.tasks.drop_index.assert_awaited_once_with(LEGACY_IMPORT_INDEX)

    async def test_concurrent_duplicate_import_is_skipped(self):
        collection = MagicMock()
        collection.update_one = AsyncMock(side_effect=DuplicateKeyError("duplicate"))
        collection.find_one = AsyncMock(return_value={"_id": ObjectId()})
        owner = str(ObjectId())
        entry = {"title": "Holiday", "meta": {"source_id": "same-source"}}
        result = await MotorTasksRepository(collection).insert_many_generic(owner, [entry])
        self.assertEqual(result, (0, []))
        self.assertNotIn("user_id", entry)
        collection.find_one.assert_awaited_once_with({"user_id": ObjectId(owner), "meta.source_id": "same-source"})
