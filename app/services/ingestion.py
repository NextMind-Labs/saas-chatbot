"""Document -> text -> chunks -> embeddings -> Qdrant.
Runs synchronously for now; Day 7 moves it to a background worker."""
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Document, DocumentStatus
from app.services import ollama, storage, vector_store
from app.services.chunking import chunk_pages
from app.services.extraction import ExtractionError, extract_text
from app.services.ollama import AIServiceError
from app.services.vector_store import VectorStoreError

log = logging.getLogger(__name__)


def ingest_document(db: Session, document: Document) -> Document:
    document.status = DocumentStatus.PROCESSING
    document.error_message = None
    db.commit()

    try:
        path = storage.resolve_path(document.storage_path)
        pages = extract_text(path, document.extension)

        chunks = chunk_pages(pages, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP)
        if not chunks:
            raise ExtractionError("The document has no usable text")

        vectors = ollama.embed_texts([c.text for c in chunks])

        vector_store.replace_document_chunks(
            tenant_id=document.tenant_id,
            document_id=document.id,
            filename=document.original_filename,
            chunks=chunks,
            vectors=vectors,
        )

        document.status = DocumentStatus.INDEXED
        document.chunk_count = len(chunks)
        document.indexed_at = datetime.now(timezone.utc)
        log.info("Indexed document %s (%d chunks)", document.id, len(chunks))

    except (ExtractionError, AIServiceError, VectorStoreError) as exc:
        log.warning("Ingestion failed for document %s: %s", document.id, exc)
        document.status = DocumentStatus.FAILED
        document.error_message = str(exc)[:500]
        document.chunk_count = 0

    except Exception:
        log.exception("Unexpected ingestion error for document %s", document.id)
        document.status = DocumentStatus.FAILED
        document.error_message = "Unexpected error while processing the document"
        document.chunk_count = 0

    db.commit()
    db.refresh(document)
    return document
