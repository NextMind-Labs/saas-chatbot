from datetime import datetime

from pydantic import BaseModel, ConfigDict


class JobResponse(BaseModel):
    id: int
    document_id: int
    status: str
    attempts: int
    max_attempts: int
    run_at: datetime
    last_error: str | None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class JobOverview(BaseModel):
    counts: dict[str, int]
    oldest_queued_age_seconds: int | None
    embedded_worker: bool
    redis: dict
