from __future__ import annotations

from datetime import date as Date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

AllowedType = Literal["task", "meeting", "deadline", "holiday", "news"]
AllowedStatus = Literal["todo", "done"]
TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class TaskCreate(BaseModel):
    title: TaskTitle
    date: Date
    type: AllowedType = "task"


class TaskUpdate(BaseModel):
    title: TaskTitle | None = None
    date: Date | None = None
    type: AllowedType | None = None
    status: AllowedStatus | None = None

    @model_validator(mode="after")
    def reject_explicit_nulls(self) -> TaskUpdate:
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Task fields cannot be null")
        return self


class TaskOut(BaseModel):
    id: str
    title: str
    date: Date
    type: AllowedType
    status: AllowedStatus
    source: Literal["local", "nager", "open-meteo", "spaceflight"] = "local"


class ImportTaskOut(BaseModel):
    id: str
    title: str
    date: Date
    type: AllowedType
    status: AllowedStatus
    source: str


class ImportResult(BaseModel):
    imported: int
    skipped: int
    details: list[ImportTaskOut]
    errors: list[str] = Field(default_factory=list)


class WeatherImportRequest(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    days: int = Field(default=3, ge=1, le=7)
    hot_from: float = Field(default=25.0, ge=0, allow_inf_nan=False)
    cold_to: float = Field(default=0.0, ge=-100, le=100)

    @model_validator(mode="after")
    def validate_thresholds(self) -> WeatherImportRequest:
        if self.hot_from < self.cold_to:
            raise ValueError("hot_from must be >= cold_to")
        return self


class NewsImportRequest(BaseModel):
    model_config = ConfigDict(alias_generator=lambda field: field.removesuffix("_"))

    q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    from_: Date | None = None
    limit: int = Field(default=20, ge=1, le=50)
