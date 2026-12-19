"""Request models for the versioned HTTP API."""

from datetime import date

from pydantic import BaseModel, Field


class RunCreate(BaseModel):
    report_ids: list[int] = Field(min_length=1, max_length=17)
    start_date: date | None = None
    end_date: date | None = None
