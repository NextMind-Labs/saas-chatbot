
from fastapi import FastAPI

from app.core.config import settings
from app.core.logging import setup_logging

from app.api.routes.health import router as health_router
from app.api.routes.auth import router as auth_router
from app.api.routes.tenants import router as tenants_router
from app.api.routes.users import router as users_router
from app.api.routes.api_keys import router as api_keys_router
from app.api.routes.integration import router as integration_router
from app.api.routes.documents import router as documents_router
from app.api.routes.ai import router as ai_router
from app.api.routes.chat import router as chat_router


setup_logging()

app = FastAPI(
    title=settings.APP_NAME,
    description="Multi-tenant SaaS RAG Chatbot API",
    version="0.6.0",
    debug=settings.DEBUG,
)

app.include_router(health_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(tenants_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(api_keys_router, prefix="/api/v1")
app.include_router(integration_router, prefix="/api/v1")
app.include_router(documents_router, prefix="/api/v1")
app.include_router(ai_router, prefix="/api/v1")
app.include_router(chat_router, prefix="/api/v1")


@app.get("/")
def root():
    return {
        "message": "Welcome to SaaS RAG Chatbot API",
        "version": "0.6.0",
    }
