from typing import Any

from pydantic import BaseModel


class StatusResponse(BaseModel):
    project: str
    status: str
    scope: str


class HealthResponse(BaseModel):
    ok: bool
    version: str
    required_datasets_available: bool
    engine_available: bool
    air_quality_models_available: bool = False
    ml_integrity: dict[str, Any] | None = None
    air_integrity: dict[str, Any] | None = None
    datasets: dict[str, Any]
