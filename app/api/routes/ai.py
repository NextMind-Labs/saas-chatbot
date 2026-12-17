from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import require_admin
from app.models import User
from app.services import ollama, vector_store
from app.services.ollama import AIServiceError

router = APIRouter(prefix="/ai", tags=["AI"])


@router.get("/health")
def ai_health(current_user: User = Depends(require_admin)):
    """Is Ollama up? Are the configured models installed? Is Qdrant usable?"""
    ollama_status = ollama.health()
    qdrant_status = vector_store.health()
    ready = (
        ollama_status["reachable"]
        and ollama_status["llm_model"]["installed"]
        and ollama_status["embedding_model"]["installed"]
        and qdrant_status["reachable"]
    )
    return {"ready": ready, "ollama": ollama_status, "qdrant": qdrant_status}


@router.post("/selftest")
def ai_selftest(current_user: User = Depends(require_admin)):
    """Run one real embedding and one real generation and report the latency."""
    try:
        return ollama.selftest()
    except AIServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
