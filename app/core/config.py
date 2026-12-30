from functools import cached_property

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_SECRET_MARKERS = ("change", "secret", "example", "password")


class Settings(BaseSettings):
    APP_NAME: str = "Saedni"
    APP_ENV: str = "development"    # development | production
    DEBUG: bool = False
    # Public address of this server, e.g. https://chat.example.com (used in embed snippets)
    PUBLIC_BASE_URL: str = "http://localhost:8000"

    # Public key (pk_live_...) of the widget shown on our own home page; empty hides it
    SITE_WIDGET_KEY: str = ""

    DATABASE_URL: str
    STORAGE_PATH: str = "./storage"

    # ---- Security ----
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    ALLOW_PUBLIC_REGISTRATION: bool = True
    CORS_ORIGINS: str = ""          # only needed if a separate frontend uses the dashboard API
    LOGIN_MAX_ATTEMPTS: int = 10    # per account and per 15 minutes
    # Let webhooks reach private addresses. Only for on-premise installs you fully control.
    WEBHOOK_ALLOW_PRIVATE_NETWORKS: bool = False

    # ---- Documents ----
    MAX_UPLOAD_MB: int = 20
    ALLOWED_EXTENSIONS: str = "pdf,docx,txt,md,csv,xlsx"
    MAX_PDF_PAGES: int = 1000
    MAX_TABLE_ROWS: int = 20000
    MAX_CHUNKS_PER_DOCUMENT: int = 5000
    EXTRACTION_TIMEOUT_SECONDS: int = 180

    # ---- Ingestion ----
    CHUNK_SIZE: int = 700           # characters
    CHUNK_OVERLAP: int = 100
    QDRANT_URL: str = ""            # empty => local SQLite vector store
    QDRANT_API_KEY: str = ""
    QDRANT_COLLECTION: str = "knowledge_base"

    # ---- Background worker ----
    # True runs the worker inside the API process: handy on a laptop, off in production.
    WORKER_IN_API: bool = False
    WORKER_POLL_SECONDS: float = 2.0
    JOB_MAX_ATTEMPTS: int = 3
    JOB_STALE_MINUTES: int = 15

    # ---- Local AI (Ollama). Defaults are sized for a CPU-only server. ----
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    LLM_MODEL: str = "qwen3.5:4b"
    LLM_THINK: bool = False         # reasoning mode is far too slow on CPU
    LLM_KEEP_ALIVE: str = "24h"     # keep the model in RAM between questions
    WARM_UP_MODELS: bool = True     # load the models when the server starts
    LLM_NUM_THREAD: int = 0         # 0 => Ollama decides; otherwise use PHYSICAL cores
    LLM_NUM_CTX: int = 4096
    LLM_MAX_TOKENS: int = 350
    LLM_TEMPERATURE: float = 0.2
    LLM_TIMEOUT_SECONDS: int = 300
    LLM_MAX_CONCURRENT: int = 1     # simultaneous generations
    LLM_MAX_WAITING: int = 8        # questions allowed to wait; the rest get "busy"
    LLM_QUEUE_TIMEOUT_SECONDS: int = 120
    EMBEDDING_MODEL: str = "bge-m3"
    EMBEDDING_BATCH_SIZE: int = 8
    EMBEDDING_TIMEOUT_SECONDS: int = 180

    # ---- RAG chat ----
    RETRIEVAL_TOP_K: int = 4
    RETRIEVAL_MIN_SCORE: float = 0.35
    RETRIEVAL_KEYWORD_WEIGHT: float = 0.2  # how much shared words count next to meaning
    CONTEXT_MAX_CHARS: int = 2800   # prompt reading dominates latency on CPU
    CHAT_HISTORY_MESSAGES: int = 4
    CHAT_HISTORY_CHARS: int = 400
    ANSWER_CACHE_DAYS: int = 30     # 0 disables the cache
    CONVERSATION_RETENTION_DAYS: int = 0   # 0 keeps conversations forever

    # ---- Default limits for new tenants ----
    DEFAULT_MAX_DOCUMENTS: int = 200
    DEFAULT_MAX_STORAGE_MB: int = 500
    DEFAULT_MONTHLY_MESSAGES: int = 2000

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.strip().lower() == "production"

    @cached_property
    def allowed_extensions(self) -> set[str]:
        return {
            e.strip().lower().lstrip(".")
            for e in self.ALLOWED_EXTENSIONS.split(",")
            if e.strip()
        }

    @cached_property
    def cors_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @model_validator(mode="after")
    def _refuse_unsafe_production(self):
        """A misconfigured production server must not start."""
        if not self.is_production:
            return self
        problems = []
        if self.DEBUG:
            problems.append("DEBUG must be false")
        secret = self.JWT_SECRET_KEY
        if len(secret) < 32 or any(m in secret.lower() for m in _WEAK_SECRET_MARKERS):
            problems.append("JWT_SECRET_KEY must be a random value of 32+ characters")
        if "CHANGE_ME" in self.DATABASE_URL:
            problems.append("DATABASE_URL still has the example password")
        if not self.PUBLIC_BASE_URL.startswith("https://"):
            problems.append("PUBLIC_BASE_URL must start with https://")
        if "*" in self.cors_origins:
            problems.append("CORS_ORIGINS must list exact origins, not *")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self


settings = Settings()
