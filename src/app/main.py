from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pymongo.errors import ConnectionFailure

from src.app.api.auth import router as auth_router
from src.app.api.importers import router as import_router
from src.app.api.tasks import router as tasks_router
from src.app.core.config import settings
from src.app.db.mongo import close_mongo, init_mongo


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate()
    if os.getenv("DISABLE_MONGO_STARTUP") == "1":
        yield
        return

    await init_mongo(app)
    try:
        yield
    finally:
        await close_mongo(app)


app = FastAPI(title="Student Planner API", version="0.3.0", lifespan=lifespan)

if settings.CORS_ALLOW_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.CORS_ALLOW_ORIGINS),
        allow_credentials="*" not in settings.CORS_ALLOW_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(tasks_router, prefix="/tasks", tags=["tasks"])
app.include_router(import_router, prefix="/import", tags=["import"])


@app.get("/", tags=["root"])
async def root():
    return {"status": "ok", "message": "Student Planner API — see /docs"}


@app.get("/ui/tasks", response_class=HTMLResponse, tags=["ui"])
async def ui_tasks():
    return """<!doctype html><html lang="ru"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Студенческий планировщик</title></head><body>
    <h1>Студенческий планировщик</h1>
    <p>Откройте <a href="/docs">Swagger</a>, войдите через /auth/jwt/login
    и вставьте access_token в Authorize. После этого доступны задачи и импорт.</p>
    </body></html>"""


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = [{key: error[key] for key in ("loc", "msg", "type")} for error in exc.errors()]
    if request.url.path.startswith("/import/"):
        return JSONResponse(
            status_code=400,
            content={"detail": "Invalid input for import endpoint", "errors": errors},
        )
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(ConnectionFailure)
async def database_unavailable(request: Request, exc: ConnectionFailure):
    return JSONResponse(status_code=503, content={"detail": "Database temporarily unavailable"})
