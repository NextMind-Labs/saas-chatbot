"""Document -> text -> chunks -> embeddings -> vector store. Runs in the worker."""
import json
import logging
import subprocess
import sys
from collections.abc import Callable

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import utcnow
from app.models import Document, DocumentStatus, Tenant
from app.services import ollama, storage, vector_store, webhooks
from app.services.chunking import chunk_pages
from app.services.extraction import ExtractionError, PageText
from app.services.ollama import AIServiceError
from app.services.vector_store import VectorStoreError

log = logging.getLogger(__name__)


class RetryableIngestionError(Exception):
    """A dependency was unavailable; the same file may succeed later."""


def extract_isolated(path, extension: str) -> list[PageText]:
    """Parse the untrusted file in a child process, so a hostile or broken file can
    hang or crash the parser without taking the worker down with it."""
    command = [
        sys.executable, "-m", "app.services.extraction", str(path), extension,
        str(settings.MAX_PDF_PAGES), str(settings.MAX_TABLE_ROWS),
    ]
    try:
        done = subprocess.run(
            command, capture_output=True, timeout=settings.EXTRACTION_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired as exc:
        raise ExtractionError("The file took too long to read") from exc
    try:
        result = json.loads(done.stdout.decode("utf-8"))
    except ValueError as exc:
        log.warning("Extraction crashed: %s", done.stderr.decode("utf-8", "replace")[-500:])
        raise ExtractionError("Could not read the file (it may be corrupted)") from exc
    if result.get("error"):
        raise ExtractionError(result["error"])
    return [PageText(page=p, text=t) for p, t in result["pages"]]


def bump_kb_version(db: Session, tenant_id: int) -> None:
    db.execute(
        update(Tenant).where(Tenant.id == tenant_id).values(kb_version=Tenant.kb_version + 1)
    )


def _event_data(document: Document) -> dict:
    return {
        "document_id": document.id,
        "external_id": document.external_id,
        "filename": document.original_filename,
        "status": document.status,
        "error": document.error_message,
    }


def ingest_document(
    db: Session, document_id: int, heartbeat: Callable[[], None] = lambda: None
) -> None:
    document = db.get(Document, document_id)
    if document is None:  # deleted while it was waiting
        return
    tenant_id, filename = document.tenant_id, document.original_filename
    storage_path, extension = document.storage_path, document.extension
    document.status = DocumentStatus.PROCESSING
    document.error_message = None
    db.commit()

    try:
        pages = extract_isolated(storage.resolve_path(storage_path), extension)
        chunks = chunk_pages(pages, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP)
        if not chunks:
            raise ExtractionError("The document has no usable text")
        if len(chunks) > settings.MAX_CHUNKS_PER_DOCUMENT:
            raise ExtractionError("The document is too long, please split it into smaller files")
        heartbeat()

        vectors: list[list[float]] = []
        size = max(1, settings.EMBEDDING_BATCH_SIZE)
        for i in range(0, len(chunks), size):
            vectors.extend(ollama.embed_texts([c.text for c in chunks[i:i + size]]))
            heartbeat()

        vector_store.replace_document_chunks(tenant_id, document_id, filename, chunks, vectors)
    except (AIServiceError, VectorStoreError) as exc:
        raise RetryableIngestionError(str(exc)) from exc
    except ExtractionError as exc:
        mark_failed(db, document_id, str(exc))
        return

    db.expire_all()
    document = db.get(Document, document_id, with_for_update=True)
    if document is None:  # deleted while it was being indexed: leave nothing behind
        db.rollback()
        vector_store.delete_document(tenant_id, document_id)
        return
    if document.status == DocumentStatus.PROCESSING:  # not re-queued with newer content
        document.status = DocumentStatus.INDEXED
    document.chunk_count = len(chunks)
    document.indexed_at = utcnow()
    bump_kb_version(db, tenant_id)
    webhooks.emit(db, tenant_id, "document.indexed", _event_data(document))
    db.commit()
    log.info("Indexed document %s (%d chunks)", document_id, len(chunks))


def mark_failed(db: Session, document_id: int, reason: str, will_retry: bool = False) -> None:
    document = db.get(Document, document_id)
    if document is None:
        return
    document.status = DocumentStatus.QUEUED if will_retry else DocumentStatus.FAILED
    document.error_message = reason[:500]
    if not will_retry:
        webhooks.emit(db, document.tenant_id, "document.failed", _event_data(document))
    db.commit()
