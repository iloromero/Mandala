"""Shared error body and the exception that produces it."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    code: str = Field(description="Machine-readable error code.")
    message: str = Field(description="Human-readable error explanation.")
    request_id: str = Field(description="Unique request identifier for troubleshooting.")
    field_errors: dict[str, str] = Field(default_factory=dict, description="Per-field validation details.")


class ApiError(Exception):
    """Raise from a handler to answer with a status code and the shared error body."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
