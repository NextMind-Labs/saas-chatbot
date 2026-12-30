import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import ollama, vector_store

log = logging.getLogger(__name__)
router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check():
    """Liveness: the process answers."""
    return {"status": "healthy", "service": "SaaS RAG Chatbot"}


@router.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    """Readiness: every dependency answers. Public, so it only says ok or not."""
    checks = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:
        log.exception("Database check failed")
        checks["database"] = False
    checks["vector_store"] = vector_store.health()["reachable"]
    checks["ai"] = ollama.health()["ready"]
    if not all(checks.values()):
        raise HTTPException(status_code=503, detail=checks)
    return {"status": "ready", "checks": checks}
