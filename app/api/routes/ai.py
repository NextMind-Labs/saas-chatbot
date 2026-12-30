from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import require_admin
from app.core.config import settings
from app.core.rate_limit import enforce
from app.models import User
from app.services import ollama
from app.services.ollama import AIServiceError

router = APIRouter(prefix="/ai", tags=["AI"])


@router.get("/health")
def ai_health(admin: User = Depends(require_admin)):
    """Tenants share the server, so they learn whether the AI works, not where it runs."""
    status = ollama.health()
    return {
        "ready": status["ready"],
        "llm_model": status["llm_model"],
        "embedding_model": status["embedding_model"],
    }


@router.post("/selftest")
def ai_selftest(admin: User = Depends(require_admin)):
    """Run one real embedding and one real generation and report the latency."""
    enforce("selftest", str(admin.tenant_id), 5, 600)
    try:
        with ollama.gate.slot(settings.LLM_QUEUE_TIMEOUT_SECONDS):
            return ollama.selftest()
    except AIServiceError:
        raise HTTPException(status_code=503, detail="The AI service is unavailable")
