"""Contrato v1 de observaciones SIMULADAS vinculadas a incidentes existentes."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SimulatedSourceType(str, Enum):
    CAMERA = "camera"
    SENSOR = "sensor"
    CITIZEN = "citizen"
    NEWS = "news"


class ObservationLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class ObservationCreate(BaseModel):
    """Create an unverified, simulated observation. Never accept a verification claim."""
    model_config = ConfigDict(extra="forbid")

    source_type: SimulatedSourceType
    source_reference: str = Field(min_length=1, max_length=120)
    observed_at: datetime
    summary: str = Field(min_length=3, max_length=500)
    location: ObservationLocation | None = None
    evidence_ref: str | None = Field(default=None, min_length=1, max_length=256)

    @field_validator("observed_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("observed_at requiere zona horaria")
        return value.astimezone(timezone.utc)


class EventObservation(ObservationCreate):
    observation_id: UUID = Field(default_factory=uuid4)
    event_id: UUID
    data_mode: Literal["simulation"] = "simulation"
    verification_status: Literal["unverified"] = "unverified"
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("received_at")
    @classmethod
    def received_timezone(cls, value):
        return cls.require_timezone(value)

    @model_validator(mode="after")
    def chronological(self):
        if self.observed_at > self.received_at:
            raise ValueError("observed_at must not exceed received_at")
        return self
