"""Document use-cases shared by the dashboard and the server-to-server API."""
import hashlib

from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Document, DocumentStatus, QAEntry, Tenant
from app.services import jobs, storage, vector_store
from app.services.file_validation import FileValidationError, sanitize_filename, validate_upload
from app.services.ingestion import bump_kb_version
from app.services.usage import audit, check_storage
from app.services.vector_store import VectorStoreError


def get_document(db: Session, tenant_id: int, document_id: int) -> Document:
    """The ONLY way to load a document: always scoped to the caller's tenant."""
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.tenant_id == tenant_id)
    )
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


def find_external(db: Session, tenant_id: int, external_id: str) -> Document | None:
    return db.scalar(
        select(Document).where(
            Document.tenant_id == tenant_id, Document.external_id == external_id
        )
    )


def upload(
    db: Session, tenant: Tenant, file: UploadFile, user_id: int | None, process: bool = True
) -> Document:
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = file.file.read(max_bytes + 1)  # never read more than limit+1 into memory
    try:
        info = validate_upload(file.filename or "", data, max_bytes, settings.allowed_extensions)
    except FileValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    sha256 = hashlib.sha256(data).hexdigest()
    duplicate = db.scalar(
        select(Document.id).where(Document.tenant_id == tenant.id, Document.sha256 == sha256)
    )
    if duplicate:
        raise HTTPException(
            status_code=409, detail=f"This file was already uploaded (document id {duplicate})"
        )
    check_storage(db, tenant, len(data), new_document=True)

    path = storage.save_document_bytes(tenant.id, info.extension, data)
    document = Document(
        tenant_id=tenant.id,
        uploaded_by=user_id,
        original_filename=info.filename,
        storage_path=path,
        extension=info.extension,
        content_type=info.content_type,
        size_bytes=len(data),
        sha256=sha256,
        status=DocumentStatus.UPLOADED,
    )
    try:
        db.add(document)
        db.flush()
        if process:
            jobs.enqueue_ingestion(db, document)
        audit(db, tenant.id, "document.uploaded", info.filename, user_id)
        db.commit()
    except IntegrityError:
        db.rollback()
        storage.delete_file(path)
        raise HTTPException(status_code=409, detail="This file was already uploaded")
    return document


def upsert_text(
    db: Session, tenant: Tenant, external_id: str, title: str, text: str
) -> tuple[Document, bool]:
    """Create or replace a record synced from the customer's system.
    Returns (document, changed); identical content is not indexed again."""
    data = text.encode("utf-8")
    # The external id is part of the hash: two records may hold the same text.
    sha256 = hashlib.sha256(f"{external_id}\0{title}\0".encode() + data).hexdigest()
    document = find_external(db, tenant.id, external_id)
    if document and document.sha256 == sha256 and document.status != DocumentStatus.FAILED:
        return document, False

    check_storage(
        db, tenant, len(data) - (document.size_bytes if document else 0), document is None
    )
    path = storage.save_document_bytes(tenant.id, "txt", data)
    old_path = None
    if document is None:
        document = Document(
            tenant_id=tenant.id, external_id=external_id, extension="txt",
            content_type="text/plain",
        )
        db.add(document)
    else:
        old_path = document.storage_path
    document.original_filename = sanitize_filename(title)
    document.storage_path = path
    document.size_bytes = len(data)
    document.sha256 = sha256
    document.status = DocumentStatus.QUEUED
    try:
        db.flush()
        jobs.enqueue_ingestion(db, document)
        db.commit()
    except IntegrityError:
        db.rollback()
        storage.delete_file(path)
        raise HTTPException(status_code=409, detail="This record is being synced already")
    if old_path:
        storage.delete_file(old_path)
    return document, True


def delete(db: Session, document: Document, user_id: int | None) -> None:
    # Vectors first: if this fails the row stays, so deleted content can never keep
    # answering questions without being visible and removable.
    try:
        vector_store.delete_document(document.tenant_id, document.id)
    except VectorStoreError:
        raise HTTPException(status_code=503, detail="The knowledge base is unavailable, try again")
    path = document.storage_path
    audit(db, document.tenant_id, "document.deleted", document.original_filename, user_id)
    bump_kb_version(db, document.tenant_id)
    if (document.external_id or "").startswith("qa:"):
        entry = db.get(QAEntry, int(document.external_id[3:]))
        if entry and entry.tenant_id == document.tenant_id:
            db.delete(entry)
    db.delete(document)
    db.commit()
    storage.delete_file(path)
