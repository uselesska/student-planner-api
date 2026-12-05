from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.app.core.deps import get_current_user
from src.app.db.mongo import get_tasks_repo
from src.app.db.repositories import TasksRepository
from src.app.external.nager import NagerImporter
from src.app.external.news_spaceflight import NewsImporter
from src.app.external.weather_open_meteo import WeatherImporter
from src.app.models.tasks import ImportResult, NewsImportRequest, WeatherImportRequest
from src.app.services.import_service import execute_import

router = APIRouter()


@router.post("/nager", response_model=ImportResult)
async def import_nager(
    country: Annotated[str, Query(pattern=r"^[A-Za-z]{2}$")],
    year: Annotated[int, Query(ge=1900, le=2100)],
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
):
    return await execute_import(
        importer=NagerImporter(),
        user_id=user["id"],
        tasks_repo=tasks,
        fetch_kwargs={"country": country, "year": year},
        normalize_kwargs={"country": country},
    )


@router.post("/weather", response_model=ImportResult)
async def import_weather(
    request: WeatherImportRequest,
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
):
    coordinates = {"lat": request.lat, "lon": request.lon}
    return await execute_import(
        importer=WeatherImporter(),
        user_id=user["id"],
        tasks_repo=tasks,
        fetch_kwargs={**coordinates, "days": request.days},
        normalize_kwargs={
            **coordinates,
            "hot_from": request.hot_from,
            "cold_to": request.cold_to,
        },
    )


@router.post("/news", response_model=ImportResult)
async def import_news(
    request: NewsImportRequest,
    tasks: TasksRepository = Depends(get_tasks_repo),
    user=Depends(get_current_user),
):
    return await execute_import(
        importer=NewsImporter(),
        user_id=user["id"],
        tasks_repo=tasks,
        fetch_kwargs={"q": request.q, "from_date": request.from_, "limit": request.limit},
    )
