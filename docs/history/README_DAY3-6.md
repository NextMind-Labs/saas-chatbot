# Days 3-6: Documents -> Knowledge Base -> Local AI -> RAG Chat

## One-time setup (Windows)
1. Install Ollama from https://ollama.com, then pull the models:
   ```
   ollama pull bge-m3          # embeddings (multilingual, good for Arabic) ~1.2 GB
   ollama pull qwen2.5:3b      # chat model ~2 GB  (qwen2.5:7b is better at Arabic if you have 8+ GB RAM/VRAM)
   ```
2. In the project folder:
   ```
   venv\Scripts\activate
   pip install -r requirements.txt
   alembic upgrade head
   uvicorn app.main:app --reload
   ```
   Vector store: with `QDRANT_URL` empty it uses a local SQLite file (`storage/vectors.sqlite3`),
   no server/Docker/native DLLs needed. If you hit `qdrant_client ... grpc ... blocked`, run
   `pip uninstall -y qdrant-client grpcio` (the project no longer uses it).
   For a real Qdrant server later: `QDRANT_URL=http://localhost:6333` (talks REST via httpx).

## Check it works
```
python scripts/smoke_test.py     # end-to-end against the running server
pytest -v                        # automated tests, need no Postgres/Ollama/Docker
```

## API
| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | /api/v1/documents?process=true | admin | upload PDF/DOCX/TXT (+ index now) |
| GET | /api/v1/documents | any user | list (status filter, paging) |
| GET | /api/v1/documents/{id} | any user | details + status |
| GET | /api/v1/documents/{id}/download | any user | download original |
| POST | /api/v1/documents/{id}/process | admin | (re)index, idempotent |
| DELETE | /api/v1/documents/{id} | admin | delete file + vectors + row |
| GET | /api/v1/ai/health | admin | Ollama / models / Qdrant status |
| POST | /api/v1/ai/selftest | admin | real embed + generate, with latency |
| POST | /api/v1/chat | any user | ask a question (optionally `conversation_id`) |
| GET | /api/v1/chat/conversations | any user | my conversations |
| GET | /api/v1/chat/conversations/{id}/messages | any user | history with sources |
| DELETE | /api/v1/chat/conversations/{id} | any user | delete conversation |

Document status: `uploaded -> processing -> indexed | failed` (`error_message` says why).

## Tuning
All in `.env` (see `.env.example`): `RETRIEVAL_MIN_SCORE` (raise it if answers use irrelevant text,
lower it if good questions get "I couldn't find this"), `CHUNK_SIZE`, `LLM_MODEL`, `RETRIEVAL_TOP_K`.
Each chat response returns `sources[].score` so you can see real similarity values.

## Known limits (planned)
- Indexing is synchronous inside the request (Day 7 moves it to a background worker).
- Scanned/image-only PDFs have no text layer and are rejected (needs OCR).
- Chat answers are not streamed yet.
