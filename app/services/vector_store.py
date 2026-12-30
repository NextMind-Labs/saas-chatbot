"""Vector store with two interchangeable backends (same public API):

  * local   (default, QDRANT_URL empty): SQLite file in STORAGE_PATH + cosine search.
            Needs no server, no Docker and no native DLLs. Good for dev / small tenants.
  * qdrant  (QDRANT_URL=http://host:6333): Qdrant REST API over httpx (no grpc).

In both, every row/point carries tenant_id and EVERY search/delete is filtered by it
(tenant isolation)."""
import array
import heapq
import logging
import math
import operator
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.core.config import settings
from app.services.chunking import Chunk

try:
    import numpy
except ImportError:  # optional: e.g. blocked native DLLs on a locked-down Windows PC
    numpy = None

log = logging.getLogger(__name__)

_NAMESPACE = uuid.UUID("6f1c2d8e-3b0a-4c55-9a77-1d2e3f405162")
_UPSERT_BATCH = 64


class VectorStoreError(Exception):
    pass


@dataclass
class SearchHit:
    score: float
    document_id: int
    filename: str
    page: int | None
    chunk_index: int
    text: str


def _normalize(vector) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]


def _dim_error(stored: int, wanted: int) -> VectorStoreError:
    return VectorStoreError(
        f"Stored vectors have {stored} dimensions but the embedding model "
        f"'{settings.EMBEDDING_MODEL}' produces {wanted}. You changed the embedding model: "
        "re-process your documents (POST /documents/{id}/process) after clearing old data."
    )


def _top_matches(query: list[float], rows, top_k: int) -> list[tuple[float, int]]:
    """Exact cosine search over unit vectors. NumPy makes it ~100x faster when present."""
    if not rows:
        return []
    size = len(query) * 4
    for _, blob in rows:
        if len(blob) != size:
            raise _dim_error(len(blob) // 4, len(query))
    if numpy is not None:
        matrix = numpy.frombuffer(b"".join(blob for _, blob in rows), dtype=numpy.float32)
        scores = matrix.reshape(len(rows), len(query)) @ numpy.asarray(query, numpy.float32)
        return [(float(scores[i]), rows[i][0]) for i in numpy.argsort(-scores)[:top_k]]
    scored = []
    for row_id, blob in rows:
        stored = array.array("f")
        stored.frombytes(blob)
        scored.append((sum(map(operator.mul, query, stored)), row_id))
    return heapq.nlargest(top_k, scored)


# --------------------------------------------------------------------------- local
class _LocalStore:
    mode = "local"

    def __init__(self, path: str):
        self.lock = threading.RLock()
        try:
            self.conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
            # the API reads while the worker process writes
            self.conn.execute("PRAGMA journal_mode=WAL")
            with self.lock, self.conn:
                self.conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS chunks (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        tenant_id INTEGER NOT NULL,
                        document_id INTEGER NOT NULL,
                        chunk_index INTEGER NOT NULL,
                        filename TEXT NOT NULL,
                        page INTEGER,
                        text TEXT NOT NULL,
                        vector BLOB NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS ix_chunks_tenant_doc
                        ON chunks (tenant_id, document_id);
                    """
                )
        except sqlite3.Error as exc:
            raise VectorStoreError(f"Cannot open local vector store: {exc}") from exc

    def replace(self, tenant_id, document_id, filename, chunks, vectors):
        rows = [
            (
                tenant_id,
                document_id,
                c.index,
                filename,
                c.page,
                c.text,
                array.array("f", _normalize(v)).tobytes(),
            )
            for c, v in zip(chunks, vectors)
        ]
        try:
            with self.lock, self.conn:  # one transaction: delete old + insert new
                self.conn.execute(
                    "DELETE FROM chunks WHERE tenant_id = ? AND document_id = ?",
                    (tenant_id, document_id),
                )
                self.conn.executemany(
                    "INSERT INTO chunks (tenant_id, document_id, chunk_index, filename, "
                    "page, text, vector) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    rows,
                )
        except sqlite3.Error as exc:
            raise VectorStoreError(f"Vector store error while indexing: {exc}") from exc

    def search(self, tenant_id, vector, top_k, document_ids):
        query = _normalize(vector)
        where = "tenant_id = ?"
        params: list = [tenant_id]
        if document_ids:
            where += " AND document_id IN (%s)" % ",".join("?" * len(document_ids))
            params += list(document_ids)
        try:
            with self.lock:
                # vectors only: the text is read later, just for the winners
                rows = self.conn.execute(
                    f"SELECT id, vector FROM chunks WHERE {where}", params
                ).fetchall()
                best = _top_matches(query, rows, top_k)
                hits = []
                for score, row_id in best:
                    row = self.conn.execute(
                        "SELECT document_id, filename, page, chunk_index, text "
                        "FROM chunks WHERE id = ? AND tenant_id = ?",
                        (row_id, tenant_id),
                    ).fetchone()
                    if row:  # may have been re-indexed a moment ago
                        hits.append(SearchHit(score, *row))
        except sqlite3.Error as exc:
            raise VectorStoreError(f"Vector store error while searching: {exc}") from exc
        return hits

    def delete(self, tenant_id, document_id):
        try:
            with self.lock, self.conn:
                self.conn.execute(
                    "DELETE FROM chunks WHERE tenant_id = ? AND document_id = ?",
                    (tenant_id, document_id),
                )
        except sqlite3.Error as exc:
            raise VectorStoreError(f"Vector store error while deleting: {exc}") from exc

    def health(self) -> dict:
        with self.lock:
            count = self.conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        return {"collection_exists": True, "points": count}


# --------------------------------------------------------------------------- qdrant (REST)
class _QdrantRest:
    mode = "qdrant"

    def __init__(self, url: str, api_key: str):
        import httpx

        self._httpx = httpx
        headers = {"api-key": api_key} if api_key else {}
        self.client = httpx.Client(base_url=url.rstrip("/"), headers=headers, timeout=30)
        self.name = settings.QDRANT_COLLECTION

    def _call(self, method: str, path: str, body: dict | None = None, ok_404: bool = False):
        try:
            response = self.client.request(method, path, json=body)
        except self._httpx.HTTPError as exc:
            raise VectorStoreError(
                f"Cannot reach Qdrant at {settings.QDRANT_URL}: {exc}"
            ) from exc
        if response.status_code == 404 and ok_404:
            return None
        if response.status_code >= 300:
            raise VectorStoreError(
                f"Qdrant error {response.status_code}: {response.text[:300]}"
            )
        return response.json().get("result")

    def _collection_info(self):
        return self._call("GET", f"/collections/{self.name}", ok_404=True)

    def _ensure(self, dim: int):
        info = self._collection_info()
        if info is not None:
            vectors = info["config"]["params"]["vectors"]
            existing = vectors.get("size") if isinstance(vectors, dict) else None
            if existing is not None and existing != dim:
                raise _dim_error(existing, dim)
            return
        self._call(
            "PUT",
            f"/collections/{self.name}",
            {"vectors": {"size": dim, "distance": "Cosine"}},
        )
        for field in ("tenant_id", "document_id"):
            self._call(
                "PUT",
                f"/collections/{self.name}/index?wait=true",
                {"field_name": field, "field_schema": "integer"},
            )

    @staticmethod
    def _filter(tenant_id, document_id=None, document_ids=None) -> dict:
        must = [{"key": "tenant_id", "match": {"value": tenant_id}}]
        if document_id is not None:
            must.append({"key": "document_id", "match": {"value": document_id}})
        if document_ids:
            must.append({"key": "document_id", "match": {"any": list(document_ids)}})
        return {"must": must}

    def delete(self, tenant_id, document_id):
        if self._collection_info() is None:
            return
        self._call(
            "POST",
            f"/collections/{self.name}/points/delete?wait=true",
            {"filter": self._filter(tenant_id, document_id=document_id)},
        )

    def replace(self, tenant_id, document_id, filename, chunks, vectors):
        self._ensure(len(vectors[0]))
        self.delete(tenant_id, document_id)
        points = [
            {
                "id": str(uuid.uuid5(_NAMESPACE, f"{tenant_id}:{document_id}:{c.index}")),
                "vector": v,
                "payload": {
                    "tenant_id": tenant_id,
                    "document_id": document_id,
                    "filename": filename,
                    "chunk_index": c.index,
                    "page": c.page,
                    "text": c.text,
                },
            }
            for c, v in zip(chunks, vectors)
        ]
        for i in range(0, len(points), _UPSERT_BATCH):
            self._call(
                "PUT",
                f"/collections/{self.name}/points?wait=true",
                {"points": points[i:i + _UPSERT_BATCH]},
            )

    def search(self, tenant_id, vector, top_k, document_ids):
        if self._collection_info() is None:
            return []
        result = self._call(
            "POST",
            f"/collections/{self.name}/points/search",
            {
                "vector": vector,
                "filter": self._filter(tenant_id, document_ids=document_ids),
                "limit": top_k,
                "with_payload": True,
            },
        )
        hits = []
        for p in result or []:
            payload = p.get("payload") or {}
            hits.append(
                SearchHit(
                    score=float(p["score"]),
                    document_id=int(payload.get("document_id", 0)),
                    filename=str(payload.get("filename", "")),
                    page=payload.get("page"),
                    chunk_index=int(payload.get("chunk_index", 0)),
                    text=str(payload.get("text", "")),
                )
            )
        return hits

    def health(self) -> dict:
        info = self._collection_info()
        if info is None:
            return {"collection_exists": False, "points": 0}
        count = self._call(
            "POST", f"/collections/{self.name}/points/count", {"exact": True}
        )
        return {"collection_exists": True, "points": (count or {}).get("count", 0)}


# --------------------------------------------------------------------------- public API
@lru_cache(maxsize=1)
def _backend():
    url = settings.QDRANT_URL.strip()
    if url and url != ":memory:":
        return _QdrantRest(url, settings.QDRANT_API_KEY)
    if url == ":memory:":
        return _LocalStore(":memory:")
    base = Path(settings.STORAGE_PATH).resolve()
    base.mkdir(parents=True, exist_ok=True)
    return _LocalStore(str(base / "vectors.sqlite3"))


def reset_client() -> None:
    _backend.cache_clear()


def replace_document_chunks(
    tenant_id: int,
    document_id: int,
    filename: str,
    chunks: list[Chunk],
    vectors: list[list[float]],
) -> None:
    """Idempotent: removes the document's old chunks first, then writes the new ones."""
    if len(chunks) != len(vectors) or not chunks:
        raise VectorStoreError("Chunks and vectors do not match")
    _backend().replace(tenant_id, document_id, filename, chunks, vectors)


def delete_document(tenant_id: int, document_id: int) -> None:
    _backend().delete(tenant_id, document_id)


def search(
    tenant_id: int,
    vector: list[float],
    top_k: int,
    document_ids: list[int] | None = None,
) -> list[SearchHit]:
    return _backend().search(tenant_id, vector, top_k, document_ids)


def health() -> dict:
    result = {
        "mode": "qdrant" if settings.QDRANT_URL.strip() not in ("", ":memory:") else "local",
        "reachable": False,
        "collection": settings.QDRANT_COLLECTION,
        "collection_exists": False,
        "points": 0,
        "error": None,
    }
    try:
        result.update(_backend().health())
        result["reachable"] = True
    except Exception as exc:
        result["error"] = str(exc)
    return result
