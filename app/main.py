import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import inspect

from app.api.routes import (
    ai,
    answers,
    api_keys,
    auth,
    chat,
    documents,
    health,
    insights,
    integration,
    leads,
    sources,
    tenants,
    users,
    webhooks,
    widgets,
)
from app.core.config import settings
from app.core.logging import setup_logging
from app.core.middleware import GatewayMiddleware
from app.core.site import Site
from app.db.session import Base, engine
from app.services import ollama

VERSION = "2.0.0"
WEB = Path(__file__).parent / "web"  # built from frontend/ with `npm run build`

setup_logging()


def _require_tables() -> None:
    """Stop with one clear line instead of failing on every request."""
    missing = set(Base.metadata.tables) - set(inspect(engine).get_table_names())
    if missing:
        raise RuntimeError(
            "The database is not ready. Run: python scripts/setup_dev.py "
            f"(missing tables: {', '.join(sorted(missing))})"
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    _require_tables()
    stop = threading.Event()
    thread = None
    if settings.WORKER_IN_API:
        from app.worker import run_forever

        thread = threading.Thread(target=run_forever, args=(stop,), daemon=True)
        thread.start()
    if settings.WARM_UP_MODELS:
        threading.Thread(target=ollama.warm_up, daemon=True).start()
    yield
    stop.set()
    if thread:
        thread.join(timeout=5)


_docs = not settings.is_production
app = FastAPI(
    title=settings.APP_NAME,
    description="Multi-tenant SaaS RAG Chatbot API",
    version=VERSION,
    debug=settings.DEBUG,
    lifespan=lifespan,
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)

if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
app.add_middleware(GatewayMiddleware)

v1 = APIRouter(prefix="/api/v1")
for module in (health, auth, tenants, users, documents, chat, insights,
               api_keys, webhooks, integration, sources, answers, leads,
               ai, widgets):
    v1.include_router(module.router)
v1.include_router(widgets.public_router)
app.include_router(v1)


@app.get("/widget.js", include_in_schema=False)
def widget_script():
    return FileResponse(
        WEB / "widget.js",
        media_type="text/javascript",
        headers={
            "Cache-Control": "public, max-age=3600",
            "Cross-Origin-Resource-Policy": "cross-origin",
        },
    )


app.mount("/", Site(directory=WEB, html=True), name="site")
