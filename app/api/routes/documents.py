from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_admin
from app.db.session import get_db
from app.models import Document, DocumentStatus, User
from app.schemas.document import DocumentResponse
from app.services import documents, jobs, storage

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("", response_model=DocumentResponse, status_code=201)
def upload_document(
    file: UploadFile = File(...),
    process: bool = Query(True, description="Queue the document for indexing right away"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Returns immediately; the worker indexes the file. Poll the document's status."""
    return documents.upload(db, admin.tenant, file, admin.id, process)


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = select(Document).where(Document.tenant_id == user.tenant_id)
    if status:
        if status not in DocumentStatus.ALL:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid status. Allowed: {', '.join(DocumentStatus.ALL)}",
            )
        query = query.where(Document.status == status)
    return db.scalars(query.order_by(Document.id.desc()).limit(limit).offset(offset)).all()


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return documents.get_document(db, user.tenant_id, document_id)


@router.get("/{document_id}/download")
def download_document(
    document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    document = documents.get_document(db, user.tenant_id, document_id)
    path = storage.resolve_path(document.storage_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File is missing from storage")
    return FileResponse(
        path, media_type=document.content_type, filename=document.original_filename
    )


@router.post("/{document_id}/process", response_model=DocumentResponse, status_code=202)
def process_document(
    document_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    """Queue a document for (re-)indexing. Safe to call repeatedly."""
    document = documents.get_document(db, admin.tenant_id, document_id)
    jobs.enqueue_ingestion(db, document)
    db.commit()
    return document


@router.delete("/{document_id}")
def delete_document(
    document_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    documents.delete(db, documents.get_document(db, admin.tenant_id, document_id), admin.id)
    return {"message": "Document deleted successfully"}
