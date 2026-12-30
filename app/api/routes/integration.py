"""Server-to-server API. The key stays on the customer's server and is sent as X-API-Key."""
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.dependencies import ApiCaller, get_api_caller, require_scope
from app.db.session import get_db
from app.schemas.chat import ChatResponse
from app.schemas.document import DocumentResponse
from app.schemas.integration import ApiChatRequest, TextDocument
from app.services import chat as chat_service
from app.services import documents
from app.services.chat import Actor

router = APIRouter(prefix="/integration", tags=["Integration"])

can_chat = require_scope("chat")
can_read = require_scope("documents:read")
can_write = require_scope("documents:write")


@router.get("/tenant")
def get_tenant_from_api_key(caller: ApiCaller = Depends(get_api_caller)):
    return {
        "tenant_id": caller.tenant.id,
        "tenant_name": caller.tenant.name,
        "tenant_slug": caller.tenant.slug,
        "scopes": caller.scopes,
    }


@router.post("/chat", response_model=ChatResponse)
def api_chat(
    data: ApiChatRequest, caller: ApiCaller = Depends(can_chat), db: Session = Depends(get_db)
):
    """`stream: true` switches the reply to Server-Sent Events."""
    actor = Actor(tenant_id=caller.tenant.id, channel="api", external_user_id=data.user_id)
    turn = chat_service.prepare(
        db, actor, data.question, data.conversation_id, document_ids=data.document_ids
    )
    return chat_service.sse(turn) if data.stream else chat_service.answer(turn)


@router.post("/documents", response_model=DocumentResponse, status_code=201)
def api_upload(
    file: UploadFile = File(...),
    caller: ApiCaller = Depends(can_write),
    db: Session = Depends(get_db),
):
    return documents.upload(db, caller.tenant, file, user_id=None)


@router.put("/documents/text", response_model=DocumentResponse)
def api_upsert_text(
    data: TextDocument,
    response: Response,
    caller: ApiCaller = Depends(can_write),
    db: Session = Depends(get_db),
):
    """Create or update one record (product, policy, ticket...) by your own id."""
    document, changed = documents.upsert_text(
        db, caller.tenant, data.external_id, data.title, data.text
    )
    response.status_code = 202 if changed else 200
    return document


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def api_get_document(
    document_id: int, caller: ApiCaller = Depends(can_read), db: Session = Depends(get_db)
):
    return documents.get_document(db, caller.tenant.id, document_id)


@router.delete("/documents")
def api_delete_document(
    external_id: str = Query(min_length=1, max_length=200),
    caller: ApiCaller = Depends(can_write),
    db: Session = Depends(get_db),
):
    document = documents.find_external(db, caller.tenant.id, external_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    documents.delete(db, document, user_id=None)
    return {"message": "Document deleted successfully"}
