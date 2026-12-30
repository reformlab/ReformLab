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
from reformlab.server.routes.views import router as views_router
from reformlab.text import Refusal, Text, said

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
    app.include_router(views_router, prefix="/api/views")
    app.include_router(templates_router, prefix="/api/templates")
    app.include_router(populations_router, prefix="/api/populations")
    app.include_router(portfolios_router, prefix="/api/portfolios", tags=["portfolios"])
    app.include_router(results_router, prefix="/api/results", tags=["results"])

    app.add_exception_handler(Refusal, _refusal)
    app.add_exception_handler(RequestValidationError, _invalid_request)

    logger.info("ReformLab API v%s initialized", reformlab.__version__)

    return app


async def _refusal(request: Request, exc: Exception) -> JSONResponse:
    """Send what a refusal says, in both languages."""
    assert isinstance(exc, Refusal)
    content = {name: asdict(getattr(exc, name)) for name in ("what", "why", "fix")}
    return JSONResponse(status_code=exc.status_code, content=content)


async def _invalid_request(request: Request, exc: Exception) -> JSONResponse:
    """Name the fields that are wrong. The words are ours for our own rules, else those of the library."""
    assert isinstance(exc, RequestValidationError)
    problems = []
    for error in exc.errors():
        field = ".".join(str(part) for part in error["loc"][1:]) or "request"
        cause = error.get("ctx", {}).get("error")
        why = said(cause) if isinstance(cause, Exception) else Text.same(error["msg"])
        problems.append(Text(f"{field}: {why.en}", f"{field} : {why.fr}"))
    return await _refusal(
        request,
        Refusal(
            Text("The server does not accept this request", "Le serveur n'accepte pas cette demande"),
            Text("; ".join(one.en for one in problems), " ; ".join(one.fr for one in problems)),
            Text("Correct the fields named above", "Corrigez les champs nommés ci-dessus"),
        ),
    )
