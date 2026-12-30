import io
from datetime import timedelta

import pytest

from app import worker
from app.db.session import SessionLocal, utcnow
from app.models import Document, Job
from app.services import ollama, vector_store
from app.services.extraction import ExtractionError, _table_text, extract_text
from tests.conftest import drain, fake_embed, upload


def test_job_of_a_dead_worker_is_picked_up_again(client, tenant_a):
    doc = upload(client, tenant_a)
    client.post(f"/api/v1/documents/{doc.json()['id']}/process", headers=tenant_a)
    with SessionLocal() as db:
        db.query(Job).update({"status": "running", "heartbeat_at": utcnow()})
        db.commit()
    assert worker.run_once() is False       # alive elsewhere: hands off
    with SessionLocal() as db:
        db.query(Job).update({"heartbeat_at": utcnow() - timedelta(hours=1)})
        db.commit()
    assert worker.run_once() is True
    r = client.get(f"/api/v1/documents/{doc.json()['id']}", headers=tenant_a)
    assert r.json()["status"] == "indexed"


def test_gives_up_after_the_last_attempt(client, tenant_a, monkeypatch):
    def boom(texts):
        raise ollama.AIServiceError("Cannot reach Ollama")

    monkeypatch.setattr(ollama, "embed_texts", boom)
    doc_id = upload(client, tenant_a, process=True).json()["id"]
    for _ in range(5):
        with SessionLocal() as db:
            db.query(Job).filter(Job.status == "queued").update({"run_after": utcnow()})
            db.commit()
        drain()
    with SessionLocal() as db:
        job = db.query(Job).one()
        assert (job.status, job.attempts) == ("failed", 3)
        assert db.get(Document, doc_id).status == "failed"


def test_document_deleted_while_indexing_leaves_no_vectors(client, tenant_a, monkeypatch):
    doc_id = upload(client, tenant_a).json()["id"]
    client.post(f"/api/v1/documents/{doc_id}/process", headers=tenant_a)

    def delete_then_embed(texts):
        client.delete(f"/api/v1/documents/{doc_id}", headers=tenant_a)
        return fake_embed(texts)

    monkeypatch.setattr(ollama, "embed_texts", delete_then_embed)
    drain()
    assert vector_store.health()["points"] == 0


def test_cleanup_runs(client):
    worker.cleanup()


def test_corrupted_pdf_fails_cleanly(client, tenant_a):
    doc = upload(client, tenant_a, "x.pdf", "%PDF-1.7 garbage", process=True).json()
    assert doc["status"] == "failed" and "corrupted" in doc["error_message"]


def test_tables_become_self_explaining_rows(tmp_path):
    rows = [["Product", "Price"], ["قميص", 250], [None, None], ["Shoes", 900]]
    assert _table_text(rows, 10) == "Product: قميص | Price: 250\n\nProduct: Shoes | Price: 900"
    with pytest.raises(ExtractionError):
        _table_text(rows, 1)

    from openpyxl import Workbook

    book = Workbook()
    for row in rows:
        book.active.append(row)
    data = io.BytesIO()
    book.save(data)
    path = tmp_path / "prices.xlsx"
    path.write_bytes(data.getvalue())
    assert "Product: قميص | Price: 250" in extract_text(path, "xlsx")[0].text

    path = tmp_path / "prices.csv"
    path.write_text("المنتج;السعر\nقميص;250\n", encoding="utf-8")
    assert extract_text(path, "csv")[0].text == "المنتج: قميص | السعر: 250"


def test_vector_search_is_the_same_without_numpy(monkeypatch):
    import array

    vectors = fake_embed(["refund days", "shipping cost", "refund policy days"])
    rows = [(i, array.array("f", v).tobytes()) for i, v in enumerate(vectors)]
    query = fake_embed(["refund days"])[0]
    fast = vector_store._top_matches(query, rows, 2)
    monkeypatch.setattr(vector_store, "numpy", None)
    slow = vector_store._top_matches(query, rows, 2)
    assert [i for _, i in fast] == [i for _, i in slow] == [0, 2]
