"""API route modules."""

from app.api.routes.admin_auth import router as admin_auth_router
from app.api.routes.admin_contacts import router as admin_contacts_router
from app.api.routes.admin_system import router as admin_system_router
from app.api.routes.admin_tuition import router as admin_tuition_router
from app.api.routes.chat import router as chat_router
from app.api.routes.health import router as health_router
from app.api.routes.tools import router as tools_router
from app.api.routes.whatsapp import router as whatsapp_router

__all__ = [
    "admin_auth_router",
    "admin_contacts_router",
    "admin_system_router",
    "admin_tuition_router",
    "chat_router",
    "health_router",
    "tools_router",
    "whatsapp_router",
]
