# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""FastAPI app factory for ReformLab.

Run with:
    uvicorn reformlab.server.app:create_app --factory --host 0.0.0.0 --port 8000

Dev mode:
    uvicorn reformlab.server.app:create_app --factory --reload --port 8000
"""

from __future__ import annotations

import logging
import os
from dataclasses import asdict

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

import reformlab
from reformlab.server.auth import AuthMiddleware
from reformlab.server.auth import router as auth_router
from reformlab.server.routes.indicators import comparison_router
from reformlab.server.routes.indicators import router as indicators_router
from reformlab.server.routes.populations import router as populations_router
from reformlab.server.routes.portfolios import router as portfolios_router
from reformlab.server.routes.results import router as results_router
from reformlab.server.routes.runs import router as runs_router
from reformlab.server.routes.templates import router as templates_router
from reformlab.text import Refusal

logger = logging.getLogger(__name__)


def _cors_origins() -> list[str]:
    """Build CORS allowed origins list."""
    origins = ["http://localhost:5173"]  # Vite dev server
    extra = os.environ.get("REFORMLAB_CORS_ORIGINS", "")
    if extra:
        origins.extend(o.strip() for o in extra.split(",") if o.strip())
    return origins


def _is_dev() -> bool:
    """Check if running in development mode."""
    return os.environ.get("REFORMLAB_ENV", "production").lower() in ("dev", "development")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    dev_mode = _is_dev()
    app = FastAPI(
        title="ReformLab API",
        version=reformlab.__version__,
        # API docs only available in dev mode
        docs_url="/api/docs" if dev_mode else None,
        openapi_url="/api/openapi.json" if dev_mode else None,
    )

    # Health endpoint (unauthenticated, used by Docker healthcheck and uptime monitors)
    @app.get("/api/health")
    async def health() -> PlainTextResponse:
        return PlainTextResponse("ok")

    # Kamal proxy readiness endpoint.
    @app.get("/up")
    async def up() -> PlainTextResponse:
        return PlainTextResponse("ok")

    # CORS must be added BEFORE auth middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    # Auth middleware (skips /api/auth/login, /api/health, and docs in dev mode)
    app.add_middleware(AuthMiddleware)

    # Register route groups
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(runs_router, prefix="/api/runs")
    app.include_router(indicators_router, prefix="/api/indicators")
    app.include_router(comparison_router, prefix="/api/comparison")
    app.include_router(templates_router, prefix="/api/templates")
    app.include_router(populations_router, prefix="/api/populations")
    app.include_router(portfolios_router, prefix="/api/portfolios", tags=["portfolios"])
    app.include_router(results_router, prefix="/api/results", tags=["results"])

    # Register exception handlers
    _register_exception_handlers(app)

    logger.info("ReformLab API v%s initialized", reformlab.__version__)

    return app


def _register_exception_handlers(app: FastAPI) -> None:
    """Register exception handlers for domain errors."""
    from reformlab.interfaces.errors import (
        ConfigurationError,
        GroupingRefused,
        HouseholdsNotKept,
        SimulationError,
        ValidationErrors,
    )
    from reformlab.population.table import PopulationError
    from reformlab.templates.exceptions import PolicyError, PolicySetNotFoundError

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(
        request: object, exc: RequestValidationError
    ) -> JSONResponse:
        problems = [
            f"{'.'.join(str(part) for part in error['loc'][1:]) or 'request'}: {error['msg']}"
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": "Request refused",
                "what": "The server does not accept this request",
                "why": "; ".join(problems),
                "fix": "Correct the fields named above",
                "status_code": 422,
                "detail": jsonable_encoder(exc.errors(), exclude={"ctx", "input"}),
            },
        )

    @app.exception_handler(GroupingRefused)
    @app.exception_handler(HouseholdsNotKept)
    async def grouping_error_handler(
        request: object, exc: GroupingRefused | HouseholdsNotKept
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": "Not possible with these groups",
                "what": exc.what,
                "why": exc.why,
                "fix": exc.fix,
                "status_code": exc.status_code,
            },
        )

    @app.exception_handler(ConfigurationError)
    async def configuration_error_handler(
        request: object, exc: ConfigurationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": "Configuration error",
                "what": exc.field_path,
                "why": f"Expected {exc.expected}, got {exc.actual!r}",
                "fix": exc.fix or f"Provide a valid {exc.expected}",
                "status_code": 422,
            },
        )

    @app.exception_handler(PopulationError)
    async def population_error_handler(request: object, exc: PopulationError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": "Population refused",
                "what": exc.what,
                "why": exc.why,
                "fix": exc.fix,
                "status_code": exc.status_code,
            },
        )

    @app.exception_handler(ValidationErrors)
    async def validation_errors_handler(
        request: object, exc: ValidationErrors
    ) -> JSONResponse:
        issues = [
            {"field": issue.field_path, "message": issue.message, "fix": issue.fix}
            for issue in exc.issues
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": "Validation failed",
                "what": f"{len(exc.issues)} issues found",
                "why": str(issues),
                "fix": "Fix the reported issues",
                "status_code": 422,
            },
        )

    app.add_exception_handler(Refusal, _refusal)

    @app.exception_handler(SimulationError)
    async def simulation_error_handler(
        request: Request, exc: SimulationError
    ) -> JSONResponse:
        status_code = exc.status_code
        cause = exc.cause
        if isinstance(cause, Refusal):
            return await _refusal(request, cause)
        what = exc.message
        why = str(cause) if cause else "Unknown cause"
        fix = exc.fix or "Check server logs for details"
        error = "Simulation error"

        if status_code == 422:
            if hasattr(cause, "what"):
                error = "Normalization error"
            cause_what = getattr(cause, "what", None) or getattr(cause, "summary", None)
            cause_why = getattr(cause, "why", None) or getattr(cause, "reason", None)
            cause_fix = getattr(cause, "fix", None)
            if isinstance(cause_what, str):
                what = cause_what
            if isinstance(cause_why, str):
                why = cause_why
            if isinstance(cause_fix, str):
                fix = cause_fix

        return JSONResponse(
            status_code=status_code,
            content={
                "error": error,
                "what": what,
                "why": why,
                "fix": fix,
                "status_code": status_code,
            },
        )

    @app.exception_handler(PolicyError)
    async def policy_error_handler(request: object, exc: PolicyError) -> JSONResponse:
        missing = isinstance(exc, PolicySetNotFoundError)
        status_code = 404 if missing else 422
        return JSONResponse(
            status_code=status_code,
            content={
                "error": "Not found" if missing else "Policy refused",
                "what": exc.summary,
                "why": exc.reason,
                "fix": exc.fix,
                "status_code": status_code,
            },
        )


async def _refusal(request: Request, exc: Exception) -> JSONResponse:
    """Send what a refusal says, in both languages."""
    assert isinstance(exc, Refusal)
    content = {name: asdict(getattr(exc, name)) for name in ("what", "why", "fix")}
    return JSONResponse(status_code=exc.status_code, content=content)
