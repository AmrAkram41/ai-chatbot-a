"""Application exceptions and centralized FastAPI error handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base exception mapped to a consistent HTTP error envelope."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


class NotFoundError(AppError):
    """Raised when a requested resource does not exist."""

    def __init__(self, code: str = "NOT_FOUND", message: str = "Resource not found.") -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code=code,
            message=message,
        )


class ValidationAppError(AppError):
    """Raised for domain validation failures beyond static request schema rules."""

    def __init__(
        self,
        code: str = "VALIDATION_ERROR",
        message: str = "The request payload is invalid.",
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code=code,
            message=message,
            details=details,
        )


class ForbiddenError(AppError):
    """Raised when a caller attempts a disallowed operation."""

    def __init__(
        self,
        code: str = "FORBIDDEN",
        message: str = "This operation is not permitted.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code=code,
            message=message,
        )


class DatabaseUnavailableError(AppError):
    """Raised when the database cannot be reached or fails unexpectedly."""

    def __init__(
        self,
        message: str = "The database service is currently unavailable.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="DATABASE_UNAVAILABLE",
            message=message,
        )


class AIProviderError(AppError):
    """Base error for outbound AI provider failures."""


class AIProviderNotConfiguredError(AIProviderError):
    """Raised when required AI provider settings are missing or invalid."""

    def __init__(
        self,
        message: str = "The AI provider is not properly configured.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="AI_PROVIDER_NOT_CONFIGURED",
            message=message,
        )


class AIProviderAuthError(AIProviderError):
    """Raised when the upstream AI provider rejects credentials."""

    def __init__(
        self,
        message: str = "The AI provider rejected authentication credentials.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="AI_PROVIDER_AUTH_FAILED",
            message=message,
        )


class AIProviderRateLimitError(AIProviderError):
    """Raised when the upstream AI provider enforces a rate limit."""

    def __init__(
        self,
        message: str = "The AI provider rate limit has been exceeded. Please try again later.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="AI_PROVIDER_RATE_LIMITED",
            message=message,
        )


class AIProviderUnavailableError(AIProviderError):
    """Raised when the upstream AI provider is unreachable or returns a 5xx error."""

    def __init__(
        self,
        message: str = "The AI service is currently unavailable.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="AI_PROVIDER_UNAVAILABLE",
            message=message,
        )


class AIProviderTimeoutError(AIProviderError):
    """Raised when an AI provider request exceeds the configured timeout."""

    def __init__(
        self,
        message: str = "The AI service timed out while generating a response.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            code="AI_PROVIDER_TIMEOUT",
            message=message,
        )


class AIProviderBadResponseError(AIProviderError):
    """Raised when the AI provider returns an invalid or unexpected response."""

    def __init__(
        self,
        message: str = "The AI service returned an invalid response.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="AI_PROVIDER_BAD_RESPONSE",
            message=message,
        )


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, str]] | None = None,
) -> JSONResponse:
    """Build a JSONResponse adhering to the project error envelope."""
    error_body: dict[str, Any] = {
        "code": code,
        "message": message,
    }
    if details:
        error_body["details"] = details
    return JSONResponse(status_code=status_code, content={"error": error_body})


def _http_status_to_code(status_code: int) -> str:
    """Map standard HTTP error codes to stable string identifiers."""
    mapping = {
        status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
        status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
        status.HTTP_403_FORBIDDEN: "FORBIDDEN",
        status.HTTP_404_NOT_FOUND: "NOT_FOUND",
        status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
        status.HTTP_409_CONFLICT: "CONFLICT",
        status.HTTP_422_UNPROCESSABLE_ENTITY: "VALIDATION_ERROR",
        status.HTTP_429_TOO_MANY_REQUESTS: "RATE_LIMITED",
        status.HTTP_502_BAD_GATEWAY: "BAD_GATEWAY",
        status.HTTP_503_SERVICE_UNAVAILABLE: "SERVICE_UNAVAILABLE",
        status.HTTP_504_GATEWAY_TIMEOUT: "GATEWAY_TIMEOUT",
    }
    return mapping.get(status_code, f"HTTP_{status_code}")


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized exception handlers on the FastAPI application."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "HTTP request error."
        return _error_response(
            status_code=exc.status_code,
            code=_http_status_to_code(exc.status_code),
            message=message,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        # Emit field paths and error messages only (omit raw rejected input values).
        details: list[dict[str, str]] = []
        for err in exc.errors():
            location = ".".join(str(part) for part in err.get("loc", ()))
            details.append(
                {
                    "field": location,
                    "message": str(err.get("msg", "Invalid value.")),
                }
            )
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
            message="Request validation failed.",
            details=details,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        logger.exception("Unhandled application error")
        return _error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal error occurred.",
        )
