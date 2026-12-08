"""FastAPI application entrypoint for Noman's Personal AI Assistant."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.routes import (
    admin_auth_router,
    admin_contacts_router,
    admin_system_router,
    admin_tuition_router,
    chat_router,
    health_router,
    tools_router,
    whatsapp_router,
)
from app.core.config import get_settings
from app.core.logging_utils import configure_secure_logging
from app.core.rate_limit import RateLimitMiddleware

logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach baseline HTTP security headers and prevent caching of admin API responses."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        if request.url.path.startswith("/api/admin/"):
            response.headers["Cache-Control"] = "no-store"
        return response


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = get_settings()
    configure_secure_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Backend API for Noman's Personal AI Assistant — a bilingual WhatsApp AI companion "
            "with contact-isolated memory, academic support, and fail-closed owner approvals."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(RateLimitMiddleware)

    @application.exception_handler(Exception)
    async def safe_unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled server exception: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal server error occurred."},
        )

    application.include_router(health_router)
    application.include_router(chat_router)
    application.include_router(admin_auth_router)
    application.include_router(admin_contacts_router)
    application.include_router(admin_system_router)
    application.include_router(admin_tuition_router)
    application.include_router(tools_router)
    application.include_router(whatsapp_router)
    return application


app = create_app()
