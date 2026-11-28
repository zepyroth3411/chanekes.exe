"""Modelos de eventos urbanos de NEXUS."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EventCategory(str, Enum):
    ACCIDENT = "accident"
    FLOOD = "flood"
    ROADWORK = "roadwork"
    PROTEST = "protest"
    FIRE = "fire"
    WEATHER = "weather"
    OTHER = "other"


class EventSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EventStatus(str, Enum):
    ACTIVE = "active"
    RESOLVED = "resolved"


class EventSource(str, Enum):
    MANUAL = "manual"
    SIMULATION = "simulation"
    EXTERNAL = "external"


class EventLocation(BaseModel):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    address: str | None = Field(default=None, max_length=250)
    segment_ids: list[str] = Field(default_factory=list, max_length=50)


class EventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=150)
    reporter_name: str | None = Field(default=None, min_length=2, max_length=40, pattern=r"^[^<>\\x00-\\x1f]+$")
    description: str | None = Field(default=None, max_length=2000)
    category: EventCategory
    severity: EventSeverity
    source: EventSource = EventSource.MANUAL
    location: EventLocation
    impact_radius_m: float = Field(
        default=0, ge=0, le=1000, allow_inf_nan=False,
        description="Radio de influencia simulado, en metros",
    )


class UrbanEvent(EventCreate):
    id: UUID
    status: EventStatus = EventStatus.ACTIVE
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at: datetime | None = None
