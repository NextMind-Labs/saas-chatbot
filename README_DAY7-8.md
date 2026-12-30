# Days 7-8: Background jobs + Customer integration

## Run it
```
pip install -r requirements.txt
alembic upgrade head              # adds ingestion_jobs, conversations.external_id, api_keys.allowed_origins
python -m uvicorn app.main:app --reload
```
That's enough: by default the API starts a worker thread inside itself (`EMBEDDED_WORKER=true`).

### Production-style (separate worker process)
```
# .env:  EMBEDDED_WORKER=false
python -m uvicorn app.main:app            # terminal 1
python -m app.worker                      # terminal 2 (start as many as you want)
```
Several workers are safe: a job is claimed atomically, so it never runs twice at the same time.

### Redis (optional)
The jobs live in PostgreSQL (so none are lost if Redis restarts). Redis only wakes workers up
instantly. Without it workers poll every 2 seconds, which is fine. To enable it:
`pip install redis`, run a Redis server (Docker / WSL / Memurai on Windows) and set
`REDIS_URL=redis://localhost:6379/0`. If Redis is down the system silently falls back to polling.

## How uploads work now
`POST /documents` returns immediately with `status: queued`. A worker indexes it in the background:
`queued -> processing -> indexed | failed`. Poll `GET /documents/{id}`.

* Temporary failures (Ollama down, vector store error) are retried 3 times with exponential backoff
  (30 s, 60 s, ...). While waiting, the document shows `queued` and `error_message` explains the retry.
* Permanent failures (corrupt / empty / scanned file) fail immediately with a clear `error_message`.
* A job whose worker died is recovered after `JOB_LOCK_TIMEOUT_SECONDS` (30 min).

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/jobs`, `/jobs/{id}` | job history, attempts, last error (admin) |
| `GET /api/v1/jobs/overview` | counts per status + age of the oldest queued job (a growing age = no worker running) |
| `POST /api/v1/jobs/{id}/retry` | re-queue a failed job |
| `POST /api/v1/documents/{id}/process?force=true` | replace a stuck job |

## Customer integration
* Public chat endpoint authenticated with `X-API-Key`: `POST /api/v1/integration/chat`
* Per-key `allowed_origins`, per-key rate limit, CORS enabled for browsers.
* Widget: `GET /widget/chatbot-widget.js` (demo page: `/widget/demo.html`).
* Customer-facing docs: `docs/INTEGRATION.md`. A fake customer site to try it: `examples/customer-site.html`.

## Check it works
```
python scripts/smoke_test.py      # full end-to-end against the running server
pytest -v                         # automated tests (no Postgres/Ollama/Redis needed)
```
