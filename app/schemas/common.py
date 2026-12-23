"""Shared schema types and standardized error response models."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, Field, PlainSerializer


def _serialize_utc_datetime(value: datetime) -> str:
    """Serialize datetimes as ISO-8601 UTC strings ending in `Z`."""
    normalized = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return normalized.isoformat().replace("+00:00", "Z")


UTCTimestamp = Annotated[
    datetime,
    PlainSerializer(_serialize_utc_datetime, return_type=str, when_used="json"),
]


class ErrorDetail(BaseModel):
    """Sanitized field-level validation error entry."""

    field: str = Field(..., description="Location of the invalid field.")
    message: str = Field(..., description="Human-readable validation message.")


class ErrorBody(BaseModel):
    """Inner body of all standardized error responses."""

    code: str = Field(..., description="Stable machine-readable error code.")
    message: str = Field(..., description="Safe human-readable error message.")
    details: list[ErrorDetail] | None = Field(
        default=None,
        description="Optional list of field-level validation errors.",
    )


class ErrorResponse(BaseModel):
    """Envelope returned for all API error responses."""

    error: ErrorBody
