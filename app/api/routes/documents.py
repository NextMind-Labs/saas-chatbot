import hashlib
import logging

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_admin
from app.core.config import settings
from app.db.session import get_db
from app.models import Document, DocumentStatus, User
from app.schemas.document import DocumentResponse
from app.services import storage, vector_store
from app.services.file_validation import FileValidationError, validate_upload
from app.services.ingestion import ingest_document
from app.services.vector_store import VectorStoreError

log = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["Documents"])


def _get_tenant_document(db: Session, tenant_id: int, document_id: int) -> Document:
    """The ONLY way routes load a document: always scoped to the caller's tenant."""
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.tenant_id == tenant_id,
        )
    )
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.post("", response_model=DocumentResponse, status_code=201)
def upload_document(
    file: UploadFile = File(...),
    process: bool = Query(False, description="Index the document right after upload"),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = file.file.read(max_bytes + 1)  # never read more than limit+1 into memory

    try:
        info = validate_upload(
            file.filename or "",
            data,
            max_bytes,
            settings.allowed_extensions,
        )
    except FileValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    sha256 = hashlib.sha256(data).hexdigest()

    duplicate = db.scalar(
        select(Document).where(
            Document.tenant_id == current_user.tenant_id,
            Document.sha256 == sha256,
        )
    )
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail=f"This file was already uploaded (document id {duplicate.id})",
        )

    storage_path = storage.save_document_bytes(current_user.tenant_id, info.extension, data)

    document = Document(
        tenant_id=current_user.tenant_id,
        uploaded_by=current_user.id,
        original_filename=info.filename,
        storage_path=storage_path,
        extension=info.extension,
        content_type=info.content_type,
        size_bytes=len(data),
        sha256=sha256,
        status=DocumentStatus.UPLOADED,
    )

    try:
        db.add(document)
        db.commit()
        db.refresh(document)
    except IntegrityError:
        db.rollback()
        storage.delete_file(storage_path)
        raise HTTPException(status_code=409, detail="This file was already uploaded")

    if process:
        document = ingest_document(db, document)

    return document


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = select(Document).where(Document.tenant_id == current_user.tenant_id)
    if status:
        if status not in DocumentStatus.ALL:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid status. Allowed: {', '.join(DocumentStatus.ALL)}",
            )
        query = query.where(Document.status == status)
    query = query.order_by(Document.id.desc()).limit(limit).offset(offset)
    return db.scalars(query).all()


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_tenant_document(db, current_user.tenant_id, document_id)


@router.get("/{document_id}/download")
def download_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = _get_tenant_document(db, current_user.tenant_id, document_id)
    path = storage.resolve_path(document.storage_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File is missing from storage")
    return FileResponse(
        path,
        media_type=document.content_type,
        filename=document.original_filename,
    )


@router.post("/{document_id}/process", response_model=DocumentResponse)
def process_document(
    document_id: int,
    force: bool = Query(False, description="Re-run even if status is 'processing'"),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Index (or re-index) a document. Safe to call repeatedly."""
    document = _get_tenant_document(db, current_user.tenant_id, document_id)
    if document.status == DocumentStatus.PROCESSING and not force:
        raise HTTPException(
            status_code=409,
            detail="Document is already being processed (use force=true if it is stuck)",
        )
    return ingest_document(db, document)


@router.delete("/{document_id}")
def delete_document(
    document_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    document = _get_tenant_document(db, current_user.tenant_id, document_id)

    # Vectors first: if this fails we keep the row, so deleted content can never
    # keep answering chat questions without being visible/removable.
    try:
        vector_store.delete_document(document.tenant_id, document.id)
    except VectorStoreError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    storage.delete_file(document.storage_path)
    db.delete(document)
    db.commit()
    return {"message": "Document deleted successfully"}
